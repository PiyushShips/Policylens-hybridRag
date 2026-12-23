# PolicyLens

PolicyLens answers questions about HR and IT security policies. It is designed to cite the exact policy section behind each answer, and to say "I don't know" when the documents don't cover the question.

> **Synthetic policies for a fictional company. Not real HR, legal or security advice.**

## Status

In progress. Search is built and measured. Written answers, the API and the web app come next, so there is no live demo yet.

| Step | State |
|---|---|
| Policy documents | Done |
| PDFs to section chunks | Done |
| Test questions | Done |
| Baseline search | Done |
| Hybrid search experiment | Done |
| Cited answers and "I don't know" | Next |
| API, web app and reranker test | Planned |

## Results

These are search results only: did the right policy section come back, and how high? Answer quality, speed and cost haven't been measured yet.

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

### What I learned

**Hybrid search didn't earn its place.** Adding keyword search showed no clear difference from vector search alone, so I kept the simpler version. In every question that got worse, the correct section ranked lower by keywords than by meaning. The policies share many everyday words, so matching words often pointed to another section. This doesn't prove that hybrid search is worse: the difference is small enough to be chance. [Read the decision](docs/decisions/004-search-for-answers.md).

**The new database changed nothing by itself.** Vector search in Qdrant Edge gave the same scores as in Chroma, so any change in the hybrid row comes from keyword search.

**Old policies are still a problem.** Search sometimes ranks a superseded policy above the current one. The answer step has to handle that.

### How to read these numbers

- The test set is small. One question is worth about 1.4 points of Recall@5 in Set 1 and 4 points in Set 2.
- Set 1 is synthetic and clearly written, so it may be easier than real document collections. Set 2 checks the same search on real documents.
- The test set also has questions that the documents don't answer. They don't count here, and will be used to test "I don't know".
- Another 30 answerable Set 1 questions are kept apart for choosing settings. Their scores are in the linked files.

## Documents

- **Set 1:** 40 synthetic HR and IT security policies, written for this project. [Details](data/synthetic/README.md).
- **Set 2:** 10 real policy documents from the U.S. General Services Administration (GSA). PolicyLens is not connected with GSA, and GSA does not endorse it. [Credits and links](data/gsa/README.md).

## How it works

```text
policy PDFs -> pymupdf4llm -> section chunks -> OpenAI embeddings -> Qdrant Edge -> top sections
```

Built with Python, LangChain, OpenAI `text-embedding-3-small`, Chroma for the baseline and Qdrant Edge for the app. FastAPI and React come later.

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

## How the project is run

Each feature has a written spec, plan and task list in [`specs/`](specs), approved before any code is written. Important choices are in [`docs/decisions/`](docs/decisions), and every scored run is kept in [`eval/results/`](eval/results), including the disappointing ones.
