import re
import sqlite3
from contextlib import closing
from collect import DB
from enhanced import enhanced

STOP = set("a an the for from by with to and in of on my me that at is".split())
METHODS = ("bm25", "keyword", "fusion", "enhanced")


def terms(query):
    return list(
        dict.fromkeys(w for w in re.findall(r"[^\W_]+", query.lower()) if w not in STOP)
    )[:32]


def excerpt(description, words):
    passages = re.split(r"(?<=[.!?])\s+|\n+", description.strip())

    def score(p):
        return len(set(terms_in(p)) & set(words))

    passage = max(passages, key=score)
    if len(passage) > 350:
        match = next(
            (m for m in re.finditer(r"\w+", passage) if m[0].lower() in words), None
        )
        start = max(0, match.start() - 75) if match else 0
        return (
            ("…" if start else "")
            + passage[start : start + 320]
            + ("…" if start + 320 < len(passage) else "")
        )
    return passage


def terms_in(text):
    return re.findall(r"[^\W_]+", text.lower())


def _fuse(*rankings):
    apps = {}
    scores = {}
    for ranking in rankings:
        for rank, app in enumerate(ranking, start=1):
            app_id = app["id"]
            apps[app_id] = app
            scores[app_id] = scores.get(app_id, 0) + 1 / (60 + rank)
    ids = sorted(scores, key=lambda app_id: (-scores[app_id], app_id))
    return [apps[app_id] for app_id in ids[:5]]


def search(query, method="bm25", database=DB):
    if method not in METHODS:
        raise ValueError("Unknown ranking method")
    if method == "fusion":
        return _fuse(search(query, "bm25", database), search(query, "keyword", database))
    words = terms(query)
    # Store descriptions frequently use these generic words. Keep them only for a standalone search.
    specific = [word for word in words if word not in {"app", "apps", "please", "want", "need", "looking", "helps", "help"}]
    words = specific or words
    if not words:
        return []
    with closing(sqlite3.connect(database)) as db:
        db.row_factory = sqlite3.Row
        if method == "enhanced":
            rows = enhanced(db, words)
        elif method == "bm25":
            # Keep partial matches so an uncommon qualifier cannot hide every result.
            expression = " OR ".join('"' + w + '"' for w in words)
            if len(words) > 1:
                # Additional adjacent token matches contribute to the browsing BM25 score.
                phrases = ['"' + left + ' ' + right + '"' for left, right in zip(words, words[1:])]
                expression += " OR " + " OR ".join(phrases)
            rows = db.execute(
                """
                SELECT a.* FROM docs JOIN apps a ON a.id=docs.rowid
                WHERE docs MATCH ? ORDER BY bm25(docs,4,1,1),a.id LIMIT 5
            """,
                (expression,),
            ).fetchall()
        else:
            # Let the same FTS tokenizer decide whether each distinct term occurs.
            matches = {}
            for word in words:
                for (i,) in db.execute(
                    "SELECT rowid FROM docs WHERE docs MATCH ?", ('"' + word + '"',)
                ):
                    matches[i] = matches.get(i, 0) + 1
            ids = sorted(matches, key=lambda i: (-matches[i], i))[:5]
            rows = [
                db.execute("SELECT * FROM apps WHERE id=?", (i,)).fetchone()
                for i in ids
            ]
    return [dict(dict(r), excerpt=excerpt(r["description"], words)) for r in rows]
