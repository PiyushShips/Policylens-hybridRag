# 003-baseline: plan

**Status:** Approved 2026-12-23
**Spec:** `spec.md`, approved 2026-12-23

## Approach

Each chunk is turned into a vector once with OpenAI, and the vectors are saved on the laptop. They are loaded into Chroma, with one collection for each set. For each question, Chroma returns the 10 closest chunks. A separate scoring module compares those chunk IDs with the correct sections and saves one result file per run. Scoring only sees a ranked list of chunk IDs, so 004 and 008 can plug in a different search and be scored in exactly the same way.

No scores are seen until the last task. The real vectors are built and Chroma is checked in T3, but only by comparing its rankings with an exact calculation, not with the correct answers. That keeps the settings below fixed before the first score (R16).

## Fixed settings

These can't change after the first scored run, except to fix a bug with the reason recorded (R16).

| Setting | Value |
|---|---|
| Embedding model | `text-embedding-3-small`, full size (1,536 numbers) |
| Chunk text embedded | Title, then heading, then a blank line, then the chunk text. The heading line is left out for the 21 Set 2 chunks whose heading is "unknown" |
| Question text embedded | The question exactly as written |
| Closeness measure | Cosine similarity |
| Chroma search width | `ef_search` and `ef_construction` both 1,000, more than the 766 chunks in the larger set |
| Results per question | 10 chunks. Recall uses the top 5, MRR the top 10 |
| Equal scores *(added 2026-12-23, during T2)* | Scores are rounded to 5 decimals, and equal ones go in chunk ID order. 20 results are fetched and cut to 10, so a tie at the cut-off is settled the same way |
| Keyword search, reranking, question rewriting, status filter | All off |

## Components and files

```text
policylens/search/
  embeddings.py     # text to embed, saved vectors, token limit, OpenAI calls
  baseline.py       # Chroma index, search, and the exact calculation it is checked against
  build.py          # embed everything and check Chroma  (python -m policylens.search.build)
scripts/eval/
  inputs.py         # load and check the questions and chunks (R20)
  score.py          # hits, Recall@5, MRR and breakdowns; knows nothing about Chroma
  results.py        # build, check and save the result file
  run.py            # run one search on all questions  (python -m scripts.eval.run)
tests/search/       # made-up vectors, no key, no network
tests/eval/         # made-up search results
.claude/skills/run-eval/SKILL.md
docs/decisions/002-baseline-search.md
data/embeddings/    # saved vectors, not in git
data/chroma/        # the index, not in git
eval/results/003-baseline/   # one JSON file per run
```

Also changed:
- `pyproject.toml` and `uv.lock`: the new libraries and test paths
- `.gitignore`: the two new data folders
- `policylens/ingestion/report.py`: `git_state` currently looks for uncommitted changes only in `policylens` and `data`. It gets an option to check `scripts`, `eval/questions.jsonl`, `pyproject.toml` and `uv.lock` as well (R15). Existing callers behave as before
- `CLAUDE.md`: new commands, once they have been run

Reused from 002: `load` and `validate` for questions, `load_chunks`, `check_sections` and `section_key`.

Commands:
- `uv run --env-file .env python -m policylens.search.build`: embed anything new, build the index, and compare Chroma with the exact calculation. Shows no scores
- `uv run --env-file .env python -m scripts.eval.run baseline --reason "..."`: run and score all 150 questions and save the result

## Libraries

All are part of the locked stack or are installed with it. Versions were checked on 2026-12-23. They installed together on Python 3.13 in a trial folder.

| Library | Version | Used for |
|---|---|---|
| `langchain-openai` | 1.8.11 | Calling the embedding model |
| `langchain-chroma` | 1.2.0 (with `chromadb` 1.5.9) | The index and search |
| `numpy` | 2.5.5, already required by `langchain-chroma` | Saving vectors and the exact calculation |

`langchain-chroma` goes in its own `baseline` dependency group. It is installed by default on the laptop, but can be left out on Render, where memory is limited and Chroma isn't used.

## Data formats

**Saved vectors, `data/embeddings/text-embedding-3-small.npz`:** three matching lists: the SHA-256 of each embedded text, its vector and its token count. Text that changes gets a new SHA-256, so it is embedded again. Nothing else is.

**A search** takes a set number and a question, and returns up to 10 `(chunk_id, score)` pairs, best first. A higher score is better. Chroma returns distances, where lower is better, so the baseline returns 1 minus the distance.

**Result file, `eval/results/003-baseline/<date>-<time>-<commit>.json`:**

| Field | Contents |
|---|---|
| `run` | Date and time, git commit, uncommitted changes, search name, reason |
| `settings` | Every row of the fixed settings table |
| `inputs` | Test set version, SHA-256 of the question file, both chunk files and the vectors used |
| `tokens` | Tokens for all vectors used, and tokens paid for in this run |
| `scores` | `set1_final`, `set1_tuning` and `set2`. Each has the question count, hits, Recall@5, MRR, all-sections-found, breakdowns by type and wording, and the superseded count |
| `exact_check` | Recall@5 and MRR from the exact calculation, and any question whose top 5 differs |
| `questions` | 150 lines, as below |

One question line, with made-up values and only 2 of its 10 results shown:

```json
{"id": "S1-014", "scored": true, "results": [["HR-01:3:1", 0.6123], ["HR-01:4:1", 0.5871]], "first_hit": 1, "hit_at_5": true, "all_found_at_5": true}
```

For unanswerable questions, `scored` is false and the last three fields are null.

## Choices and tradeoffs

| Choice | Alternatives | Why |
|---|---|---|
| Set Chroma's search width above the number of chunks | Chroma's defaults | In a trial with 766 made-up vectors and 150 queries, the defaults gave a different top 5 from the exact answer for 7 queries. A width of 1,000 gave none. Otherwise 004 could look better just because Chroma missed something |
| Save vectors in our own small file | LangChain's cache; keeping them only in Chroma | 004 needs the same vectors in Qdrant. One file that both can load keeps the comparison fair |
| Load the vectors into Chroma directly, and search through LangChain | Let LangChain embed while loading | LangChain would embed the stored text. We embed title + heading + text, but store the chunk text unchanged (R1) |
| Rebuild the index on every run | Reuse it when nothing changed | It is made from saved vectors, so it costs nothing, and an out-of-date index can't be scored by mistake |
| Count tokens locally, before each call | Read OpenAI's count afterwards | The limit has to stop the call before it's paid for (R18). LangChain doesn't return OpenAI's count |
| Load the key with `uv run --env-file .env` | The `python-dotenv` library | No extra library, and tests never load the key by accident |
| `scripts.eval.run` refuses to score uncommitted code unless `--allow-uncommitted` is given | Only record it | Prevents an accidental "before" result that can't be traced to a commit |
| Require `--reason` | Optional note | Every repeat run must say why it was made (R16) |
| "Older version" means a superseded document whose ID starts with the correct document's ID, such as `HR-01-OLD` for `HR-01` | A lookup table | Works for both sets, and other policies' old versions don't count by mistake |
| No LangChain chain (LCEL) yet | Wrap search in a chain now | There is only one step. The chain starts in 005, when search feeds the answer model |

## Cost

Counted locally on 2026-12-23: 49,083 tokens for Set 1, 193,031 for Set 2 and 2,425 for the questions, about 245,000 in total. At OpenAI's listed price of $0.02 per million tokens, a full build should cost about half a cent (estimate). The longest text is 1,050 tokens, within the model's 8,192 limit.

## Risks

| Risk | How we find out early |
|---|---|
| **Main risk: Chroma misses close chunks in the real data, so the baseline looks worse than vector search really is.** The trial used made-up vectors, and real ones may be packed together differently | T3 compares Chroma with the exact calculation for all 150 questions, before any scoring. If they differ, we stop and fix the width before a score exists |
| The OpenAI key doesn't work or the account has no credit | T3 is the first paid call. It embeds one short text first and stops with a clear message if that fails |
| An OpenAI error message includes part of the key | Login errors are replaced with our own message. A test checks this with a made-up key |
| A connection fails partway through | Vectors are saved after each batch, so a rerun only embeds the rest |
| LangChain or Chroma sends usage data or traces to outside services | Chroma's usage reporting and LangSmith tracing are turned off in code, and the tests run with the network blocked |
| A scoring bug gives a believable but wrong number | Scoring is tested on hand-worked examples in T4, before any real score. In T7, scores are recalculated from the saved lines, and 5 hits and 5 misses are checked by hand |
| Someone wants to change a setting after seeing a low score | Settings are fixed above, and every run is kept with its reason |

## Coverage

| Requirement | Tasks |
|---|---|
| R1 Every chunk indexed once | T2, T3 |
| R2 Sets kept separate | T2, T7 |
| R3 Embeddings saved and reused | T1, T3 |
| R4 Vector search only | T2, T5 |
| R5 Matches exact calculation | T2, T3, T7 |
| R6 All run, answerable scored | T5, T7 |
| R7 What counts as a hit | T4 |
| R8 All sections found | T4 |
| R9 MRR | T4 |
| R10 Reported separately | T4, T7 |
| R11 Breakdowns | T4 |
| R12 Run details saved | T5 |
| R13 Question lines saved | T5, T7 |
| R14 No document text | T5 |
| R15 Committed and repeatable | T5, T7 |
| R16 Settings fixed | T5, T7 |
| R17 Works with another search | T5 |
| R18 Cost limit | T1, T3 |
| R19 Key never exposed | T1, T5 |
| R20 Input problems stop the run | T5 |
| R21 `/run-eval` skill | T6, T7 |
