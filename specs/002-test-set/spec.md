# 002-test-set: test questions with known answers

**Status:** Approved 2026-12-22 (Change 1 approved 2026-12-22)
**Depends on:** 000-corpus (complete 2026-12-20), 001-ingestion (complete 2026-12-21)
**Used by:** 003-baseline, 004-hybrid, 005-answers, 008-reranker

## Goal

Write the questions that every later feature is scored on: about 120 on Set 1 and 30 on Set 2. Each one records the correct answer and the section that contains it, or says the documents don't cover it. Every score in the README depends on this file, so the questions must be correct, reviewed by hand, and fixed in place before any search is built.

## Inputs and outputs

**Inputs**

- Chunk files `data/chunks/set1.jsonl` (406 chunks) and `data/chunks/set2.jsonl` (766 chunks), from 001
- The Set 1 answer key in `data/synthetic/reference/`: `facts.csv` (323 rules), `planted-cases.csv` (65 conflicts, 31 exceptions, 17 gaps) and `policies.csv`
- The Set 2 PDFs in `data/gsa/`, for checking answers

**Outputs**

| Output | Contents |
|---|---|
| `eval/questions.jsonl` | One line per question, both sets |
| Changelog | Every change to the questions after version 1.0, with the reason |
| Report in `eval/results/002-test-set/` | Counts by set, part, question type and policy, and the results of every check below |
| Hand-review record | Who reviewed each question, when, and what was changed |

**Each question has**

| Field | Meaning |
|---|---|
| Question ID | Unique and never reused, for example `S1-042` |
| Set | Set 1 or Set 2 |
| Part | Tuning or final. Set 2 is all final |
| Type | One of the types in R4 or R5 |
| Question | The text, as a user would type it |
| Answerable | Yes or no |
| Correct answer | A short answer, or "not covered" |
| Correct sections | Document ID, chapter and section of each section needed to answer. Empty when not covered |
| Also acceptable | Other sections that state the whole answer on their own, such as a summary appendix that repeats a limit. Usually empty (added 2026-12-22) |
| Rule IDs | The `facts.csv` rules the answer depends on, if any (Set 1 only) |
| Gap ID | The planted gap it is based on, if any |
| Test set version | For example `1.0` |
| Reviewed | Reviewer and date |

## Requirements

### Size and mix

**R1. Set 1 has 120 questions and Set 2 has 30 (both from the plan, "about").** Proposed: Set 1 has 100 answerable and 20 unanswerable; Set 2 has 25 answerable and 5 unanswerable. That gives 25 unanswerable in total, within the plan's 20-30.
Check: the report counts each set and the answerable and unanswerable questions in each. Totals are within ±5 of the planned numbers, and the unanswerable total is 20-30.

**R2. Set 1 questions are spread across the policies.**
Check: at least 30 of the 35 current Set 1 policies have at least one answerable question, and no policy has more than 8 (proposed). The report lists the count for each policy.

**R3. Set 2 questions cover every GSA document.**
Check: each of the 10 documents has at least 2 answerable questions (proposed), and Time and Leave has questions from at least 3 of its chapters (proposed).

**R4. Set 1 answerable questions cover these types (counts proposed):**

| Type | What it tests | Count |
|---|---|---|
| Fact | One rule from one section | 50 |
| Exception | A rule that changes by country or role, for example leave in India | 20 |
| Current version | A topic with a superseded version, where the answer must come from the current one | 8 |
| Old version | Asks about the superseded version on purpose | 4 |
| Two sections | Needs two sections or two policies together | 10 |
| Process | A "how do I" or "what happens if" answer, not a single number | 8 |

Check: the report counts each type, and each is within ±3 of its target.

**R5. Unanswerable questions are realistic.** At least 15 of the Set 1 ones are based on the 17 planted gaps. The rest are near misses: questions an employee could plausibly ask that sit close to a covered topic but aren't answered. None are obviously off-topic, such as general knowledge.
Check: each Set 1 unanswerable question names a gap ID or is marked "near miss". The hand review confirms that none is off-topic.

### Correct answers

**R6. Every correct section exists in the chunks.**
Check: every section listed for an answerable question matches at least one chunk by document ID, chapter and section. Zero unmatched. No correct section is "unknown".

**R7. Set 1 answers agree with the answer key.**
Check: for every question with rule IDs, the correct sections include each rule's section, and the correct answer contains each rule's value. Zero mismatches.

**R8. Exception and version questions use the right rule.**
Check: every Exception question names the role or country and uses that rule, not the general one. Every Current-version question's sections are in the current document only. Every Old-version question's sections are in the superseded document.

**R9. Unanswerable questions really aren't covered.**
Check: for each one, a search of all chunks in its set, using the gap's search terms or terms chosen in the hand review, finds no passage that answers it. The search terms and the result are saved in the report. Every unanswerable question has an empty section list.

**R10. Set 2 answers are checked against the PDF.**
Check: the hand-review record gives the PDF page for every Set 2 answerable question, and confirms that the answer is stated there.

**R18. Sections that repeat the whole answer are recorded as also acceptable** (added 2026-12-22). A section counts only if it states the whole answer by itself. A section that repeats one part of a longer answer is not recorded.
Check: every also-acceptable section matches a chunk under the same rules as R6 and isn't also a correct section. For Set 1 questions with rule IDs, every other section of the same policy that states all of the question's rule values is listed in the report as a candidate. Each candidate is either recorded as also acceptable or marked in the hand review as not a whole answer, with the reason. Every also-acceptable section is confirmed in the hand review. For Set 2 and for Set 1 questions without rule IDs, candidates are found by hand.

### Wording

**R11. Questions don't copy the policy wording** (plan rule 2.6.7).
Check: no question shares a run of 6 or more consecutive words with the text of its correct sections (proposed). Every match found is listed in the report and rewritten.

**R12. Questions are distinct.**
Check: no two questions in a set have the same text. Two questions with the same correct sections and the same answer are flagged, and the hand review keeps or rewrites them.

### Split and freezing

**R13. Set 1 is split into tuning (about 30%) and final.** The split keeps the mix: every type, and unanswerable questions, appear in both parts.
Check: tuning holds 33-39 of the Set 1 questions (proposed: 30% of 120 ±3). Every type in R4 and R5 has at least one question in each part. Repeating the split gives the same result.

**R14. All of Set 2 is final.**
Check: no Set 2 question is marked tuning.

**R15. The test set is frozen once approved.** Version 1.0 is the approved file. Any later change, such as fixing a wrong answer, gets a new version number and a changelog entry with the reason. Questions are never changed to raise a score (constitution 3).
Check: the file and the report both state the version. After approval, every change to `eval/questions.jsonl` has a matching changelog entry.

### Review

**R16. The user reviews every question by hand** (from the plan).
Check: all 150 questions have a reviewer and date in the hand-review record. Questions that were edited or removed are listed with the reason.

**R17. Building the test set calls no paid service.** Answers come from the answer key, the chunks and the PDFs, not from a search system or a model API.
Check: the build steps need no API key, and the report records that no search results were used to choose correct sections.

## Metrics

| Metric | How it's measured | Target |
|---|---|---|
| Correct sections found | Answerable questions whose every section matches a chunk (R6) | 100% |
| Answer key agreement, Set 1 | Questions with rule IDs whose sections and values match `facts.csv` (R7) | 100% |
| Hand review | Questions with a reviewer and date (R16) | 100% |
| Copied wording | Questions with a 6-word run from their sections (R11) | 0 (proposed) |
| Candidates settled | R18 candidates either recorded as also acceptable or rejected in the hand review | 100% |

This feature produces no search score. The first Recall@5 and MRR come from 003.

## Out of scope

- Running any search or measuring Recall@5 and MRR (003-baseline)
- Generating answers or judging them, including the refusal rate (005-answers)
- The eval script that reads this file (003-baseline)
- Questions about documents outside the 50 in the corpus, and questions in other languages
- Multi-turn conversations: every question stands alone

## Decisions

Approved by the user on 2026-12-22, following the recommendations in the draft.

1. **Who writes the questions:** Claude drafts them in batches of about 30, and the user reviews and rewrites each batch before the next one starts. The user also writes at least 10 Set 1 questions of their own (proposed), so the phrasing isn't all one style.
2. **Questions that need two sections:** every section needed is stored. 003 counts a hit when any of them is in the top 5, and also reports a stricter "all sections found" number for these questions. The final rule is set in the 003 spec.
3. **Proposed numbers:** the numbers in R1-R5, R11 and R13 apply for now and are reviewed after the first batch. Any change is made here first. *Reviewed 2026-12-22, after batch B:* the user kept all the numbers unchanged.
4. **Casual wording:** about 10 Set 1 questions (proposed) are deliberately casual or misspelled, and labelled so 003 can report them separately. Set 2 has none.
5. **Set 2 review:** for each Set 2 answer, Claude records the PDF page and the exact sentence, so the user only opens that page to confirm it.

**Change 1, 2026-12-22 (approved by the user 2026-12-22):** during batch E, several Set 1 policies turned out to end with a summary appendix that repeats their main limits. Up to 12 approved Set 1 questions have their answer value repeated in such an appendix, so a search that finds the appendix would wrongly count as a miss. The user chose to fix this before freezing. Added: the "Also acceptable" field, R18, the "Candidates settled" metric, and decision 6. No question, answer or correct section changes.

6. **Also-acceptable sections in scoring:** 003 counts a hit when a correct section or an also-acceptable section is in the top 5. For questions with several correct sections, the stricter "all sections found" number in decision 2 uses the correct sections only. The final rule is set in the 003 spec.

**Change 2, 2026-12-23 (approved by the user 2026-12-23):** during 005, 8 Set 1 answers were found to disagree with the policy text or to leave out part of the rule. They were corrected in version 1.1, as R15 allows. The changelog lists each one, and says that the tuning scores were already known. No requirement changes.

## Done when

- [x] `eval/questions.jsonl` holds about 120 Set 1 and 30 Set 2 questions, with 20-30 unanswerable
- [x] Every check in R1-R18 passes, and the report is saved in `eval/results/002-test-set/`
- [x] Set 1 is split into tuning (about 30%) and final, and Set 2 is all final
- [x] The user has reviewed every question by hand
- [x] The test set is frozen as version 1.0
