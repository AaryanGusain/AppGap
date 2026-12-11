"""Deterministic lexical retrieval and passage scoring for AppGap."""
import re

# Alternatives express the same app concept. Avoid general associations such as
# "private" -> "secure", which say little about the requested capability.
ALIASES = (
    ("offline", "without internet", "without wifi", "no internet"),
    ("couples", "couple", "partners", "partner"),
    ("shared", "sharing", "collaborative", "collaborate"),
    ("grocery", "groceries"), ("receipt", "receipts"),
    ("medication", "medications", "medicine", "medicines"),
    ("caregiver", "caregivers", "carer", "carers"),
    ("reminder", "reminders", "alerts"), ("budget", "budgeting"),
    ("journal", "journaling", "diary"), ("photo", "photos", "photograph", "photographs"),
    ("identify", "identification", "identifier", "recognize"),
    ("scanner", "scanning", "scan"), ("notes", "note", "notetaking"),
    ("chatbot", "chatbots", "chat bot"), ("pdf", "pdfs"),
    ("transit", "public transport", "public transportation"),
    ("itinerary", "itineraries"), ("flashcards", "flashcard", "flash cards"),
    ("password", "passwords"), ("recipe", "recipes"),
)
BY_WORD = {word: group for group in ALIASES for word in group}
TOKEN = re.compile(r"[^\W_]+")
PASSAGE = re.compile(r"(?<=[.!?])\s+|\n+")
LIMIT = 50


def normalized(text):
    return " " + " ".join(TOKEN.findall(text.casefold())) + " "


def enhanced(db, words):
    groups = []
    index = 0
    while index < len(words):
        pair = " ".join(words[index:index + 2])
        if index + 1 < len(words) and pair in BY_WORD:
            groups.append(BY_WORD[pair])
            index += 2
        else:
            word = words[index]
            groups.append(BY_WORD.get(word, (word,)))
            index += 1
    groups = list(dict.fromkeys(groups))
    literal = " OR ".join(f'"{w}"' for w in words)
    clauses = ["(" + " OR ".join(f'"{alias}"' for alias in group) + ")" for group in groups]
    # Partial matches preserve recall. The all-concepts list gives strong
    # multi-term candidates a path past titles that repeat only one phrase.
    expressions = list(dict.fromkeys((literal, " OR ".join(clauses), " AND ".join(clauses))))
    rows = {}
    prior = {}
    for expression in expressions:
        hits = db.execute("""
            SELECT a.* FROM docs JOIN apps a ON a.id=docs.rowid
            WHERE docs MATCH ? ORDER BY bm25(docs,4,1,1), a.id LIMIT ?
        """, (expression, LIMIT))
        for rank, row in enumerate(hits, 1):
            key = row["id"]
            rows[key] = row
            prior[key] = prior.get(key, 0) + 1 / (20 + rank)

    def coverage(text):
        return sum(any(" " + a + " " in text for a in group) for group in groups) / len(groups)

    scores = {}
    query_phrase = " " + " ".join(words) + " "
    for key, row in rows.items():
        title = normalized(row["name"])
        description = normalized(row["description"])
        passages = (normalized(p) for p in PASSAGE.split(row["description"]) if p.strip())
        local = max((coverage(p) for p in passages), default=0)
        # Whole-listing coverage, concentrated evidence, title evidence, and
        # shortlist agreement are all bounded so one term cannot dominate.
        scores[key] = (4 * coverage(title + description) + 2 * local
                       + coverage(title) + 0.5 * (query_phrase in title)
                       + 21 * prior[key] / len(expressions))
    return [rows[key] for key in sorted(rows, key=lambda key: (-scores[key], key))[:5]]
