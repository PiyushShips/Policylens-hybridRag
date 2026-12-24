# 009-complete-answers: tasks

**Status:** Approved 2026-12-24
**Plan:** `plan.md`

Build in order. Stop after each task. **Paid** marks tasks that call OpenAI. **You** marks tasks that need the user's work.

- [x] **T1. The question format and its checks**
  - **Do:** write `scripts/complete/questions.py`: loading, and checks for format, sections, counts, repeats, copied wording, review and freezing. Reuse the 002 checks.
  - **Covers:** R1, R2, R3, R4
  - **Test:** made-up files are refused for each fault: no needed point, a point whose paragraph isn't in its section, a repeat of a 1.1 question or of its rule, 6 words in a row copied from a section, a missing review, and a change after freezing without a new version.

- [x] **T2. Tuning questions (You)**
  - **Do:** write 20 new Set 1 tuning questions, and split the expected answers of the 30 answerable old tuning questions into needed and extra points. The user reviews both.
  - **Covers:** R1, R2, R3, R4
  - **Test:** all T1 checks pass for the tuning part. At least 8 of the 16 answerable new questions need two or more sections. Every point has its policy sentence and the user's review.

- [x] **T3. The judge, tested on known cases (riskiest, paid)**
  - **Do:** write `judge.py` and 16 made-up answers. Expected verdicts are written before the first run.
  - **Covers:** R6, R7, R11, R14, R15
  - **Test:** with made-up replies, a missing verdict is rejected. On the real model, at least 15 of 16 cases are right, each kind of fault is caught at least once, and a second run gives the same verdicts for at least 15 of 16. At most 3 versions of the instructions. If it still fails, stop and ask the user.

- [x] **T4. Complete answers and honest wording (paid)**
  - **Do:** add the 009 instructions and wording next to the 005 ones, and at least 4 made-up cases where a needed section is missing.
  - **Covers:** R6, R7, R8, R15
  - **Test:** the 005 version gives exactly the same messages and text as before. The new wording appears for partial and "not covered" answers. On the real model, no reply to the new cases says there is no rule, and the 12 cases from 005 pass.
  - **Accepted by the user on 2026-12-24:** `attack-5` passed 4 of 5 tries with the final instructions. The other try refused to answer, and the old rule wasn't given as current. The other 19 cases passed all 5 tries (`2026-12-24-143200-probes.json`). T8 runs every case again with the winning settings.

- [x] **T5. Finding more sections**
  - **Do:** write `split.py`, and let the chain use more sections or a split question. Test only with made-up replies.
  - **Covers:** R5, R8
  - **Test:** merging matches an example worked out by hand, with no repeats and never too many sections. The original question is always searched. A failed split falls back to the original question. Text in a question can't change what the split does. The cost of a split is counted. With splitting off, nothing changes from 005.

- [x] **T6. Final questions, then freeze (You)**
  - **Do:** write 40 Set 1 and 20 Set 2 final questions, in two batches. The user reviews each batch. Freeze everything as version 2.0, and embed the questions (**paid,** under a cent).
  - **Covers:** R1, R2, R3, R4
  - **Test:** all T1 checks pass for the whole file. Every point has its policy sentence and the user's review. The unanswerable questions have a saved search showing nothing answers them. The changelog has an entry for 2.0.

- [x] **T7. The run, scoring and grading scripts**
  - **Do:** write `run.py`, `score.py` and `grade.py`, and pick the 30 questions. Update `/run-eval`. Test only with made-up answers.
  - **Covers:** R5, R9, R10, R12, R13, R14, R15
  - **Test:** scores match an example worked out by hand. A tuning run never reads a final question. A final run is refused if the code is uncommitted, if the settings weren't tuned, or after 2 runs of that version. Before and after with different inputs can't be compared. A 7th round is refused. The grading page asks about each claim and each needed point, and shows no judge verdict. The picks are the same each time.

- [x] **T8. Choose the settings (paid)**
  - **Do:** the user commits T1-T7 first. Run the tuning rounds in the plan's order, judge each, and choose by the plan's rule. Run all made-up cases with the winner.
  - **Covers:** R5, R6, R7, R8, R10
  - **Test:** every round is saved with its reason. The winner follows the rule when worked out separately. All made-up cases pass. No final question has been answered. The user agrees to the settings.

- [x] **T9. Answer the final questions, then the user grades 30 (paid, You)**
  - **Do:** the user commits T8 first. Answer the final questions twice with each version, and make the grading page from the first improved run.
  - **Covers:** R9, R12, R13, R15
  - **Test:** all 4 files have the same inputs and commit. Every citation matches a given chunk. No file holds the key or section text. All 30 answers are graded, and no judge file for final questions exists yet.

- [x] **T10. Judge, compare and decide (paid)**
  - **Do:** judge all 4 runs, compare before with after, compare the judge with the user, and write the report and the decision record. Update `CLAUDE.md`.
  - **Covers:** R5, R6, R7, R9, R12, R13
  - **Test:** the scores match a separate recount. The report shows every metric before and after, next to its target, every incomplete answer with the point it left out, and the difference between runs. The version used follows the spec's rule. The user reviews the results.
