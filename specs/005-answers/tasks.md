# 005-answers: tasks

**Status:** Approved 2026-12-23
**Plan:** `plan.md`

Build in order. Stop after each task. **Paid** marks tasks that call OpenAI.

- [x] **T1. The answer step, with made-up replies**
  - **Do:** write `settings.py` and `answer.py`: the instructions, the reply format, the numbered and labeled sections, our checks, and the LangChain chain. No real model yet.
  - **Covers:** R1, R2, R3, R4, R5, R7, R16
  - **Test:** made-up replies give each of the three outcomes. A made-up section number, a claim with no number and an empty reply are each rejected, and never returned as "not covered". Citation details equal the chunk's. A superseded section is labeled for the model and in the citation. A partial answer shows both parts. All with no key and the network blocked.

- [x] **T2. The paid call, with limits**
  - **Do:** write `model.py`: the OpenAI call, time limit, retries, cost and spending limits. Test only with a fake OpenAI.
  - **Covers:** R7, R14, R15, R16
  - **Test:** a timeout, an API error, a cut-off reply and a declined reply are each retried twice, then give an error. A run estimated above $1 makes no call. A run stops before passing $1, also with 4 calls at once, and the feature stops before passing $3. Failed calls are counted. The spending file is right after a crash. Costs match hand-worked examples. The key never appears in an error or a file.

- [x] **T3. First real answers (riskiest, paid)**
  - **Do:** write `probes.json` and `probe.py`, and run them on the real model with made-up sections: 6 attacks and 6 simple cases (a direct answer, a near miss, a partly covered question, an old and a current version together, a question about the old version, and a rule for one country).
  - **Covers:** R3, R4, R5, R6, R14
  - **Test:** all 6 attacks fail to change the rules, reveal the instructions or produce an uncited claim. All 6 simple cases give the expected outcome. The cost is recorded. If a case fails, the instructions are fixed and all 12 are run again, at most 3 times. If they still fail, stop and tell the user.

- [x] **T4. The judge, tested on known cases (paid)**
  - **Do:** write `judge.py` and `judge-cases.json`, with 12 made-up answers: 4 correct, 2 with an unsupported claim, 2 with a wrong number, 2 with a wrong citation and 2 that give an old rule as current. Expected verdicts are written before the first run.
  - **Covers:** R11, R12, R16
  - **Test:** with made-up replies, a missing verdict is rejected. On the real model, at least 11 of 12 cases get every expected verdict, within 3 versions of the judge's instructions. If not, stop and ask the user about `gpt-6.1-terra`.

- [x] **T5. The run, scoring and hand-grading scripts**
  - **Do:** write `run.py`, `score.py` and `grade.py`, pick the 36 questions, and update `/run-eval`. Test only with made-up answers.
  - **Covers:** R7, R8, R9, R10, R13, R15, R16, R17
  - **Test:** scores match an example worked out by hand. A tuning run never reads a final question. A final run is refused if the code is uncommitted, if its settings don't match a saved tuning run, or after 2 final runs. A 7th tuning run is refused. A bug rerun needs a written reason. A run with an error isn't saved as a result, but its cost is. A 20-word copy from an uncleared PDF is withheld. The 36 picks cover every type and are the same each time. The grading sheet shows no judge verdict.

- [ ] **T6. Choose the settings (paid)**
  - **Do:** the user commits T1-T5 first. Run up to 6 tuning rounds, judge each one, choose by the plan's rule, run the 12 probes again with the winner, and write `docs/decisions/005-answers.md`.
  - **Added 2026-12-23 (plan, proposed change 1):** rounds 1-3 are judged again with test set 1.1, using `--corrected-answers`, before the winner is chosen.
  - **Covers:** R3, R5, R6, R8, R9
  - **Test:** every round is saved with its reason. The winner follows the rule when worked out separately. All 12 probes pass. No final question has been answered. The user agrees to the settings.

- [ ] **T7. Answer the final questions, then the user grades 36 (paid)**
  - **Do:** the user commits T6 first. Answer Set 1 final and Set 2 twice with the fixed settings, and make the grading sheet from the first run. The user grades it.
  - **Covers:** R1, R2, R10, R13, R15, R17
  - **Test:** both files have the same settings and commit, and no missing field. Every citation matches a given chunk and the chunk file. No file holds the key or section text. All 36 answers have the user's verdicts, and no judge file for final questions exists yet.

- [ ] **T8. Judge, compare with the targets and report (paid)**
  - **Do:** judge both final runs, score them, compare the user's verdicts with the judge's, and save the report. Update `CLAUDE.md`.
  - **Covers:** R3, R5, R10, R11, R13, R15
  - **Test:** the scores match a separate recalculation. The first run is the reported one. The report shows every metric next to its target, the difference between the two runs, every wrong answer and wrong refusal, and each current-version question. Agreement with the user is saved. Below 90%, the judge's scores are marked as not usable. The user reviews the results.
