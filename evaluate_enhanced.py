"""Compare candidate ordering on existing judgments and audit open search coverage."""
import csv
import hashlib
import json
import sqlite3
from contextlib import closing
from statistics import median
from time import perf_counter

from collect import DB
from evaluate import LABELS, RUN
from enhanced import enhanced
from search import search, terms


def main():
    saved = json.loads(RUN.read_text())
    if hashlib.sha256(DB.read_bytes()).hexdigest() != saved["snapshot_sha256"]:
        raise SystemExit("The evaluation labels belong to another catalog.")
    labels = {}
    with LABELS.open(newline="") as file:
        for row in csv.DictReader(file):
            labels.setdefault(row["query"], {})[int(row["id"])] = int(row["relevant"])
    restricted = confirmed = unknown = slots = 0
    durations = []
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TEMP TABLE judged(id INTEGER PRIMARY KEY)")
        db.execute("CREATE TEMP VIEW apps AS SELECT a.* FROM main.apps a JOIN judged j ON j.id=a.id")
        for query in saved["rankings"]:
            judgments = labels[query]
            db.execute("DELETE FROM judged")
            db.executemany("INSERT INTO judged VALUES(?)", ((key,) for key in judgments))
            hits = enhanced(db, terms(query))
            restricted += sum(judgments[row["id"]] for row in hits)
            start = perf_counter()
            live = search(query, "enhanced")
            durations.append((perf_counter() - start) * 1000)
            if len(live) != 5:
                raise ValueError(f"Expected five results for {query!r}")
            values = [judgments.get(row["id"]) for row in live]
            confirmed += values.count(1)
            unknown += values.count(None)
            slots += 5
    print(f"Reranking previously judged candidates only: {restricted}/{slots} relevant.")
    print(f"Full catalog: {confirmed} confirmed relevant, {slots-confirmed-unknown} confirmed irrelevant, {unknown} unjudged.")
    print(f"Full-catalog Precision@5 bounds: {confirmed/slots:.2f} to {(confirmed+unknown)/slots:.2f}.")
    print(f"Median full-catalog search time over {len(durations)} queries: {median(durations):.1f} ms.")


if __name__ == "__main__":
    main()
