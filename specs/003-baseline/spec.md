# 003-baseline: simple vector search and the eval script

**Status:** Approved 2026-12-23. Complete 2026-12-23
**Depends on:** 001-ingestion (complete 2026-12-21), 002-test-set (complete 2026-12-22)
**Used by:** 004-hybrid, 005-answers, 008-reranker

## Goal

Build the simplest reasonable search over the policy chunks, using vector search in Chroma, and score it on the frozen test set. The scores are the "before" numbers that hybrid search is compared with in 004. The eval script built here is reused by later features, so every version is scored in the same way.

## Inputs and outputs

**Inputs**

- `data/chunks/set1.jsonl` (406 chunks) and `data/chunks/set2.jsonl` (766 chunks), from 001
- `eval/questions.jsonl`, version 1.0, from 002
- `OPENAI_API_KEY` in `.env`

**Outputs**

| Output | Contents | Committed? |
|---|---|---|
| Saved embeddings | One vector for each chunk and question, reused by 004 | No |
| Chroma index | Set 1 and Set 2, kept separate, on the laptop | No |
| Eval script | Runs the questions through a search and scores the results | Yes |
| Result files in `eval/results/003-baseline/` | One file per run, with scores, settings and a line for each question | Yes |
| `/run-eval` skill | The steps and rules for running an eval (plan section 2.4) | Yes |

## What we know about the data

Counted on 2026-12-23 from the chunk and question files.

| Finding | Why it matters |
|---|---|
| In Set 1, every section is exactly one chunk. In Set 2, 91 sections are split into several chunks, and 10 of the 25 answerable questions depend on one of them | Scoring must say whether "top 5" means chunks or sections (decision 1) |
| 14 Set 1 questions and 3 Set 2 questions need more than one section | A hit needs a definition (R7) |
| 365 of 406 Set 1 chunks don't contain their policy's title. In Set 2, 152 chunks don't contain their section heading | A chunk's text alone may not show which policy it's from (decision 2) |
| 43 Set 1 chunks and 14 Set 2 chunks are from superseded documents | An old version can be returned in place of the current one (decision 3) |
| 78 Set 2 chunks have an "unknown" section | They can be returned, but can never count as correct |
| Answerable questions: 30 in Set 1 tuning, 72 in Set 1 final, 25 in Set 2 | One question moves the score by about 3.3, 1.4 and 4 points, so small differences mean little |

## Requirements

### Building the index

**R1. Every chunk is indexed once, unchanged, with its details.**
Check: the index holds exactly 406 Set 1 and 766 Set 2 chunk IDs, with no duplicates. The stored text and details of every chunk match the chunk file.

**R2. The two sets are searched separately.**
Check: across all 150 questions, no result comes from the other set.

**R3. Embeddings come from `text-embedding-3-small`, and are saved and reused.** 004 must use the same vectors for a fair comparison (constitution 4).
Check: a second run with unchanged inputs makes no embedding calls. Changing a chunk's embedded text causes that chunk to be embedded again.

**R4. The baseline is vector search only.** It has no keyword search, reranking, question rewriting or status filter.
Check: the result file's settings list each of these as off. A test confirms that a question returns both current and superseded chunks when both are closest.

**R5. Search returns the closest chunks.** Chroma may use an approximate method, so it is compared with an exact calculation over all the saved vectors.
Check: Recall@5 and MRR from Chroma equal those from the exact calculation, for each set. Any question whose top 5 differs is listed in the result file.

### Scoring

**R6. All 150 questions are run, and only answerable ones are scored.** Results for the 23 unanswerable questions are saved for 005, but don't affect any score.
Check: the result file has 150 question lines. The scored counts are 30 for Set 1 tuning, 72 for Set 1 final and 25 for Set 2.

**R7. A hit is a correct or also-acceptable section in the top 5.** For questions that need several sections, finding any one of them counts (002, decisions 2 and 6). A section matches on document ID, chapter and section.
Check: tests with made-up results cover a correct section, an also-acceptable section, one of several sections, the right section number in the wrong document, the right section in the wrong chapter, and no match.

**R8. Questions that need several sections also get a stricter score:** the share with every correct section in the top 5. Also-acceptable sections don't count here.
Check: a test where one of two sections is found counts as a hit under R7 and a miss here. The number is reported for each set, with its question count.

**R9. MRR uses the first correct or also-acceptable section in the top 10 (proposed).** The score is 1 divided by its position, or 0 if it isn't in the top 10.
Check: tests at positions 1, 5, 10 and 11 give 1, 0.2, 0.1 and 0.

**R10. Scores are reported by set and part, and never combined across sets.** The Set 1 "before" number is its final part. The tuning part is shown separately.
Check: the result file has separate Recall@5 and MRR for Set 1 tuning, Set 1 final and Set 2. It has no number that mixes the two sets.

**R11. Scores are broken down to show where search fails.** The breakdowns are by question type and by casual or normal wording, each with its question count. For current-version questions, the file also counts how often a superseded chunk from an older version ranks above the first correct section.
Check: the counts in each breakdown add up to the scored total for that set and part.

### Saving results

**R12. Every run is saved with what is needed to repeat it:** date, git commit, whether there were uncommitted changes, all settings, test set version, and checksums of the question and chunk files.
Check: no field is missing. A new run never overwrites an earlier file.

**R13. Each question's results are saved.** Each line has the question ID, the top 10 chunk IDs with their scores, the position of the first hit, and hit or miss.
Check: Recall@5 and MRR recalculated from these lines equal the reported scores.

**R14. Result files contain no document text.** Some GSA PDFs aren't cleared for publishing.
Check: a test confirms that result files hold chunk IDs only, with no chunk text.

**R15. The "before" result comes from committed code, and is repeatable.**
Check: its file records no uncommitted changes. A second run gives the same Recall@5 and MRR.

### Fairness

**R16. Settings are fixed in the plan before the first scored run, and nothing is tuned here.** A bug may be fixed and the run repeated, with the reason recorded. A low score is not a bug.
Check: the settings in the "before" file match the approved plan. Every scored run is kept, with the reason for any repeat.

**R17. The eval script can score a different search without changes to its scoring.**
Check: a test scores a made-up search using the same script and scoring code.

### Cost and safety

**R18. Embedding cost is limited and recorded.** The script stops before calling OpenAI if the text to embed is estimated at more than 1,000,000 tokens (proposed).
Check: a test above the limit makes no call. The result file records the tokens used to build the embeddings.

**R19. The API key is never exposed, and tests don't need it.**
Check: all tests pass with no key and no network. A missing key gives a clear message that names `OPENAI_API_KEY`. No saved file or error message contains the key.

**R20. A problem with the inputs stops the run.** This covers a missing chunk file, mixed test set versions, and a correct section that matches no chunk.
Check: a test for each case stops with a message that names the problem and saves no result.

**R21. The `/run-eval` skill exists and follows the plan:** same questions each time, no editing questions to raise a score, and every run saved and compared.
Check: the skill states each of these rules, and following it produces a valid result file.

## Metrics

Set 1 final, Set 1 tuning and Set 2 are reported separately.

| Metric | How it's measured | Target |
|---|---|---|
| Recall@5 | Scored questions with a hit in the top 5 (R7) | Project target: 85-90%+ |
| MRR | Average score from R9 | Project target: 0.75+ |
| All sections found | Questions needing several sections, with all of them in the top 5 (R8) | None, reported only |

The project targets are for the finished app. **This feature doesn't have to reach them.** It is done when the numbers are measured correctly and saved. The targets may be adjusted after this run, with a written reason (plan section 2.5).

## Out of scope

- Qdrant, keyword search and any comparison with hybrid (004-hybrid)
- Generating answers, citations, refusals and the judge model (005-answers)
- Choosing the current version over a superseded one in answers (005-answers)
- Rerankers and the delay they add (008-reranker)
- API, deployment and response time (006-api)
- Failing GitHub Actions when quality drops (plan rule 2.6.9). The plan doesn't assign this to a spec yet
- README results table (`/update-results`, after 004)
- Changing chunks or questions

## Decisions

Approved by the user on 2026-12-23, following the recommendations in the draft.

1. **"Top 5" means five chunks, not five sections.** That's what the answer model would receive. If one long section takes several of the five places, the score should show that. Set 1 is the same either way.
2. **The embedded text is the policy title, section heading and chunk text.** Most Set 1 chunks don't name their policy, so text alone would make the baseline weak for a reason unrelated to vector search, and 004 would look better than it deserves. 004 uses the same text.
3. **Superseded policies stay in the search.** The results count how often they get in the way (R11). Six questions ask about an old version on purpose, and filtering would make those impossible to answer.
4. **The Set 1 headline number is the final part (72 questions),** because later features may be tuned on the tuning part.
5. **Proposed numbers:** accepted. They are the top 10 cut-off for MRR (R9) and the 1,000,000-token limit (R18). The chunks total about 165,000 words, so the limit leaves room for a full rebuild but stops a runaway loop.

## Done when

- [x] Both sets are indexed in Chroma, and every check in R1-R21 passes
- [x] Recall@5 and MRR are saved as "before" for Set 1 final, Set 1 tuning and Set 2, from committed code
- [x] The scores are shown next to the project targets, better or not
- [x] The `/run-eval` skill is created and has been used for the saved run
- [x] The user has reviewed the results (accepted 2026-12-23)
