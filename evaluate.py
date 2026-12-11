"""Prepare a blinded judgment pool, or compute P@5 after labeling."""

import argparse
import csv
import hashlib
import json
import random
from statistics import mean
from collect import DB, ROOT
from search import search

OUT = ROOT / "evaluation"
LABELS = OUT / "judgments.csv"
RUN = OUT / "rankings.json"


def prepare():
    if LABELS.exists() or RUN.exists():
        raise SystemExit(
            "Pool already exists. Keep it paired with its original snapshot."
        )
    queries = (OUT / "queries.txt").read_text().splitlines()
    rng = random.Random(410)
    rankings = {}
    records = []
    for q in queries:
        pool = {}
        rankings[q] = {}
        for method in ["bm25", "keyword"]:
            hits = search(q, method)
            rankings[q][method] = [a["id"] for a in hits]
            pool.update({a["id"]: a for a in hits})
        apps = sorted(pool.values(), key=lambda a: a["id"])
        rng.shuffle(apps)
        for a in apps:
            records.append([q, a["id"], a["name"], a["url"], a["description"], ""])
    snapshot = hashlib.sha256(DB.read_bytes()).hexdigest()
    with LABELS.open("x", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["query", "id", "name", "url", "description", "relevant"])
        writer.writerows(records)
    RUN.write_text(
        json.dumps(dict(snapshot_sha256=snapshot, rankings=rankings), indent=2)
    )
    print(len(records), "query/app pairs in", LABELS)


def score():
    run = json.loads(RUN.read_text())
    expected = {
        (q, int(i))
        for q, methods in run["rankings"].items()
        for ids in methods.values()
        for i in ids
    }
    with LABELS.open(newline="") as f:
        rows = list(csv.DictReader(f))
    labels = {(r["query"], int(r["id"])): r["relevant"].strip() for r in rows}
    if len(labels) != len(rows) or labels.keys() != expected:
        raise SystemExit("Judgment pool differs from frozen rankings.")
    missing = sum(v not in ("0", "1") for v in labels.values())
    if missing:
        raise SystemExit(f"{missing} judgments still require a 0 or 1.")
    scores = []
    for q, methods in run["rankings"].items():
        scores.append(
            [
                q,
                *[
                    sum(int(labels[q, i]) for i in methods[m]) / 5
                    for m in ("bm25", "keyword")
                ],
            ]
        )
    with (OUT / "scores.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["query", "bm25_precision_at_5", "keyword_precision_at_5"])
        writer.writerows(scores)
        writer.writerow(
            ["MEAN", mean(r[1] for r in scores), mean(r[2] for r in scores)]
        )
    print((OUT / "scores.csv").read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "score"])
    args = parser.parse_args()
    (prepare if args.action == "prepare" else score)()
