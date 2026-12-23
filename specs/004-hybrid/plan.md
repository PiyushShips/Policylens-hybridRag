# 004-hybrid: plan

**Status:** Approved 2026-12-23
**Spec:** `spec.md`, approved 2026-12-23, with Change 1 (Qdrant Edge)

## Approach

The chunks and the vectors saved in 003 are loaded into Qdrant Edge, which runs inside our own program and keeps each set in its own folder. For each question, it makes two ranked lists, one by meaning (vectors) and one by words (BM25). Our code merges them into one list with a standard formula and a fixed tie rule. The eval script from 003 then scores that list exactly as it scored Chroma.

Three results are compared: Chroma (saved in 003), vector search alone in Qdrant Edge (the control), and hybrid. No hybrid score is seen until T5. Before that, checks only look at whether the index is complete and gives repeatable results.

## Fixed settings

These can't change after the first scored run, except to fix a bug with the reason recorded (R12).

| Setting | Value | Where it comes from |
|---|---|---|
| Chunk text, question text, vectors, cosine similarity | Same as 003 | R3, R4 |
| Vector list | Top 20, exact search with no shortcuts. Scores rounded to 5 decimals, equal ones in chunk ID order | Qdrant's hybrid example uses 20. The rest matches the baseline |
| Keyword list | BM25, top 20, `k` 1.2 and `b` 0.75. Scores rounded to 4 decimals, equal ones in chunk ID order | Qdrant's example and defaults |
| Word handling | Lowercase, split into words, English stemming, English stopwords removed | Spec decision 2 |
| Merging the lists | Reciprocal rank fusion (RRF), constant 2, equal weights | Qdrant's defaults |
| Equal merged scores | The chunk higher in the vector list goes first, then chunk ID order. Merged scores are rounded to 6 decimals first | Fixed rule for R8 |
| Results per question | 10. Recall uses the top 5, MRR the top 10 | Same as 003 |
| Reranking, question rewriting, status filter | Off | R6 |

**How RRF works:** in each list, a chunk gets 1 / (2 + its position, counted from 0). First place gives 0.5, second 0.333, third 0.25. The points from both lists are added up. A chunk that does well in both lists usually beats one that does well in only one.

## Components and files

```text
policylens/search/
  hybrid.py           # build the index, check it, make both lists, merge them
  ranking.py          # sorting and tie rules shared with the baseline (added 2026-12-23, during T1)
  build_hybrid.py     # rebuild and check the index  (python -m policylens.search.build_hybrid)
scripts/eval/
  run.py              # adds two searches: qdrant-vector and hybrid
  results.py          # adds the database details and the search name to the file
  compare.py          # before and after, with the verdict  (python -m scripts.eval.compare)
tests/search/test_hybrid.py, tests/search/test_build_hybrid.py
tests/eval/test_compare.py
docs/decisions/003-qdrant-edge.md
docs/decisions/004-search-for-answers.md
data/qdrant/          # the index, one folder for each set, not in git
eval/results/004-hybrid/
```

Also changed: `pyproject.toml` and `uv.lock` (`qdrant-edge-py`), `.gitignore` (`data/qdrant/`), `.claude/skills/run-eval/SKILL.md` and its test (the compare command), and `CLAUDE.md` (new commands, once they have been run). `scripts/eval/score.py` must not change (R9).

Commands, none of which needs a key:
- `uv run python -m policylens.search.build_hybrid`: rebuild both indexes and check them. Shows no scores
- `uv run python -m scripts.eval.run qdrant-vector --reason "..."` and the same with `hybrid`
- `uv run python -m scripts.eval.compare <before file> <after file>`: save the comparison

## Library

**`qdrant-edge-py` 0.10.0**, pinned to that exact version because it is in beta. It installed alongside the project's current libraries in a trial on Python 3.13, and takes about 30 MB on disk.

There is no LangChain library for it. In 005, our search becomes one step in the LangChain chain, so the rest of the locked stack doesn't change.

## Data formats

**Index:** `data/qdrant/set1` and `data/qdrant/set2`. Each chunk is one point:

| Part | Contents |
|---|---|
| ID | The chunk's position in the chunk file, because Qdrant doesn't accept our IDs directly |
| Vector `dense` | The saved vector |
| Details | Every field of the chunk, unchanged, including `chunk_id` and `text` |
| `search_text` | Title, heading and text, exactly as embedded. BM25 searches this field |

**Result files** keep the 003 format, with one new field:

```json
"database": {"name": "Qdrant Edge", "version": "0.10.0"}
```

The file name gains the search name, such as `2026-12-24-101500-abc1234-hybrid.json`.

**Comparison file:** the names of both files, then for each set and part: both sets of scores, the number of questions that moved up, down or stayed, the sign test value, the verdict, and each question that moved with both positions. It also lists questions that gained or lost "all sections found" and "older version above", and the scores by question type. A question with no correct section in the top 10 is counted as position 11.

Example, with made-up values:

```json
{"up": 6, "down": 0, "same": 66, "sign_test": 0.0312, "verdict": "clearly better", "moved": [{"id": "S1-005", "before": 2, "after": 1}]}
```

## Choices and tradeoffs

| Choice | Alternatives | Why |
|---|---|---|
| Qdrant Edge inside the app | Qdrant Cloud; Weaviate Cloud or Zilliz Cloud; a Qdrant server on the laptop | No card, account, key or suspension, and still Qdrant. Qdrant Cloud now needs a card. The other hosted ones change the locked stack and are suspended after 7 days without use. A laptop server doesn't help the live app |
| Merge the lists in our own code | Let Qdrant Edge merge them | In a trial with made-up data, its own merge gave a different order for 2 of 150 questions after a rebuild. Ours gave the same order for all 150 across 4 builds. The formula is the same |
| Take every keyword match, sort it, then cut to 20 | Ask for only 20 | Equal keyword scores come back in no fixed order, so asking for 20 could cut a tie at random |
| Break merged ties by the vector list | Chunk ID order only, as in 003 | With RRF, ties are common: all 40 questions in one trial had one in the top 10. Chunk ID order would put `HR-01-OLD` before `HR-01` every time |
| Exact vector search | Approximate search | With at most 766 chunks it is practical, and the control should match the baseline exactly |
| Compare every stored chunk with the chunk files before each scored run | Trust the index | Catches an old, partial or changed index (R15) |
| Tests use the real engine in a temporary folder | A stand-in | Edge needs no server, so tests and real runs behave the same way |
| Sign test written with Python's standard library | Add SciPy | It is a few lines and is checked against known values |

## Risks

| Risk | How we find out early |
|---|---|
| **Main risk: Qdrant Edge is in beta, and could be unstable or change.** | The version is pinned. T2 builds the real index before any scoring and checks completeness, exactness and repeatability. If it fails, we stop and choose another option from the table above |
| It uses too much of Render's 512 MB | T2 records the peak memory for the real Set 1 index, which is what the live app needs. The real test is in 006 |
| An index built on a Mac may not open on Render's Linux servers | Not needed in 004. 006 tests it first. If it doesn't open, the index would have to be built on Linux. In the trial, building took under a second from saved vectors, but the locked plan says never to build the index on Render, so that would need the user's approval |
| Keyword search pulls in wrong chunks and lowers the score | That is a valid result. The comparison lists every question that got worse, and the control shows that keywords caused it |
| Someone wants to change a setting after seeing the hybrid score | Settings are fixed above, only one version is scored, and every run is kept |

## Coverage

| Requirement | Tasks |
|---|---|
| R1 Every chunk indexed once | T1, T2 |
| R2 Sets kept separate | T1, T2 |
| R3 Same vectors | T1, T3 |
| R4 Same text for keywords | T1 |
| R5 Rebuild command | T2 |
| R6 Hybrid search | T1, T3 |
| R7 Vector-only control | T1, T2, T5 |
| R8 Repeatable order | T1, T2, T5 |
| R9 Same scoring and inputs | T4, T5 |
| R10 Verdict rule | T4 |
| R11 Shows what got worse | T4, T5 |
| R12 Settings fixed | T3, T5 |
| R13 Run details saved | T3, T5 |
| R14 No key, network or paid call | T1, T3 |
| R15 Index problems stop the run | T1, T3 |
| R16 Decision recorded | T6 |
