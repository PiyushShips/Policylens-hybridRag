# 005: Settings for written answers

**Date:** 2026-12-23
**Feature:** 005-answers, T6
**Decided by the user:** 2026-12-23, after seeing the results

## Decision

Answers use `gpt-6-luna` with the **8 closest sections**, **medium reasoning** and the **starting instructions** (tuning round 3). These settings are now fixed for the final questions.

## Options

All scores are from the 35 Set 1 tuning questions, judged with test set 1.1. They were used to choose settings, so they are not the feature's results.

| | Round 1 | Round 2 | Round 3 (chosen) | Target |
|---|---|---|---|---|
| Sections, reasoning | 5, low | 8, low | 8, medium | |
| Correct answers | 23 of 30 | 24 of 30 | 26 of 30 | 85%+ |
| Correct refusals | 4 of 5 | 5 of 5 | 5 of 5 | 85%+ |
| Wrong refusals | 1 of 30 | 1 of 30 | 0 of 30 | 5% or less |
| Faithfulness | 34 of 36 | 37 of 38 | 43 of 43 | 90%+ |
| Citation accuracy | 36 of 38 | 41 of 41 | 45 of 45 | 90%+ |
| Old rule given as current | 0 | 0 | 0 | 0 |
| Cost per 1,000 questions | $0.1660 | $0.2161 | $0.2555 | About $1 |
| All targets met | No | No | Yes | |

Files, in `eval/results/005-answers/`: `2026-12-23-155921-5057f09-answers-tuning`, `2026-12-23-160028-5057f09-answers-tuning` and `2026-12-23-160100-5057f09-answers-tuning`, each with `-judged-1.1.json`. The first verdicts, with test set 1.0, are in `-judged.json`.

## Reason

The rule was fixed before any score was seen. Round 3 costs over 10% more than round 2, so it had to handle at least 2 more questions correctly. It handled 31 and round 2 handled 29, so it wins by exactly the margin needed. It meets every target, so tuning stopped after 3 of the 6 rounds allowed.

With these settings, all 12 probes pass, including the 6 attacks (`2026-12-23-163115-probes.json`).

## Limits

- **The win is narrow, and depends on corrected answers.** With test set 1.0, the same rule picked round 2. The corrections were made after the scores were known (see `eval/questions-changelog.md`).
- **One correction's wording matters.** The corrected S1-050 answer includes "use your Company laptop". Round 2 was marked incomplete only for leaving that out. If it had counted as correct, round 2 would have won the rule at 30 against 31, but it would still have missed the correct answers target, with 25 of 30.
- **The judge isn't fully consistent.** Between its two readings of the same answers, it changed its mind on S1-077 in rounds 1 and 3, and on S1-023 in round 3. The expected answers to those two didn't change. The user's hand grading in T7 tests whether the judge can be trusted.
- **Three questions are still marked incomplete with the chosen settings in a way that may be fair:** S1-023, S1-096 and S1-099. The fourth, S1-077, was marked down for leaving out a comparison the question didn't ask for.
- Only 5 tuning questions are unanswerable, so 5 of 5 says little about refusals.

The instruction change prepared for round 4 was never run. It is kept in `specs/005-answers/round-4-draft.patch`.
