# PolicyLens

PolicyLens answers questions about HR and IT security policies. It cites the policy section behind each claim, and is designed to say "I don't know" when the documents don't cover the question.

> **Synthetic policies for a fictional company. Not real HR, legal or security advice.**

## Status

In progress. Search, written answers, the API and the web page are built and measured on a laptop. Nothing is online yet, so there is no live demo.

| Step | State |
|---|---|
| Policy documents | Done |
| PDFs to section chunks | Done |
| Test questions | Done |
| Baseline search | Done |
| Hybrid search experiment | Done |
| Cited answers and "I don't know" | Done |
| More complete answers experiment | Done, not used |
| API | Done, runs on a laptop |
| Web app | [Done](eval/results/007-react-ui/report.md), runs on a laptop |
| Reranker test | Planned |
| Putting the app online | Next |

## Results

Everything here was measured on a laptop. Nothing is live yet.

### Search

Did the right policy section come back, and how high?

<!-- results:start (written by scripts.eval.readme, don't edit by hand) -->

**Set 1, final questions: synthetic policies** (72 answerable questions)

| Search | Recall@5 | MRR | Compared with the baseline | Status |
|---|---|---|---|---|
| [Chroma, vector search](eval/results/003-baseline/2026-12-23-162958-a6bb0ce-baseline.json) | 100.0% (72 of 72) | 0.9178 | - | Baseline |
| [Qdrant Edge, vector search](eval/results/004-hybrid/2026-12-23-162959-a6bb0ce-qdrant-vector.json) | 100.0% (72 of 72) | 0.9178 | No clear difference (0 up, 0 down) | **Chosen for the app**, not live yet |
| [Qdrant Edge, hybrid search (vector + BM25)](eval/results/004-hybrid/2026-12-23-162959-a6bb0ce-hybrid.json) | 98.6% (71 of 72) | 0.8888 | No clear difference (2 up, 7 down) | Experiment, not used |

**Set 2: real GSA policies** (25 answerable questions)

| Search | Recall@5 | MRR | Compared with the baseline | Status |
|---|---|---|---|---|
| [Chroma, vector search](eval/results/003-baseline/2026-12-23-162958-a6bb0ce-baseline.json) | 96.0% (24 of 25) | 0.915 | - | Baseline |
| [Qdrant Edge, vector search](eval/results/004-hybrid/2026-12-23-162959-a6bb0ce-qdrant-vector.json) | 96.0% (24 of 25) | 0.915 | No clear difference (0 up, 0 down) | **Chosen for the app**, not live yet |
| [Qdrant Edge, hybrid search (vector + BM25)](eval/results/004-hybrid/2026-12-23-162959-a6bb0ce-hybrid.json) | 96.0% (24 of 25) | 0.9373 | No clear difference (2 up, 1 down) | Experiment, not used |

Test set version 1.1. Scores are rounded down.

<!-- results:end -->

- **Recall@5:** the share of questions with a correct section in the top 5 results. The project target is 85-90% or more.
- **MRR:** 1 if the first correct section is in first place, 1/2 for second place and so on, averaged. The project target is 0.75 or more.
- **Up and down:** how many questions had their first correct section move higher or lower than in the baseline.
- **Clearly better or worse:** a two-sided sign test on those questions gives less than 0.05. This rule was fixed before any hybrid score was seen.

### Written answers

The app gives `gpt-6-luna` the 8 closest sections, and the model answers in short claims that each cite a section. A second set of instructions for the same model judged the answers, and I graded 36 of them by hand. These are the first of two final runs. The targets were set before the runs.

**Set 1, final questions: synthetic policies**

- **Claims supported by the policies:** 100 of 103 (97.0%). Target: 90% or more.
- **Citations that support their claim:** 109 of 110 (99.0%). Target: 90% or more.
- **Said "I don't know" when the policies don't cover the question:** 13 of 13. Target: 85% or more.
- **Correct answers, with nothing needed left out:** 56 of 72 (77.7%). **This missed the target of 85% or more.**

**Set 2: real GSA policies**

- **Claims supported by the policies:** 33 of 34 (97.0%). Target: 90% or more.
- **Citations that support their claim:** 37 of 37. Target: 90% or more.
- **Said "I don't know" when the policies don't cover the question:** 5 of 5. Target: 85% or more.
- **Correct answers, with nothing needed left out:** 14 of 25 (56.0%). **This missed the target of 85% or more.**

Of the 27 answers not marked correct, the judge called 25 incomplete and 2 wrong. The judge and I agreed on 37 of 39 claims, but on only 26 of 36 whole answers, so "correct answers" is the least certain score. [Read the full report](eval/results/005-answers/report.md).

### API speed and cost

The finished backend was asked all 120 Set 1 questions, one at a time, on a laptop. A small server will probably be slower, so this will be measured again online.

- **Failures:** 0 of 120
- **Time to a full answer:** half took 0.84 seconds or less, and 95% took 2.68 seconds or less
- **Cost:** $0.2601 per 1,000 questions
- **Peak memory:** 297.9 MB

[Read the full report](eval/results/006-api/report.md).

### What I learned

**Hybrid search didn't earn its place.** Adding keyword search showed no clear difference from vector search alone, so I kept the simpler version. In every question that got worse, the correct section ranked lower by keywords than by meaning. The policies share many everyday words, so matching words often pointed to another section. This doesn't prove that hybrid search is worse: the difference is small enough to be chance. [Read the decision](docs/decisions/004-search-for-answers.md).

**The new database changed nothing by itself.** Vector search in Qdrant Edge gave the same scores as in Chroma, so any change in the hybrid row comes from keyword search.

**Old policies are handled when the answer is written, not in search.** Search sometimes ranks a superseded policy above the current one. The model sees which sections are superseded, and in the final runs the judge found no answer that gave an old rule as the current one.

**Longer answers weren't good enough to switch to.** A second version gave the model 16 sections and asked for every condition that matters. On new questions, it never wrongly suggested that no rule exists, but it answered 3 of 8 Set 1 questions that it should have declined, against 1 of 8 for the first version. By a rule fixed before any score was seen, the first version stays. It was close: in the second runs, both answered 2 of 8. [Read the decision](docs/decisions/006-complete-answers.md).

**The app has a known weakness.** When search misses a section, an answer can suggest that no rule exists. In the first run of that same experiment, the version in use did this for 8 of 40 questions in Set 1 and 8 of 20 in Set 2. The API now says "I didn't find this part" and warns that an answer may leave something out. That makes the gap clearer, but doesn't remove the weakness.

**Streaming hardly saves time here.** Each claim is shown only after its citations are checked. But the model spends most of its time before it writes, so answers with one claim appeared a median of 0.05 seconds before they finished.

### How to read these numbers

- The test set is small. One question is worth about 1.4 points of Recall@5 in Set 1 and 4 points in Set 2.
- Set 1 is synthetic and clearly written, so it may be easier than real document collections. Set 2 checks the same search on real documents.
- The test set also has questions that the documents don't answer. They don't count in the search scores. They test "I don't know" instead.
- Another 30 answerable Set 1 questions are kept apart for choosing settings. Their search scores are in the linked files.
- Answers vary a little between runs. The reports show both final runs.

## Documents

- **Set 1:** 40 synthetic HR and IT security policies, written for this project. [Details](data/synthetic/README.md).
- **Set 2:** 10 real policy documents from the U.S. General Services Administration (GSA). PolicyLens is not connected with GSA, and GSA does not endorse it. [Credits and links](data/gsa/README.md).

## How it works

```text
policy PDFs -> pymupdf4llm -> section chunks -> OpenAI embeddings -> Qdrant Edge
question -> usage limits -> top 8 sections -> gpt-6-luna -> citations checked -> answer with sources
```

Built with Python, LangChain, OpenAI `text-embedding-3-small`, OpenAI `gpt-6-luna`, FastAPI, Chroma for the baseline and Qdrant Edge for the app. The page is built with React, Vite, TypeScript and Tailwind.

The API uses only the synthetic policies. It limits how much each visitor can ask and what it can spend in a day. GitHub Actions runs the free tests on every push.

## Run the search tests

You need Python 3.13, [uv](https://docs.astral.sh/uv/) and an OpenAI API key. Put the key in a file named `.env`, as `OPENAI_API_KEY=...`. Git ignores that file.

```bash
uv sync
uv run python scripts/corpus/fetch_gsa.py                        # download the GSA PDFs that aren't in this repository
uv run python -m policylens.ingestion                            # turn the PDFs into section chunks
uv run --env-file .env python -m policylens.search.build         # create embeddings (paid) and the Chroma index
uv run python -m policylens.search.build_hybrid                  # build the Qdrant Edge index
uv run python -m scripts.eval.run qdrant-vector --reason "try it"  # score the search
uv run pytest
```

## Run the API

After the first five commands above, which build the index:

```bash
uv run python -m policylens.api.package                          # gather what the app needs, from the synthetic policies only
uv run --env-file .env python -m policylens.api                  # start it on http://127.0.0.1:8000
```

Then ask a question in another terminal. Each one is a paid OpenAI call, and costs well under a cent:

```bash
curl -N http://127.0.0.1:8000/api/ask -d '{"question": "How many days of annual leave can I carry over?"}'
```

## How the project is run

Each feature has a written spec, plan and task list in [`specs/`](specs), approved before any code is written. Important choices are in [`docs/decisions/`](docs/decisions), and every scored run is kept in [`eval/results/`](eval/results), including the disappointing ones.
