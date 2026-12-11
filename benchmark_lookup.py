"""Replay two literal catalog lookups against the frozen top-five evaluation."""

import argparse
import csv
import hashlib
import json
import platform
import sqlite3
from contextlib import closing
from html.parser import HTMLParser
from math import ceil
from statistics import mean, median
from time import perf_counter_ns
from urllib.parse import urlsplit

from collect import DB
from evaluate import LABELS, OUT, RUN
from search import search, terms, terms_in

CUTOFF = 5
RANKED_METHODS = ("bm25", "keyword")
TIMED_ROUNDS = 20


class ResultLinks(HTMLParser):
    """Read the detail link rendered once per result, in result order."""

    def __init__(self):
        super().__init__()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "detailslink" in attrs.get("class", "").split():
            path = urlsplit(attrs["href"]).path
            self.ids.append(int(path.removeprefix("/apps/")))


def diagnostics(rankings, queries, labels):
    from app import app

    fusion_rankings = {}
    precision_diffs = []
    for query in queries:
        ids = [record["id"] for record in search(query, "fusion")]
        bm25_ids = rankings[query]["bm25"]
        candidates = set(bm25_ids) | set(rankings[query]["keyword"])
        if len(ids) != min(CUTOFF, len(candidates)) or len(set(ids)) != len(ids):
            raise SystemExit(f"Rank fusion result count differs for {query!r}.")
        if not set(ids) <= candidates:
            raise SystemExit(f"Rank fusion left the frozen candidate pool for {query!r}.")
        fusion_rankings[query] = ids
        precision_diffs.append(
            sum(labels[query, app_id] for app_id in ids)
            - sum(labels[query, app_id] for app_id in bm25_ids)
        )

    request_count = 0
    fusion_count = 0
    with app.test_client() as client:
        for query in queries:
            expected_results = {**rankings[query], "fusion": fusion_rankings[query]}
            for method, expected in expected_results.items():
                response = client.get("/", query_string={"q": query, "method": method})
                links = ResultLinks()
                links.feed(response.get_data(as_text=True))
                if response.status_code != 200 or links.ids != expected:
                    raise SystemExit(f"UI replay failed for {query!r} ({method}).")
                if method == "fusion":
                    fusion_count += 1
                else:
                    request_count += 1

    for query in queries:
        for method in RANKED_METHODS:
            search(query, method)

    samples = {method: [] for method in RANKED_METHODS}
    for _ in range(TIMED_ROUNDS):
        for query in queries:
            for method in RANKED_METHODS:
                start = perf_counter_ns()
                search(query, method)
                samples[method].append((perf_counter_ns() - start) / 1_000_000)

    print(f"UI replay: {request_count}/{request_count} HTTP 200 and exact frozen ranked IDs.")
    print(f"Rank fusion UI: {fusion_count}/{fusion_count} HTTP 200 and exact fused IDs.")
    print("MRR@5 averages 1/rank of the first relevant hit over every query;")
    print("a query without a relevant top-five hit contributes zero.")
    print(
        f"Search timing: one warm-up per query/method, {TIMED_ROUNDS} timed rounds,"
        f" {len(queries) * TIMED_ROUNDS} calls per method."
    )
    print("Includes SQLite connection, ranking and excerpts; excludes Flask rendering.")
    print(
        f"{platform.system()} {platform.release()} {platform.machine()},"
        f" Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}"
    )
    for method in RANKED_METHODS:
        mean_rank = mean(
            reciprocal_rank(query, rankings[query][method], labels)
            for query in queries
        )
        durations = sorted(samples[method])
        p95 = durations[ceil(0.95 * len(durations)) - 1]
        print(
            f"{method:>7}  MRR@5 {mean_rank:.3f}"
            f"  median {median(durations):.2f} ms  p95 {p95:.2f} ms"
        )

    fusion_precision = sum(
        labels[query, app_id]
        for query, ids in fusion_rankings.items()
        for app_id in ids
    ) / (len(queries) * CUTOFF)
    fusion_mrr = mean(
        reciprocal_rank(query, ids, labels) for query, ids in fusion_rankings.items()
    )
    print(f"Rank fusion (k=60)  P@5 {fusion_precision:.2f}  MRR@5 {fusion_mrr:.3f}")
    print(
        "Rank fusion vs BM25 on P@5 (win / loss / tie):"
        f" {sum(diff > 0 for diff in precision_diffs)} /"
        f" {sum(diff < 0 for diff in precision_diffs)} /"
        f" {precision_diffs.count(0)}."
    )
    for query, diff in zip(queries, precision_diffs):
        if diff:
            print(f"  {query}: {diff:+d} relevant hits")


def reciprocal_rank(query, ids, labels):
    return next(
        (
            1 / rank
            for rank, app_id in enumerate(ids[:CUTOFF], 1)
            if labels[query, app_id] == 1
        ),
        0,
    )


def literal_lookup(db, expression):
    """Read the first five matches in the catalog's existing app ID order."""
    return [
        row[0]
        for row in db.execute(
            "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY rowid LIMIT ?",
            (expression, CUTOFF),
        )
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--diagnostics", action="store_true", help="report MRR, search latency and UI replay"
    )
    options = parser.parse_args()
    run = json.loads(RUN.read_text())
    digest = hashlib.sha256(DB.read_bytes()).hexdigest()
    if digest != run["snapshot_sha256"]:
        raise SystemExit("The catalog differs from the frozen evaluation snapshot.")

    with LABELS.open(newline="") as source:
        labels = {
            (row["query"], int(row["id"])): int(row["relevant"])
            for row in csv.DictReader(source)
        }
    queries = (OUT / "queries.txt").read_text().splitlines()
    if not queries or queries != list(run["rankings"]):
        raise SystemExit("The query file differs from the frozen evaluation.")
    if options.diagnostics:
        diagnostics(run["rankings"], queries, labels)
        return

    names = ("BM25", "Keyword count", "Exact phrase", "All terms (AND)")
    totals = dict.fromkeys(names, (0, 0, 0))
    print("Each cell shows hits / labeled relevant / unknown in the first five.")
    print(f"{'Query':<40}" + "".join(f"{name:>17}" for name in names))

    with closing(sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)) as db:
        for query in queries:
            bm25 = [app["id"] for app in search(query, "bm25")]
            keyword = [app["id"] for app in search(query, "keyword")]
            if {"bm25": bm25, "keyword": keyword} != run["rankings"][query]:
                raise SystemExit(f"Current rankings differ for {query!r}.")
            phrase = '"' + " ".join(terms_in(query)) + '"'
            all_terms = " AND ".join(f'"{word}"' for word in terms(query))
            lookups = (
                bm25,
                keyword,
                literal_lookup(db, phrase),
                literal_lookup(db, all_terms),
            )
            cells = []
            for name, ids in zip(names, lookups):
                judgments = [labels.get((query, app_id)) for app_id in ids]
                relevant = judgments.count(1)
                unknown = judgments.count(None)
                hits_so_far, relevant_so_far, unknown_so_far = totals[name]
                totals[name] = (
                    hits_so_far + len(ids),
                    relevant_so_far + relevant,
                    unknown_so_far + unknown,
                )
                cells.append(f"{len(ids)}/{relevant}/{unknown}")
            print(f"{query:<40}" + "".join(f"{cell:>17}" for cell in cells))

    slots = len(queries) * CUTOFF
    print(f"\n{len(queries)} queries, {slots} possible top-five slots per method")
    for name, (hits, relevant, unknown) in totals.items():
        print(
            f"{name:>17}  returned {hits:>3}  relevant {relevant:>3}"
            f"  unlabeled {unknown:>3}  P@5 {relevant / slots:.2f}"
            f"–{(relevant + unknown) / slots:.2f}"
        )
    print("Bounds assume every unlabeled hit is irrelevant or every one is relevant.")


if __name__ == "__main__":
    main()
