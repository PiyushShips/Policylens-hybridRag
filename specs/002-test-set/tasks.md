# 002-test-set: tasks

**Status:** Approved 2026-12-22 (T8a added for spec Change 1, approved 2026-12-22)
**Plan:** `plan.md`

Build in order, and stop after each task for the user. Tests are in `tests/testset/`. After every task, the full `uv run pytest` suite must also pass.

- [x] **T1. Question format and the section check**
  - **Do:** write `questions.py` (load the file, check every field and allowed value) and the R6 part of `checks.py`. Add `check.py` with a first report, and the test path in `pyproject.toml`.
  - **Covers:** R6, R17
  - **Test:** a sample file with one valid question of each type loads cleanly. A missing field, a wrong type name, a reused ID or an unanswerable question with sections are each rejected with a message that names the question. A section that matches no chunk, or matches only an "unknown" section, fails R6. A GSA section is only matched when its chapter matches. The scripts import nothing outside the standard library and the project.

- [x] **T2. Wording, duplicate and not-covered checks**
  - **Do:** add R9, R11 and R12 to `checks.py`.
  - **Covers:** R9, R11, R12
  - **Test:** on sample data, a question sharing 6 words in a row with its section fails and the words are listed. Sharing 5 passes, and punctuation and capitals don't matter. Two questions with the same text fail. Two with the same sections and answer are flagged but don't fail. A gap search term `bereave*` finds "bereavement". A gap with no matching chunk passes, and one with a match lists the chunk ID.

- [x] **T3. Batch A: all 30 Set 2 questions (riskiest)**
  - **Do:** draft 25 answerable and 5 unanswerable Set 2 questions, at least 2 per document and at least 3 Time and Leave chapters. Fill `hand-review.csv` with the page and evidence for each answerable one. Run the check, fix any failures, then hand the batch to the user.
  - **Covers:** R3, R6, R9, R10, R16
  - **Test:** the check reports zero R6, R9, R11 and R12 failures for Set 2. Every Set 2 answerable question has a page and evidence. After the user's review, every Set 2 question has a review row.

- [x] **T4. Answer key, version and mix checks**
  - **Do:** add R7 and R8 to `checks.py`, and write `mix.py` for the counts in R1-R5.
  - **Covers:** R1, R2, R3, R4, R5, R7, R8
  - **Test:** on sample data, a rule value missing from the answer fails R7, and so does a section whose first number doesn't match the rule's (`3.2` matches section `3`). An exception question that uses the general rule fails. A current-version question that cites an `-OLD` document fails, and so does an old-version question that cites a current one. The counts in the report match the sample, and a policy with 9 questions, or a type outside its ±3 range, is flagged.

- [x] **T5. Batch B: Set 1 pilot (30 questions)**
  - **Do:** draft 30 Set 1 questions with some of every type in R4, 4-5 unanswerable ones from planted gaps, and 2-3 casual ones. Run the check, fix failures, hand to the user. Afterwards, review the type counts with the user (decision 3), changing the spec first if any change.
  - **Covers:** R2, R4, R5, R9, R16
  - **Test:** the check reports zero R6-R12 failures. Every type in R4 and R5 appears at least once. After the review, every batch B question has a review row.

- [x] **T6. Batch C: Set 1 (about 30 questions)**
  - **Do:** draft the next questions toward the mix in R4, run the check, hand to the user.
  - **Covers:** R2, R4, R5, R9, R16
  - **Test:** zero R6-R12 failures, and every batch C question has a review row after the review.

- [x] **T7. Batch D: Set 1 (about 30 questions)**
  - **Do:** as T6.
  - **Covers:** R2, R4, R5, R9, R16
  - **Test:** zero R6-R12 failures, and every batch D question has a review row after the review.

- [x] **T8. Batch E: the user's questions, then the remainder**
  - **Do:** the user writes at least 10 Set 1 questions. Claude fills in the sections, rule IDs and answer, then drafts whatever R1, R2, R4 and R5 still lack, including the rest of the casual ones (about 10 in total).
  - **Covers:** R1, R2, R4, R5, R9, R16
  - **Test:** at least 10 questions are marked `written_by: user`. About 10 Set 1 questions are `casual`. The mix check passes for R1-R5 on all 150 questions, with zero R6-R12 failures.

- [x] **T8a. Also-acceptable sections (added 2026-12-22)**
  - **Do:** add the `also_acceptable` field to `questions.py` and to all 150 questions (empty to start), and the `rejected_alternatives` column to `hand-review.csv`. Add R18 to `checks.py`: list candidates and check both lists. Read each candidate and settle it, then hand the list to the user.
  - **Covers:** R18
  - **Test:** on sample data, an appendix that states every rule value of a question is listed as a candidate, and one that states only some of them is not. An also-acceptable section that matches no chunk, is "unknown" or repeats a correct section fails. A candidate in neither list fails, and passes once it is in either. On the real file: every candidate is settled, no question, answer or correct section has changed (checked against the file before the task), and after the user's review every also-acceptable section is confirmed.

- [x] **T9. Split Set 1 into tuning and final**
  - **Do:** write `split.py` and run it once on the reviewed file.
  - **Covers:** R13, R14
  - **Test:** on sample data and the real file: 33-39 Set 1 questions are tuning, every type has at least one question in each part, and running it again changes nothing. Every Set 2 question is final, and none is left `unsplit`.

- [x] **T10. Freeze version 1.0**
  - **Do:** set every question to version 1.0, create the changelog, save the final report, and add the commands to `CLAUDE.md`. Make the check fail if the questions file differs from the saved report and the changelog has no newer entry.
  - **Covers:** R1, R15, R16, R17
  - **Test:** the report shows version 1.0, all four metrics at target, and every check passing. All 150 questions have a review row. Changing one character in `questions.jsonl` makes the check fail until the version and changelog are updated. The check runs with no API key set and the network off.
