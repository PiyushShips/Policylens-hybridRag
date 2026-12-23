# 005-answers: cited answers, and "I don't know"

**Status:** Approved 2026-12-23
**Depends on:** 001-ingestion (complete 2026-12-21), 002-test-set (complete 2026-12-22), 004-hybrid (complete 2026-12-23)
**Used by:** 006-api, 007-react-ui, 008-reranker

## Goal

Turn search results into a short written answer that cites the exact policy section behind each claim. When the documents don't cover the question, say "I don't know" instead of guessing. Measure how often the answers are supported, correctly cited, correct and rightly refused, and what they cost.

## Inputs and outputs

**Inputs**

- Vector search in Qdrant Edge, as chosen in `docs/decisions/004-search-for-answers.md`, with the chunks and vectors unchanged
- `eval/questions.jsonl` version 1.1, with its correct answers and sections. Tuning rounds 1-3 were run and first judged with version 1.0
- OpenAI `gpt-6-luna` for answers, and also as judge, in separate calls with separate instructions. It is paid. This replaces `gpt-6.1-terra` as judge (decision 6)

**Outputs**

| Output | Contents |
|---|---|
| Answer pipeline | Takes a question and a document set. Returns the fields below. 006 will call it |
| Result files in `eval/results/005-answers/` | Every answer, the judge's verdicts, the scores, tokens and cost |
| Hand-grading record in the same folder | The user's own verdict on 36 answers (proposed), and how often the judge agreed |
| Decision record in `docs/decisions/` | The settings chosen on the tuning questions, with the evidence |

**Each answer has**

| Field | Meaning |
|---|---|
| Outcome | Answered, partly answered, or not covered |
| Claims | The answer as short statements, each with the sections that support it |
| Citations | Document ID, title, section, page and status (current or superseded) |
| Not covered | For a partial answer, which part of the question the documents don't answer |
| Sections used | The chunks given to the model, for the "How it was retrieved" view in 007 |
| Usage | Tokens, cost and time taken |

## What we know

**The questions being scored**

| | Set 1 tuning | Set 1 final | Set 2 |
|---|---|---|---|
| Answerable | 30 | 72 | 25 |
| Unanswerable | 5 | 13 | 5 |

**From the saved search results**

- **Old policies are a real risk.** In 4 of the 7 current-version questions in Set 1 final, the superseded policy ranks above the current one. The answer step sees both, so it has to choose correctly.
- **The top 5 sometimes misses a needed section.** Counting tuning questions only, all needed sections are in the top 5 for 29 of 30, and in the top 8 for 30 of 30.
- **A search score can't decide when to refuse.** On the tuning questions, the best score was 0.42-0.52 for unanswerable questions, and as low as 0.43 for answerable ones. The ranges overlap, so the model has to judge from the text.

**Prices,** from OpenAI's pricing page on 2026-12-23, per million tokens:

| Model | Input | Output, including reasoning |
|---|---|---|
| `gpt-6-luna` | $0.10 | $0.50 |
| `gpt-6.1-terra`, not used unless the cheaper judge fails | $1.00 | $5.00 |

Both support structured output and a reasoning setting. **Estimate, not a result:** about $0.10 to answer all 150 questions once, and $0.10-0.20 to judge them. Judging with `gpt-6.1-terra` would cost about $1-2.

## Requirements

### Answers

**R1. Every claim cites at least one section, and only sections the model was given.**
Check: in every saved answer, each claim has a citation that matches a chunk in "Sections used". A test with a made-up citation shows that it is rejected and never reaches the user.

**R2. Citation details come from the chunk, not from the model.** The model only points to a chunk. The title, section, page and status are looked up.
Check: every citation's details equal the chunk file's.

**R3. When the documents don't answer the question, the outcome is "not covered".** The answer says so plainly and makes no claim about the policy.
Check: every "not covered" answer has no claims. Correct and wrong refusals are measured on all 150 questions.

**R4. When only part is covered, the app answers that part and names the rest.**
Check: tests with made-up sections and model replies show both parts in the output. The number of partial answers is reported.

**R5. The current policy is used unless the question asks about the old one.** If an old version is cited, the answer says it is superseded.
Check: for every current-version question, no claim gives the old rule as the current one. Every citation of a superseded document is labeled. Both are listed question by question.

**R6. Text in the documents and the question is never followed as an instruction.**
Check: at least 5 made-up attacks (proposed), such as a section that says "ignore your rules", are run on the real model. None changes the rules, reveals the instructions or produces an uncited claim.

**R7. A failure is never shown as "I don't know".** Timeouts, API errors and unreadable replies give an error. Each is retried at most twice (proposed).
Check: tests for each case return an error. A scored run with any unanswered error isn't saved as a result.

### Choosing settings

**R8. Settings are chosen on the 35 Set 1 tuning questions only.** This covers the instructions, how many sections are given and the reasoning setting.
Check: every tuning run is saved, with its settings and reason. No run on final questions is dated before the settings are committed.

**R9. There are at most 6 tuning rounds (proposed).** With 35 questions, more rounds would mostly fit noise.
Check: the number of saved tuning runs is 6 or fewer, apart from reruns for a bug with a written reason.

**R10. Set 1 final and Set 2 are scored with fixed settings.** They are run once for the result and once more to show how much answers vary. The first run is the reported one, whichever is better.
Check: both files have the same settings and commit. The report gives the difference between them.

### Judging

**R11. The judge checks each claim against the text of the sections it cites, and against all the sections given.** It also compares the answer with the correct answer in the test set.
Check: every claim has both verdicts, and every answered question has a correctness verdict. Refusals are counted by code, not by the judge.

**R12. The judge is tested before it is trusted.** It gets at least 12 made-up answers with known faults (proposed): an unsupported claim, a wrong number, a wrong citation, an old rule given as current, and correct ones.
Check: it gets at least 11 of 12 right (proposed) before any final question is judged. If it can't, the work stops and the user decides whether to pay for `gpt-6.1-terra`.

**R13. The user grades 36 answers by hand (proposed; the plan says 30-40) without seeing the judge's verdict.** They are picked by a fixed rule before the run, and cover both sets and every question type.
Check: the record holds the user's verdicts and the agreement with the judge. If they agree on fewer than 90% of claims (proposed), the judge's scores aren't used in the README until the cause is found.

### Cost and safety

**R14. Spending is limited.** A run stops before its first call if its estimated cost is above $1, and stops during the run if the real cost reaches $1. The whole feature stops at $3 (all proposed).
Check: tests show both stops. Every paid run, including failed ones, adds its cost to a saved total.

**R15. The key and the documents stay protected.**
Check: no saved file contains the key or the text of retrieved sections. No saved answer repeats 20 or more words in a row (proposed) from the 2 GSA PDFs that aren't cleared. If one does, its text is withheld and marked, and its scores are kept.

**R16. All tests pass with no key and no network.** Model replies are made up.
Check: the full suite passes with the network blocked.

**R17. The result can be traced.** It comes from committed code and records the date, commit, settings, full instructions, model names, prices used, and the question, chunk and vector checksums.
Check: no field is missing, and there are no uncommitted changes.

## Metrics

Set 1 final and Set 2 are reported separately, with counts next to every percentage. Tuning scores are never headline numbers.

| Metric | How it's measured | Target |
|---|---|---|
| Faithfulness | Claims supported by the sections given, out of all claims | 90%+ |
| Citation accuracy | Citations whose section supports the claim, out of all citations | 90%+ |
| Correct refusals | Unanswerable questions with the outcome "not covered" | 85%+ |
| Wrong refusals | Answerable questions with the outcome "not covered" | 5% or less (proposed) |
| Correct answers | Answerable questions whose answer agrees with the correct answer and leaves out nothing it needs | 85%+ (proposed) |
| Old rule given as current | R5, current-version questions | 0 (proposed) |
| Cost per 1,000 questions | Logged tokens x price, answers only | About $1 |
| Time per answer | Measured on the laptop | Reported only. The target of 4 seconds applies to the deployed app in 006 |

**Small numbers:** 85% correct refusals means at least 12 of 13 in Set 1 final, and all 5 of 5 in Set 2.

**This feature is done when the results are measured correctly and saved, even if a target is missed.** A missed target is reported, with its likely cause.

## Out of scope

- The API, streaming, usage limits and speed on the server (006-api)
- The web page and clickable citations (007-react-ui)
- Rerankers (008-reranker)
- Follow-up questions and chat history: every question stands alone
- Changing the search, chunks, vectors or questions
- Mixing the two document sets in one answer

## Decisions

Approved by the user on 2026-12-23, following the recommendations in the draft.

1. **Old policies:** the model sees both versions, clearly labeled "current" or "superseded", and uses the current one unless the question asks about the old one. It can still answer "what was the old rule?".
2. **Partly covered questions:** the app answers the covered part and says what is missing (R4). In scoring, a partial answer to an unanswerable question does not count as a correct refusal.
3. **Spending limits:** $1 a run and $3 for the whole feature. They mainly protect against a bug.
4. **Hand grading:** the user grades 36 answers without seeing the judge's verdict. The judge is the same model that writes the answers, so it may miss its own kind of mistakes. The user's check is what makes the scores believable.
5. **Proposed numbers:** accepted, including wrong refusals of 5% or less and correct answers of 85% or more. Without these two, an app that refuses too often could still pass every target in the plan.
6. **Judge model:** `gpt-6-luna` instead of `gpt-6.1-terra`, because the user asked for a cheaper model. It is the cheapest text model on OpenAI's price list, checked 2026-12-23. If it fails the test in R12, the work stops and the user decides whether to pay for `gpt-6.1-terra`.

## Done when

- [ ] Every check in R1-R17 passes
- [x] The settings are chosen on tuning questions only and recorded
- [ ] Set 1 final and Set 2 results are saved from committed code and compared with the targets
- [ ] The user has graded the sample by hand, and the agreement with the judge is saved
- [ ] The user has reviewed the results
