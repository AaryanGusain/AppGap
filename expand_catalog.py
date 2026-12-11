"""Rebuild the 7,500-app catalog from the bundled Apple responses."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from collect import DB, ROOT, add_batch, create_schema


def batches():
    for seed in (ROOT / "seeds.txt").read_text().splitlines():
        path = ROOT / "data/cache" / (seed.replace(" ", "-") + ".json")
        if path.exists():
            yield json.loads(path.read_text())
    extra = (json.loads(p.read_text()) for p in sorted((ROOT / "data/extra").glob("*.json")))
    yield from sorted(extra, key=lambda batch: batch["fetched"])


def build():
    with TemporaryDirectory(dir=DB.parent) as temp:
        output = Path(temp) / DB.name
        with closing(sqlite3.connect(output)) as db:
            create_schema(db)
            for batch in batches():
                count = db.execute("SELECT COUNT(*) FROM apps").fetchone()[0]
                if count >= 7500:
                    break
                add_batch(db, batch, remaining=7500 - count)
        output.replace(DB)


if __name__ == "__main__":
    build()
