"""Collect and cache public US iOS search results, one seed at a time."""

import argparse
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data/catalog.sqlite"


def add_batch(db, batch, remaining=None):
    with db:
        for a in batch["results"]:
            if remaining == 0:
                break
            if not all(
                a.get(k)
                for k in ("trackId", "trackName", "description", "trackViewUrl")
            ):
                continue
            row = (
                a["trackId"],
                a["trackName"],
                a["description"],
                a.get("primaryGenreName", ""),
                a.get("averageUserRating"),
                a.get("currentVersionReleaseDate"),
                a["trackViewUrl"],
            )
            # A listing can appear under several seeds. Index it only once.
            if db.execute(
                "INSERT OR IGNORE INTO apps VALUES(?,?,?,?,?,?,?)", row
            ).rowcount:
                db.execute(
                    "INSERT INTO docs(rowid,name,description,category) VALUES(?,?,?,?)",
                    row[:4],
                )
                if remaining is not None:
                    remaining -= 1


def create_schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS apps(id INTEGER PRIMARY KEY, name TEXT, description TEXT,
            category TEXT, rating REAL, updated TEXT, url TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5(name, description, category);
    """)


def collect(target):
    cache = ROOT / "data/cache"
    cache.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB) as db:
        create_schema(db)
        count = db.execute("SELECT count(*) FROM apps").fetchone()[0]
        for seed in (ROOT / "seeds.txt").read_text().splitlines():
            if count >= target:
                break
            path = cache / (seed.replace(" ", "-") + ".json")
            if path.exists():
                batch = json.loads(path.read_text())
            else:
                params = urlencode(
                    dict(country="us", entity="software", term=seed, limit=150)
                )
                for attempt in range(4):
                    try:
                        with urlopen(
                            "https://itunes.apple.com/search?" + params, timeout=30
                        ) as res:
                            rows = json.load(res)["results"]
                        break
                    except (HTTPError, URLError, TimeoutError) as error:
                        if attempt == 3:
                            raise
                        print(f"{seed}: {error}, retrying", flush=True)
                        time.sleep(8 * (attempt + 1))
                batch = dict(
                    seed=seed,
                    fetched=datetime.now(timezone.utc).isoformat(),
                    results=rows,
                )
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(batch))
                tmp.replace(path)
                time.sleep(3.2)
            add_batch(db, batch)
            count = db.execute("SELECT count(*) FROM apps").fetchone()[0]
            print(seed, count, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=3000)
    collect(parser.parse_args().target)
