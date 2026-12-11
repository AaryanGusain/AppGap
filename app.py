import json
import sqlite3
from contextlib import closing
from flask import Flask, abort, render_template, request
from collect import DB
from search import METHODS, search
from comparison import compare, default_features
from metadata import DETAILS

app = Flask(__name__)
metadata = json.loads(DETAILS.read_text()) if DETAILS.exists() else {}


@app.get("/")
def index():
    query = request.args.get("q", "").strip()[:300]
    method = request.args.get("method", "enhanced")
    if method not in METHODS:
        method = "enhanced"
    with closing(sqlite3.connect(DB)) as db:
        count = db.execute("SELECT count(*) FROM apps").fetchone()[0]
    results = search(query, method, DB)
    raw = request.args.get("features", "")[:300]
    features = list(
        dict.fromkeys(item.strip()[:50] for item in raw.split(",") if item.strip())
    )[:4]
    features = features or default_features(query)
    return render_template(
        "search.html",
        query=query,
        method=method,
        count=count,
        results=results,
        metadata=metadata,
        features=features,
        raw=raw,
        comparison=compare(results, features) if results else [],
    )


@app.get("/apps/<int:app_id>")
def detail(app_id):
    if app_id > 2**63 - 1:
        abort(404)
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        record = db.execute("SELECT * FROM apps WHERE id=?", (app_id,)).fetchone()
    if record is None:
        abort(404)
    return render_template(
        "detail.html",
        record=record,
        meta=metadata.get(str(app_id), {}),
        query=request.args.get("q", "")[:300],
        method=request.args.get("method", "enhanced"),
        raw=request.args.get("features", "")[:300],
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5410)
