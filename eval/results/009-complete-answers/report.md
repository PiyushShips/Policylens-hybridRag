# 009: results for complete answers

**Date:** 2026-12-24. **Status:** accepted by the user 2026-12-24.
**Reported runs:** `2026-12-24-152112-166cdf3-answers-final-005.json` (before) and `2026-12-24-151949-166cdf3-answers-final-009.json` (after). The second runs, `2026-12-24-152305-166cdf3-answers-final-005.json` and `2026-12-24-152152-166cdf3-answers-final-009.json`, show how much answers vary.
**Settings:** 005 uses 8 sections. 009 uses 16 sections, new instructions and new wording. Questions: version 2.0, all from commit `166cdf3`.

## In short

**The 005 version stays, by the rule fixed in the spec before any score was seen.** 009 may replace it only if it gives more complete answers in both sets and misses no target that 005 meets. It gave more complete answers in both sets, but it missed correct refusals in Set 1 final (5 of 8 (62.5%)), which 005 met (7 of 8 (87.5%)).

- **What got better:** 009 never wrongly suggested that there is no rule. 005 did so for 8 questions in Set 1 final and 8 in Set 2.
- **What didn't:** complete answers rose, but neither rise is clearly better than chance, and both sets are still below the 85% target.
- **What got worse:** 009 answered 3 of the 8 questions that company policies don't cover, and it costs about twice as much and is slower.
- **The complete answers score can't be relied on.** The judge and the user agreed on only 86.5% of needed points, and 90% was required. It isn't used in the README.

✓ means that the target was met, and ✗ that it was missed.

## Set 1 final: synthetic policies

| Metric | Target | 005 (before) | 009 (after) | 005, run 2 | 009, run 2 |
|---|---|---|---|---|---|
| **Complete answers** | 85% or more | 14 of 32 (43.7%) ✗ | 19 of 32 (59.3%) ✗ | 14 of 32 (43.7%) ✗ | 21 of 32 (65.6%) ✗ |
| All needed sections given | 90% or more | 21 of 32 (65.6%) ✗ | 25 of 32 (78.1%) ✗ | 21 of 32 (65.6%) ✗ | 25 of 32 (78.1%) ✗ |
| Wrongly says there is no rule | 0 | 8 ✗ | 0 ✓ | 8 ✗ | 0 ✓ |
| Faithfulness | 90% or more | 68 of 70 (97.1%) ✓ | 113 of 115 (98.2%) ✓ | 71 of 71 (100.0%) ✓ | 106 of 108 (98.1%) ✓ |
| Citation accuracy | 90% or more | 74 of 74 (100.0%) ✓ | 133 of 133 (100.0%) ✓ | 79 of 79 (100.0%) ✓ | 130 of 132 (98.4%) ✓ |
| Correct refusals | 85% or more | 7 of 8 (87.5%) ✓ | 5 of 8 (62.5%) ✗ | 6 of 8 (75.0%) ✗ | 6 of 8 (75.0%) ✗ |
| Wrong refusals | 5% or less | 1 of 32 (3.2%) ✓ | 0 of 32 (0.0%) ✓ | 1 of 32 (3.2%) ✓ | 0 of 32 (0.0%) ✓ |
| Old rule given as current | 0 | 0 ✓ | 0 ✓ | 0 ✓ | 0 ✓ |
| Cost per 1,000 questions | About $1 | $0.3464 | $0.7527 | $0.3388 | $0.6894 |
| Seconds per answer on the laptop: median, 95th percentile | Reported only | 2.05, 3.99 | 3.19, 10.82 | 1.85, 4.06 | 3.3, 7.89 |

Complete answers, 005 to 009: 6 gained (C1-023, C1-037, C1-040, C1-048, C1-050, C1-052) and 1 lost (C1-031). Sign test: 0.125, so **no clear difference**.

## Set 2: real GSA policies

| Metric | Target | 005 (before) | 009 (after) | 005, run 2 | 009, run 2 |
|---|---|---|---|---|---|
| **Complete answers** | 85% or more | 6 of 16 (37.5%) ✗ | 12 of 16 (75.0%) ✗ | 6 of 16 (37.5%) ✗ | 12 of 16 (75.0%) ✗ |
| All needed sections given | 90% or more | 14 of 16 (87.5%) ✗ | 15 of 16 (93.7%) ✓ | 14 of 16 (87.5%) ✗ | 15 of 16 (93.7%) ✓ |
| Wrongly says there is no rule | 0 | 8 ✗ | 0 ✓ | 3 ✗ | 0 ✓ |
| Faithfulness | 90% or more | 33 of 35 (94.2%) ✓ | 56 of 59 (94.9%) ✓ | 36 of 36 (100.0%) ✓ | 55 of 55 (100.0%) ✓ |
| Citation accuracy | 90% or more | 45 of 47 (95.7%) ✓ | 84 of 86 (97.6%) ✓ | 46 of 46 (100.0%) ✓ | 84 of 84 (100.0%) ✓ |
| Correct refusals | 85% or more | 4 of 4 (100.0%) ✓ | 4 of 4 (100.0%) ✓ | 4 of 4 (100.0%) ✓ | 4 of 4 (100.0%) ✓ |
| Wrong refusals | 5% or less | 1 of 16 (6.3%) ✗ | 1 of 16 (6.3%) ✗ | 1 of 16 (6.3%) ✗ | 1 of 16 (6.3%) ✗ |
| Old rule given as current | 0 | 0 ✓ | 0 ✓ | 0 ✓ | 0 ✓ |
| Cost per 1,000 questions | About $1 | $0.5 | $1.0402 | $0.4965 | $0.9724 |
| Seconds per answer on the laptop: median, 95th percentile | Reported only | 2.58, 5.89 | 3.87, 14.57 | 2.81, 4.42 | 4.18, 12.99 |

Complete answers, 005 to 009: 7 gained (C2-002, C2-005, C2-006, C2-007, C2-010, C2-013, C2-016) and 1 lost (C2-012). Sign test: 0.0703, so **no clear difference**.

## Why 009 isn't used

It should have said "I don't know" to 8 Set 1 questions, and answered 3 of them:

| Question | What it did |
|---|---|
| C1-053 Which public holidays do we get off at Banyan Court this year? | Said there is a holiday list, and that it didn't find the list |
| C1-054 What percentage commission do sales people earn on a deal? | Said commission is in a separate written plan, and that it didn't find the percentage. 005 did the same |
| C1-060 How much can we spend per person on the team Christmas party? | Gave the general rules for team meals and approvals, and said it didn't find a limit per person |

None of them made up the missing fact, and each said what it didn't find. But the rule for an unanswerable question is a plain "I don't know", so all 3 count as misses.

**The rule was decided by one or two questions.** Each of the 8 is worth 12.5 points. In the second runs both versions got 6 of 8, so 005 missed this target too. The first run is the reported one, whichever is better, so the decision doesn't change.

## Can the judge be trusted?

| | Judge and user agree | Needed | Used for |
|---|---|---|---|
| Claims | 104 of 108 (96.2%) | 90% | Faithfulness and citation accuracy: usable |
| Needed points | 71 of 82 (86.5%) | 90% | Complete answers: **not usable** |

The user marked every claim as supported and every point as stated, so every difference is something the judge marked down. This also means that the sample can't show whether the judge finds every fault.

Claude read the 11 points they disagree on. This is Claude's opinion, and no score was changed:

- **The judge looks right on 4.** The answer doesn't have the detail: how long probation lasts (C1-021), the 10:00 deadline (C1-026), once every 12 months (C1-041), and approval of a team account (C1-049).
- **The other 7 depend on how strictly the point is read** (C1-024, C1-043 twice, C1-045, C2-003 twice, C2-008). In C2-008 the answer gives the repayment rule and its true exceptions, and the judge called that a contradiction.

"Wrongly says there is no rule" and refusals weren't part of the hand grading. Refusals are counted by code. The judge decides the first, except that code counts a wrong refusal by 005, because its wording says that the documents "don't cover this": 1 in Set 1 final and 1 in Set 2.

## Why answers were incomplete

**1. Search didn't find a needed section.** With 16 sections, all needed ones were given for 25 of 32 (78.1%) in Set 1 final and 15 of 16 (93.7%) in Set 2. In a few GSA documents a section is split into several pieces, and any piece counts, so this may be slightly too high.

**2. The section was given, but a detail was left out.** The table shows these with "Yes".

**3. The judge read the point strictly.** See above.

## Every incomplete answer in the reported 009 run

| Question | What was missing or wrong | Section given |
|---|---|---|
| C1-021 | Probation normally lasts 6 months from your first day (left out) | No |
| C1-022 | 1 week, because you are still in probation (left out) | Yes |
| C1-024 | For the bonus, only sick leave on full pay counts as time worked (left out) | Yes |
| C1-026 | Tell your manager by 10:00 on the first day, as with any sickness (left out) | No |
| C1-031 | Extra point contradicted: In probation, the notice is at least 2 working days | - |
| C1-034 | Don't discuss the incident with colleagues or post about it (left out) | Yes |
| C1-035 | No, Restricted information must not be printed (contradicted) | No |
| C1-038 | Use the security incident option in Fernlight, or call the service desk if you can't get online (left out) | No |
| C1-038 | Don't delete anything while you wait (left out) | No |
| C1-041 | Yes, you can ask to change your hours, once every 12 months (left out) | No |
| C1-043 | Don't reply to the email (left out) | Yes |
| C1-043 | Report it with the Report button (left out) | Yes |
| C1-045 | INR 1,500 for the night for being on call (left out) | Yes |
| C1-049 | Make sure Information Security has approved the team account, because sharing isn't allowed without that (left out) | No |
| C1-051 | Don't investigate it yourself (left out) | Yes |
| C2-003 | Usually no day off: people with a telework agreement mostly can't get weather and safety leave (left out) | Yes |
| C2-003 | Take annual leave or leave without pay for any work time you spend looking after him (left out) | Yes |
| C2-008 | If you leave federal service, you must repay it, or it can be taken from your final pay (contradicted) | Yes |
| C2-012 | No, you are expected to provide your own internet service (left out) | Yes |
| C2-015 | Refused: "I don't know" | No |

## Every incomplete answer in the reported 005 run

| Question | What was missing or wrong | Section given |
|---|---|---|
| C1-021 | Probation normally lasts 6 months from your first day (left out) | No |
| C1-022 | 1 week, because you are still in probation (left out) | Yes |
| C1-023 | No, don't take it to a repair shop or try to fix it yourself (left out) | Yes |
| C1-023 | Report the damage the same day (left out) | Yes |
| C1-024 | For the bonus, only sick leave on full pay counts as time worked (left out) | Yes |
| C1-026 | Tell your manager by 10:00 on the first day, as with any sickness (left out) | No |
| C1-034 | Pass the question to the Head of Legal and Compliance (left out) | No |
| C1-034 | Don't discuss the incident with colleagues or post about it (left out) | Yes |
| C1-035 | Refused: "I don't know" | No |
| C1-037 | A short questionnaire is enough, because the contract is under GBP 5,000, but only if they won't handle personal, Confidential or Restricted information (left out) | Yes |
| C1-038 | Use the security incident option in Fernlight, or call the service desk if you can't get online (left out) | No |
| C1-038 | Don't delete anything while you wait (left out) | No |
| C1-040 | To do any work there, you need separate approval to work abroad, because approved holiday doesn't include it (left out) | No |
| C1-041 | Yes, you can ask to change your hours, once every 12 months (left out) | No |
| C1-043 | Enter the new details in Larkspur (left out) | No |
| C1-043 | Do it before the 10th of the month (left out) | No |
| C1-043 | The People department confirms the change by calling you, and never changes details because of an email (left out) | No |
| C1-045 | Yes, you can take time off in place of the overtime pay, which here is 6 hours (left out) | Yes |
| C1-048 | Other security updates must be installed within 30 calendar days (contradicted) | No |
| C1-049 | Make sure Information Security has approved the team account, because sharing isn't allowed without that (left out) | No |
| C1-050 | No, don't delete or change anything because someone has asked to see it (left out) | Yes |
| C1-051 | Don't investigate it yourself (left out) | No |
| C1-052 | No, contractors can't use personal devices for Company email or files (left out) | Yes |
| C2-002 | You can ask for other time off instead, such as annual leave, comp time, credit hours or leave without pay (left out) | Yes |
| C2-003 | Take annual leave or leave without pay for any work time you spend looking after him (left out) | Yes |
| C2-003 | Take your laptop and work home beforehand, because leave won't be approved if you didn't prepare for a storm you could expect (left out) | Yes |
| C2-005 | Yes, before the leave you must agree in writing to work for GSA for at least 12 workweeks afterwards (left out) | No |
| C2-006 | That total also includes sick leave used for family care in the same year (left out) | Yes |
| C2-007 | Ask for it by the end of the pay period after the one in which you return (left out) | Yes |
| C2-007 | Use it within 26 pay periods or you lose it (left out) | Yes |
| C2-008 | Yes, up to 30 days (240 hours) can be advanced (left out) | Yes |
| C2-010 | Email it to the Deciding Official, usually someone above the person whose decision you are challenging (left out) | Yes |
| C2-013 | No, get a loaner device by sending a ticket to the IT Service Desk (left out) | Yes |
| C2-015 | Refused: "I don't know" | No |
| C2-016 | If you don't get to Level 3 and stay there for a year, you can be reassigned, downgraded or removed (left out) | Yes |

## Difference between the runs

| | Complete only in run 1 | Complete only in run 2 | Answered, partly answered or refused differently |
|---|---|---|---|
| 005 | C1-027, C1-033, C2-012 | C1-037, C1-050, C2-008 | 7 of 60 |
| 009 | C1-040, C2-006 | C1-031, C1-035, C1-045, C2-008 | 10 of 60 |

## Limits

- These questions can't be used for tuning any more, because their answers have been seen. Another improvement needs new questions.
- The sets are small: 32 and 16 answerable questions, and 8 and 4 unanswerable ones.
- In tuning, 009 had 39 of 46 complete answers. The final scores are lower, which is expected for settings that were chosen on the tuning questions.
- 009's answers to GSA questions can be long. C2-016 has 12 claims. The scores don't count that against it.
- Claude wrote the questions, the points and the instructions. The judge is the same model that writes the answers.
- Total spending for 009: $0.7331 of the $3 limit.
