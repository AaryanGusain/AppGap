"""Find passages that mention requested features in each listing."""

import re
from search import terms

# Keep the surrounding sentence so qualifications and exclusions stay visible.
FEATURES = {
    "Shared lists": r"\b(?:shar\w*|collaborat\w*)\b.{0,65}\blists?\b|\blists?\b.{0,65}\b(?:shar\w*|collaborat\w*)\b",
    "Private lists": r"\b(?:private|personal)\b.{0,35}\b(?:checklists?|lists?)\b|\b(?:checklists?|lists?)\b.{0,35}\bprivate\b",
    "Reminders": r"\b(?:remind\w*|notifications?)\b",
    "Offline access": r"\boffline\b|without (?:an? )?(?:internet|connection|signal)",
    "Sound identification": r"\bsound id\b|\b(?:identif\w*|recogn\w*)\b.{0,65}\b(?:sounds?|songs?|calls?)\b|\b(?:sounds?|songs?|calls?)\b.{0,65}\b(?:identif\w*|recogn\w*)\b",
    "Record audio": r"\b(?:record|recording|recorded)\b.{0,35}\b(?:sounds?|songs?|calls?|audio|birds?)\b|\bmicrophone\b",
    "Export": r"\bexport\w*\b",
    "Sharing": r"\b(?:share|shared|sharing|collaborat\w*)\b",
}


def default_features(query):
    words = terms(query)
    if set(words) & {"grocery", "groceries", "shopping", "roommates"}:
        return ["Shared lists", "Private lists", "Reminders"]
    if "birds" in words or "bird" in words:
        return ["Sound identification", "Record audio", "Offline access"]
    return list(dict.fromkeys(words + ["Offline access", "Sharing", "Export"]))[:4]


def compare(results, features):
    passages = [
        [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+|\n+", r["description"])
            if s.strip()
        ]
        for r in results
    ]
    aliases = {k.casefold(): v for k, v in FEATURES.items()}
    rows = []
    for label in features:
        pattern = re.compile(
            aliases.get(
                label.casefold(),
                r"(?<!\w)"
                + r"\s+".join(re.escape(w) for w in label.split())
                + r"(?!\w)",
            ),
            re.I,
        )
        evidence = []
        for sentences in passages:
            quote = None
            for sentence in sentences:
                match = pattern.search(sentence)
                if match:
                    start, end = (
                        max(0, match.start() - 85),
                        min(len(sentence), match.end() + 130),
                    )
                    quote = (
                        ("…" if start else "")
                        + sentence[start:end]
                        + ("…" if end < len(sentence) else "")
                    )
                    break
            evidence.append(quote)
        rows.append((label, evidence))
    return rows
