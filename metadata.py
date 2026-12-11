"""Build the offline listing details from the collector's cached responses."""

import json
import sqlite3

from collect import DB, ROOT
from expand_catalog import batches

DETAILS = ROOT / "data/listing-details.json"
FIELDS = (
    "artistName",
    "formattedPrice",
    "userRatingCount",
    "version",
    "minimumOsVersion",
    "fileSizeBytes",
    "contentAdvisoryRating",
    "releaseDate",
    "genres",
    "languageCodesISO2A",
)


def build():
    with sqlite3.connect(DB) as db:
        ids = {row[0] for row in db.execute("SELECT id FROM apps")}
    details = {}
    for batch in batches():
        for row in batch["results"]:
            key = row.get("trackId")
            if key in ids and key not in details:
                details[key] = {field: row.get(field) for field in FIELDS}
                details[key]["collected"] = batch.get("fetched", "")[:10]
    if details.keys() != ids:
        raise SystemExit(
            "Cached responses do not cover the catalog. Keeping existing details."
        )
    tmp = DETAILS.with_suffix(".tmp")
    tmp.write_text(json.dumps(details, ensure_ascii=False))
    tmp.replace(DETAILS)
    print(f"Saved details for {len(details):,} listings.")


if __name__ == "__main__":
    build()
