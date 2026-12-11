# AppGap

AppGap helps you find iOS apps that already advertise features similar to an idea. Describe your idea in plain language, compare the five closest listings, and read the App Store description behind each match.

[Watch the recorded project presentation](https://github.com/AaryanGusain/AppGap/releases/tag/course-demo)

## Run it locally

Use Python 3.10 or newer with SQLite FTS5. From the project directory on macOS or Linux, run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [AppGap on localhost](http://127.0.0.1:5410/). The included catalog works offline after Flask is installed. Opening an original App Store listing requires internet access.

Try **shared grocery list for roommates**. Open **Compare features**, enter up to four features, and expand a cell to see the wording from the listing. Switch the ranking to **BM25** or **Keyword count** and run the same query to compare the results.

## How search works

1. **Index the listings.** The December 2026 snapshot contains 7,500 unique U.S. App Store listings across 25 primary genres. The collector used Apple’s public search API and deduplicated results by track ID. SQLite FTS5 indexes each app’s name, description, and category.
2. **Rank the matches.** The default **Enhanced lexical** search retrieves candidates with the original query, a small set of aliases, and a query that requires every concept. It reranks those candidates using coverage in the listing, its strongest matching sentence, and the app name. The other options rank by BM25, count distinct matching terms, or combine the first two lists using reciprocal rank fusion.
3. **Show the evidence.** Each result includes an excerpt from the listing that matched the query. The feature comparison looks for phrases in the app descriptions, and the detail page shows the full cached description and available pricing, ratings, and version information.

The catalog is a sample of the App Store. A feature match means the listing contains relevant wording, and opening the listing helps you check what the app actually claims. A missing result cannot establish a market gap.

## Reproduce the evaluation

Run these commands against the bundled database:

```sh
python evaluate.py score
python benchmark_lookup.py --diagnostics
python evaluate_enhanced.py
```

The evaluation uses 20 fixed queries and 181 labeled query–app pairs pooled from the BM25 and keyword-count top-five lists. Precision@5 is the fraction of the first five results labeled relevant, averaged across the queries.

| Ranking | Precision@5 |
| --- | ---: |
| Keyword count | 0.87 |
| Rank fusion | 0.85 |
| BM25 | 0.81 |

Enhanced lexical search returned 88 relevant results in 100 slots when restricted to previously judged candidates. Across the full catalog, 35 of its 100 results were unjudged, so its Precision@5 was between 0.58 and 0.93. The catalog seeds overlap with the test topics, and the labels have no independent human validation.

Keep the bundled database with the bundled evaluation files. The replay tools check the database hash stored in `evaluation/rankings.json`.

## Project files

| Files | Role |
| --- | --- |
| `app.py`, `templates/`, `static/` | Flask interface |
| `search.py`, `enhanced.py`, `comparison.py` | Ranking, result excerpts, and feature comparison |
| `collect.py`, `seeds.txt`, `expand_catalog.py`, `metadata.py` | Catalog collection and build scripts |
| `data/catalog.sqlite`, `data/listing-details.json` | Frozen index and listing details for the offline demo |
| `evaluation/`, `evaluate*.py`, `benchmark_lookup.py` | Fixed queries, rankings, judgments, and tools to reproduce the scores |

## AI use

I used AI assistance to implement and test the initial Flask and SQLite prototype, make code edits, write verification checks, and draft and revise this README. An AI assistant also assigned the relevance labels used in the evaluation.
