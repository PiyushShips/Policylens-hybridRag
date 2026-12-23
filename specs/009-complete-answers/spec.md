# 009-complete-answers: say everything the person needs

**Status:** Approved 2026-12-23
**Depends on:** 002-test-set, 004-hybrid and 005-answers (all complete)
**Used by:** 006-api, which should serve the improved version. Built before 006, although its number is higher

## Goal

Make answers complete. In 005 the app rarely claimed anything unsupported, but it often left out something the person needed. This feature gives the model every section it needs, gets it to include the conditions that matter, and stops it from suggesting that a policy has no rule when search simply didn't find one. It then measures whether that worked, on new questions.

## Why

From `eval/results/005-answers/report.md`, first final run:

- **Correct answers:** 56 of 72 in Set 1 final and 14 of 25 in Set 2. The target was 85%. Of the 27 others, 25 were incomplete and 2 were wrong.
- **Search missed a needed section in 6 of those 27.** All six needed more than one section.
- **S2-011 was the most serious.** The app said no filing deadline was specified. The policy sets one, in a section the model wasn't given. The app's own wording adds to this: for a partial answer it prints "Not covered by the policy documents", even when it only means "not found".
- **The score itself is uncertain.** Some expected answers include extras the question didn't ask for. The judge and the user agreed on 26 of 36 whole answers.

## Inputs and outputs

**Inputs**

- The chunks, vectors and Qdrant Edge index, unchanged
- The 005 answer pipeline and its settings, as the "before" version
- The 35 Set 1 tuning questions from test set 1.1
- `gpt-6-luna` for answers and as judge

**Outputs**

| Output | Contents |
|---|---|
| New questions | About 80, kept apart from test set 1.1, which stays frozen |
| Improved answer pipeline | Same output fields as 005, so 006 and 007 can use either version |
| Result files in `eval/results/009-complete-answers/` | Before and after on the same new questions, with the judge's verdicts, cost and time |
| Hand-grading record | The user's verdicts on 30 answers (proposed), and the agreement with the judge |
| Decision record | Which version the app uses, with the evidence |

## Requirements

### New questions

**R1. There are about 80 new questions (proposed).** The 005 final questions have been seen, so they can't show whether this feature works.

| | Set 1 tuning | Set 1 final | Set 2 final |
|---|---|---|---|
| Answerable | 16 | 32 | 16 |
| Unanswerable | 4 | 8 | 4 |

Check: the counts are within 3 of these. No new question repeats one from version 1.1 or asks for the same rule.

**R2. At least half of the answerable questions in each column need two or more sections (proposed).** That is where 005 was weakest.
Check: the count of questions with two or more needed sections, for each column.

**R3. Each expected answer separates what is needed from what is extra.** "Needed" points are those without which the person could act wrongly or their question stays unanswered. A comparison nobody asked for is always "extra".
Check: every answerable question has at least one needed point. Every point names the paragraph that states it.

**R4. Every expected answer is checked against the policy text before it is frozen,** because 8 answers had to be corrected in version 1.1. The user reviews every question by hand.
Check: a record shows, for each point, the matching policy sentence and the user's review. The set is frozen with a version number before any answer to a final question is made.

### Answers

**R5. The model is given every section the question needs.**
Check: for each question, whether all needed sections are in "Sections used". Reported as a metric, for before and after.

**R6. An answer states every needed point that is in the sections given.** This covers conditions, limits, deadlines, exceptions and next steps.
Check: the judge gives a verdict for every needed point: stated, left out or contradicted.

**R7. The app never says or suggests that the policies have no rule when it only didn't find one.** It says that it didn't find the information, and suggests checking with the responsible team.
Check: the fixed wording written by code is tested. At least 4 made-up cases (proposed) leave out a section that is needed, and no reply says that there is no rule, limit or deadline. On final questions, every such statement is counted.

**R8. Everything 005 already does well still holds:** claims cite given sections, old policies are labeled, attacks fail, and errors are never shown as "I don't know".
Check: the 005 tests pass, and all 12 of its made-up cases pass on the real model with the final settings.

### Measuring

**R9. Before and after are compared fairly.** Both answer the same new questions, with the same chunks, vectors, judge and code commit.
Check: both files have the same inputs and commit. The 005 scores are never compared with the new ones, because the questions and the scoring differ.

**R10. Settings are chosen on Set 1 tuning questions only,** old and new, in at most 6 rounds (proposed). The rule for choosing is fixed in the plan before the first round.
Check: at most 6 saved rounds, apart from reruns for a named bug. No final answer is dated before the settings are committed.

**R11. The judge is tested again before use,** because it now gives a verdict for each needed point. Its test has at least 16 made-up answers (proposed): correct ones, unsupported claims, a needed point left out, only an extra left out, and "there is no rule" said wrongly.
Check: at least 15 of 16 are right (proposed), and each kind of fault is caught at least once. If not, the work stops and the user decides.

**R12. The user grades 30 final answers without seeing the judge's verdicts (proposed).** They come from the improved version and are picked by a fixed rule before the run.
Check: the judge and the user agree on at least 90% of claims and at least 90% of needed points (proposed). Below either, that score isn't used in the README.

**R13. Final questions are answered twice with each version.** The first run of each is the reported one.
Check: four files, with the difference between runs in the report.

### Cost and safety

**R14. Spending is limited** to $1 a run and $3 for this feature, as in 005 (proposed). It has its own record.
Check: the 005 limit tests pass for the new record too.

**R15. The protections from 005 still apply:** no key or section text in saved files, text from the 2 uncleared GSA PDFs withheld, tests that need no key or network, and results that can be traced to a commit.
Check: the same tests cover the new files.

## Metrics

Set 1 final and Set 2 are reported separately, with counts, before and after.

| Metric | How it's measured | Target |
|---|---|---|
| **Complete answers** | Answerable questions where every needed point is stated and nothing is contradicted | 85%+ |
| All needed sections given | R5 | 90%+ (proposed) |
| Wrongly says there is no rule | R7, on final questions | 0 (proposed) |
| Faithfulness | As in 005 | 90%+ |
| Citation accuracy | As in 005 | 90%+ |
| Correct refusals | As in 005 | 85%+ |
| Wrong refusals | As in 005 | 5% or less |
| Old rule given as current | As in 005 | 0 |
| Cost per 1,000 questions | As in 005 | About $1 |
| Time per answer | Measured on the laptop, before and after | Reported only. The 4-second target applies to the deployed app in 006 |

**Small numbers:** one answerable question is about 3 points in Set 1 final and 6 in Set 2.

**When the improved version is used (proposed, fixed now):** it gives more complete answers in both sets, and misses no target that the 005 version meets. "Clearly better" is said only if a two-sided sign test gives less than 0.05, as in 004. Otherwise the 005 version stays.

**This feature is done when the results are measured correctly and saved, even if a target is missed.**

## Out of scope

- Rerankers (008-reranker). If 008 puts one live, these tests are run again
- The API and speed on the server (006-api), and the web page (007-react-ui)
- Changing the documents, chunks, embeddings or answer model
- Changing test set 1.1 or any 005 result
- Follow-up questions and chat history

## Decisions

Approved by the user on 2026-12-23, following every recommendation below. The numbers marked "proposed" are accepted.

1. **How many new questions?** You would review each one by hand. *Recommendation:* about 80. Fewer would save you time, but one lucky answer would move the score more.
2. **Judge "needed" points only, not extras?** *Recommendation:* yes. It is fairer than 005's scoring. It could also make scores look higher, which is why the 005 version is measured again on the same questions.
3. **How many answers will you grade?** *Recommendation:* 30, marking claims and needed points. A small sample is only useful if each one is checked carefully against the policy text.
4. **Are the rule for using the new version and the proposed numbers right?** *Recommendation:* yes. They need to be fixed before any score is seen.
5. **May I add this feature to the locked plan?** *Recommendation:* yes, one row in section 2.3, saying that 009 is built before 006.

## Done when

- [ ] Every check in R1-R15 passes
- [ ] The new questions are reviewed by the user and frozen
- [ ] Before and after results are saved from committed code and compared with the targets
- [ ] The user has graded the sample, and the agreement with the judge is saved
- [ ] The decision on which version to use is recorded, and the user has reviewed the results
