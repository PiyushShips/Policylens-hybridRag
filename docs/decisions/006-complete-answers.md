# 006: Which version of written answers to use

**Date:** 2026-12-24
**Feature:** 009-complete-answers, T10
**Status:** follows the rule approved in the 009 spec. Accepted by the user 2026-12-24, after seeing the results.

## Decision

**The app keeps the 005 version of answers.** The 009 version stays in the code, but isn't used.

## Options

First final run of each version, on the same 60 new questions. Set 1 is the synthetic policies and Set 2 is GSA.

| | Target | Set 1: 005 (chosen) | Set 1: 009 | Set 2: 005 (chosen) | Set 2: 009 |
|---|---|---|---|---|---|
| Complete answers | 85% or more | 14 of 32 (43.7%) | 19 of 32 (59.3%) | 6 of 16 (37.5%) | 12 of 16 (75.0%) |
| All needed sections given | 90% or more | 21 of 32 (65.6%) | 25 of 32 (78.1%) | 14 of 16 (87.5%) | 15 of 16 (93.7%) |
| Wrongly says there is no rule | 0 | 8 | 0 | 8 | 0 |
| Faithfulness | 90% or more | 68 of 70 (97.1%) | 113 of 115 (98.2%) | 33 of 35 (94.2%) | 56 of 59 (94.9%) |
| Citation accuracy | 90% or more | 74 of 74 (100.0%) | 133 of 133 (100.0%) | 45 of 47 (95.7%) | 84 of 86 (97.6%) |
| Correct refusals | 85% or more | 7 of 8 (87.5%) | 5 of 8 (62.5%) | 4 of 4 (100.0%) | 4 of 4 (100.0%) |
| Wrong refusals | 5% or less | 1 of 32 (3.2%) | 0 of 32 (0.0%) | 1 of 16 (6.3%) | 1 of 16 (6.3%) |
| Old rule given as current | 0 | 0 | 0 | 0 | 0 |
| Cost per 1,000 questions | About $1 | $0.3464 | $0.7527 | $0.5 | $1.0402 |

Evidence: `eval/results/009-complete-answers/report.md`.

## Reason

The rule was fixed before any score was seen: 009 is used only if it gives more complete answers in both sets **and** misses no target that 005 meets. It passed the first part. It failed the second, because it answered 3 of 8 Set 1 questions that the policies don't cover, and 005 answered 1.

## Limits

- **It was close.** The refusal target turned on one or two questions, and in the second runs both versions missed it with 6 of 8. The rule uses the first run, so that nobody can pick the better one afterwards.
- **The complete answers score isn't reliable enough to publish.** The judge and the user agreed on 86.5% of needed points, below the 90% required.
- **005 keeps a real weakness.** It can suggest that no rule exists when it only didn't find one, for 8 of 40 Set 1 questions and 8 of 20 in Set 2. 009 never did this. Fixing it in the app needs a new, approved change, tested on new questions.
