# 004-hybrid: vector and keyword search in Qdrant

**Status:** Draft, awaiting approval
**Depends on:** 001-ingestion (complete 2026-12-21), 002-test-set (complete 2026-12-22), 003-baseline (complete 2026-12-23)
**Used by:** 005-answers, 006-api, 008-reranker

## Goal

Build the search the live app will use: Qdrant, combining vector search with BM25 keyword search. Score it with the same script, chunks, vectors and questions as the baseline, and save an honest "after" result, better or not. What counts as "better" is fixed here, before any hybrid score is seen.

## Inputs and outputs

**Inputs**

- The chunk files, `eval/questions.jsonl` version 1.0, and the saved vectors in `data/embeddings/`, all unchanged since 003
- The "before" result, `eval/results/003-baseline/2026-12-23-142442-72085e8.json`
- A Qdrant database (open question 1), with its address and key in `.env`

**Outputs**

| Output | Contents |
|---|---|
| Qdrant index | Set 1 and Set 2, kept separate, with vector and keyword search |
| A command that rebuilds the index | Needed because a free Qdrant database is deleted after about 4 weeks without use (plan section 1.3) |
| Result files in `eval/results/004-hybrid/` | One for each run, in the same format as 003 |
| Comparison file in the same folder | Before and after side by side, with every question that moved |
| Decision record in `docs/decisions/` | Which search goes forward, with the evidence |

## What we know

**Room to improve,** from the saved "before" result:

| | Set 1 final | Set 1 tuning | Set 2 |
|---|---|---|---|
| Scored questions | 72 | 30 | 25 |
| Recall@5 | 100% | 100% | 96% (1 miss) |
| MRR | 0.9178 | 0.9111 | 0.915 |
| Questions whose first correct section isn't at position 1 | 11 | 5 | 3 |
| Questions that need several sections, with one missing from the top 5 | 4 of 11 | 1 of 3 | 3 of 3 |
| Current-version questions with an older version ranked above | 4 of 7 | 0 of 3 | 0 of 1 |

**What this means**

- Recall@5 can't rise on Set 1, and can rise by one question on Set 2. It can fall on both.
- By the rule in R10, at least 6 questions must improve, with none getting worse, before we can call it a clear improvement. **Only the ranking of Set 1 final has enough room for that.** Everywhere else, the most we can report is a count.
- Keyword search has no reason to prefer a current policy over an old one, because both use nearly the same words. We don't expect it to fix that problem.

**About Qdrant,** checked on 2026-12-23:

- Qdrant can combine vector and BM25 results inside the database, and can turn text into BM25 form on its server. We haven't confirmed that the free cloud plan includes the BM25 part.
- The current LangChain library for Qdrant (`langchain-qdrant` 1.2.0) requires an older Qdrant client (below 1.16) than the latest one (1.21.0). The plan must check that the versions we use work together.

## Requirements

### Index

**R1. Every chunk is indexed once, unchanged, with its details.**
Check: the index holds exactly 406 Set 1 and 766 Set 2 chunk IDs, with no duplicates. The stored details of every chunk match the chunk file.

**R2. The two sets are searched separately.** Keyword statistics, such as how rare a word is, also come from one set only.
Check: across all 150 questions, no result comes from the other set. A test shows that adding chunks to one set doesn't change the results of the other.

**R3. The vectors are the ones saved in 003.**
Check: the run makes no embedding calls for chunks or questions, and its vector checksum equals the one in the "before" file.

**R4. Keyword search uses the same text that was embedded:** title, heading and chunk text.
Check: a test finds a chunk by a word that appears only in its title.

**R5. One command rebuilds the whole index from the saved files.**
Check: after the index is deleted, the command restores it, and the 150 questions give the same top 10 as before.

### Search

**R6. Hybrid search combines the vector and keyword rankings into one list of 10 chunks.** It has no reranking, question rewriting or status filter.
Check: tests with made-up data show that a chunk found only by keywords can reach the list, and so can one found only by vectors. The settings in the result file list the other features as off.

**R7. Vector search alone is also run in Qdrant, as a control.** It shows whether a change comes from keyword search or from the new database.
Check: its Recall@5 and MRR equal the baseline's for each set and part. Any question whose top 5 differs is listed. If the scores differ, the cause is found before the hybrid result is reported.

**R8. The same question always gives the same order.** Combined rankings often produce equal scores, so ties need a fixed rule.
Check: two runs give identical question lines, and a test with equal scores gives the same order each time.

### Fair comparison

**R9. The scoring is the same as in 003.**
Check: `scripts/eval/score.py` is unchanged since the "before" commit. The question file and chunk checksums equal those in the "before" file. If any differ, the comparison stops.

**R10. "Clearly better" and "clearly worse" follow a rule fixed in advance.** For each set and part, count the questions whose first correct section moved up and those where it moved down. The difference is clear only if a two-sided sign test gives less than 0.05 (proposed). For example, 6 up and 0 down is clear, and so is 8 up and 1 down. 5 up and 0 down isn't. Anything else is reported as "no clear difference".
Check: tests give the expected verdict for 5-0, 6-0, 7-1, 8-1 and 0-6. The comparison file gives the counts and the verdict for each set and part.

**R11. The comparison shows what got worse as well as what got better.** It covers Recall@5, MRR, all sections found, older version above, and question types.
Check: the file lists the ID and both positions of every question that moved. The counts match the two result files when recalculated.

**R12. Settings are fixed in the plan before the first scored hybrid run, and one hybrid version is scored.** Any repeat needs a bug and a written reason.
Check: the settings in the result file match the approved plan. Every run is kept.

### Running it

**R13. The saved result comes from committed code and records how it was made,** as in 003 R12-R15. It also records the Qdrant version and where it ran.
Check: no field is missing, there are no uncommitted changes, and the file holds no chunk text.

**R14. Keys are never exposed, and tests don't need them.**
Check: all tests pass with no keys and no network. A missing address or key gives a message that names it. No saved file or error message contains a key.

**R15. A database problem stops the run with a clear message.** This covers one that is unreachable, suspended, or missing chunks.
Check: a test for each case stops, names the problem and saves no result.

**R16. The choice of search for 005 is recorded, with its evidence.**
Check: the decision record gives the options, both results, the verdict from R10 and the user's decision.

## Metrics

Set 1 final, Set 1 tuning and Set 2 are reported separately.

| Metric | How it's measured | Before | Target |
|---|---|---|---|
| Recall@5 | As in 003 | 100% / 100% / 96% | Project target: 85-90%+. No drop on any set (proposed) |
| MRR | As in 003 | 0.9178 / 0.9111 / 0.915 | Project target: 0.75+ |
| Ranking verdict | R10 | - | Reported, no target |
| All sections found | As in 003 | 7 of 11 / 2 of 3 / 0 of 3 | Reported, no target |
| Older version above | As in 003 | 4 of 7 / 0 of 3 / 0 of 1 | Reported, no target |

**This feature is done when the comparison is measured correctly and saved, even if hybrid search doesn't help.**

## Out of scope

- Making the app prefer the current policy over an old one, for example with a status filter (005-answers)
- Generating answers (005-answers)
- Rerankers and search delay (008-reranker)
- Connecting the live backend to Qdrant, and its memory use (006-api)
- The weekly test that keeps the free database active (plan section 1.3). The plan doesn't assign this to a spec yet
- README results table (`/update-results`, after this feature)
- Changing chunks, vectors, questions or scoring

## Open questions

1. **Where should Qdrant run?** Recommendation: the free Qdrant Cloud plan for the real index and scored runs, because the live app will use it, and a small local version for tests. You would need to create a free account. This stores the policy text in your private Qdrant database. For Set 2, that includes 2 GSA PDFs that aren't cleared for publishing. The database isn't public, but if you'd rather not, Set 2 can store everything except the text.
2. **Should we tune the hybrid settings on the Set 1 tuning part?** Recommendation: no. Only 5 of its 30 questions have room to improve, so tuning would mostly fit noise. We use Qdrant's documented default settings, written into the plan first.
3. **What if hybrid isn't clearly better?** Your constitution says a new component stays only if a measured result shows that it helps, but the locked plan names hybrid search as the final version. Recommendation: use hybrid if Set 1 final is clearly better and nothing is clearly worse. Otherwise, use vector search alone in Qdrant, and update the plan to say so. You make the final decision when you see the numbers.
4. **Is the rule in R10 acceptable?** Recommendation: yes. It stops us from calling a one or two question change an improvement. The cost is that a small but real gain will be reported as "no clear difference".

## Done when

- [ ] Both sets are indexed in Qdrant, and every check in R1-R16 passes
- [ ] The vector-only control and the hybrid result are saved from committed code
- [ ] The before and after comparison is saved, better or not
- [ ] The user has chosen the search for 005, and the decision is recorded
- [ ] The user has reviewed the results
