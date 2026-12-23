# 005: results for written answers

**Date:** 2026-12-23. **Status:** accepted by the user 2026-12-23.
**Reported run:** `2026-12-23-163820-0a9e3c7-answers-final.json`. The second run, `2026-12-23-163903-0a9e3c7-answers-final.json`, has the same code and settings and shows how much answers vary.
**Settings:** `gpt-6-luna`, 8 sections, medium reasoning (`docs/decisions/005-answers.md`). Test set 1.1.

## In short

**We found little sign of made-up claims, but answers often leave things out.** It met the targets for faithfulness, citations, refusals, old policies and cost in both sets. It missed the target for correct answers in both sets, clearly in Set 2.

Of the 27 answers not marked correct, the judge called 25 incomplete and 2 wrong.

## Set 1 final: synthetic policies

| Metric | Result (run 1) | Target | Met | Run 2 |
|---|---|---|---|---|
| Faithfulness | 100 of 103 (97.0%) | 90% or more | Yes | 104 of 105 (99.0%) |
| Citation accuracy | 109 of 110 (99.0%) | 90% or more | Yes | 111 of 112 (99.1%) |
| Correct refusals | 13 of 13 (100.0%) | 85% or more | Yes | 13 of 13 (100.0%) |
| Wrong refusals | 0 of 72 (0.0%) | 5% or less | Yes | 0 of 72 (0.0%) |
| **Correct answers** | 56 of 72 (77.7%) | 85% or more | **No** | 57 of 72 (79.1%) |
| Old rule given as current | 0 | 0 | Yes | 0 |
| Cost per 1,000 questions | $0.252 | About $1 | Yes | $0.2536 |
| Seconds per answer on the laptop: median, 95th percentile | 1.2, 3.03 | Reported only | - | 1.08, 2.74 |

Correct answers by type: current-version 3/7, exception 10/14, fact 31/35, old-version 3/3, process 4/5, two-sections 5/8.

## Set 2: real GSA policies

| Metric | Result (run 1) | Target | Met | Run 2 |
|---|---|---|---|---|
| Faithfulness | 33 of 34 (97.0%) | 90% or more | Yes | 35 of 35 (100.0%) |
| Citation accuracy | 37 of 37 (100.0%) | 90% or more | Yes | 37 of 38 (97.3%) |
| Correct refusals | 5 of 5 (100.0%) | 85% or more | Yes | 5 of 5 (100.0%) |
| Wrong refusals | 0 of 25 (0.0%) | 5% or less | Yes | 0 of 25 (0.0%) |
| **Correct answers** | 14 of 25 (56.0%) | 85% or more | **No** | 15 of 25 (60.0%) |
| Old rule given as current | 0 | 0 | Yes | 0 |
| Cost per 1,000 questions | $0.4044 | About $1 | Yes | $0.4028 |
| Seconds per answer on the laptop: median, 95th percentile | 1.29, 3.14 | Reported only | - | 1.25, 3.56 |

Correct answers by type: current-version 0/1, exception 1/1, fact 9/14, old-version 1/2, process 3/4, two-sections 0/3.

## Can the judge be trusted?

**It passes the rule we set: it agreed with the user on 37 of 39 claims (94.8%), and 90% was needed.** That rule covers claims only, and there are two important limits.

1. **The agreement doesn't show that the judge finds unsupported claims.** In these 36 answers the judge found none. The user found two (S1-031, S2-024), and the judge missed both.
2. **They agree much less on whole answers: 26 of 36.** The user marked all 36 correct. The judge marked 10 of them incomplete or wrong. So "correct answers" is the least certain score here.

Neither side is simply right:

- **Sometimes the judge is too strict.** In S1-012, S1-013, S1-049, S1-116 it asked for a comparison that the question didn't ask for. In S1-091 it called "your manager must approve the request" wrong, because a manager may also decline.
- **Sometimes the user's grade is generous.** In S2-011 the answer says no filing deadline is given, but the policy sets 15 calendar days. In S1-022 multi-factor authentication is missing.
- **The judge isn't consistent.** S1-013 got nearly identical answers in both runs, but was called incomplete once and correct once.

No score was changed because of this.

## Why answers were marked down

**1. The answer is too short.** The instructions say to leave out anything the question doesn't need, and the model often drops a condition or a next step. This is also what the strict expected answers penalize, so the two effects can't be fully separated.

**2. Search missed a needed section.** This happened in 6 of the 27, all of them questions that need more than one section or topic: S1-022, S1-094, S1-100, S2-008, S2-011, S2-017. Recall@5 hides this, because it counts a hit when any one correct section is found. The stricter "all sections found" score from 003 and 004 did show it: 7 of 11 in Set 1 final and 0 of 3 in Set 2, for the top 5.

**The most serious error is S2-011.** The model wasn't given the deadline section, so it told the user that the sections don't specify a deadline. A person could miss a real deadline because of that. The app needs to say "I didn't find this", not suggest that the policy is silent.

## Every answer not marked correct in the reported run

There were no wrong refusals, and no unanswerable question was answered, in either run.

| Question | Type | Judge, run 1 | Judge, run 2 | Search missed a section | User | Judge's reason, run 1 |
|---|---|---|---|---|---|---|
| S1-005 | fact | incomplete | incomplete |  | correct | The answer gives the 10-hour limit but omits that outside work must be approved before it starts. |
| S1-009 | fact | incomplete | correct |  |  | It gives the main reporting route but omits the service-desk fallback if the person cannot get online. |
| S1-012 | exception | incomplete | correct |  | correct | The answer gives the hospitality limit but omits the GBP 50 general gift limit stated in the correct answer. |
| S1-013 | exception | incomplete | correct |  |  | The answer gives the director’s 9-month period but omits that most employees have a 6-month period. |
| S1-022 | two-sections | incomplete | incomplete | Yes | correct | The claims are consistent with the correct answer, but the response omits that multi-factor authentication is required on every Company system. |
| S1-049 | exception | incomplete | correct |  |  | It gives the administrator review interval but omits the standard-access interval included in the correct answer. |
| S1-061 | fact | incomplete | incomplete |  |  | It gives the timeframe but omits that this happens after every absence. |
| S1-079 | current-version | incomplete | correct |  | correct | It correctly says the last 10 cannot be reused, but omits that small changes to an old password are also rejected. |
| S1-080 | current-version | incomplete | incomplete |  | correct | It gives the lock timing but omits the required screen protection method: a 6-digit code, fingerprint, or face recognition. |
| S1-083 | two-sections | incomplete | incomplete |  |  | The answer omits that an on-call engineer leads the response. |
| S1-091 | process | wrong | wrong |  |  | The answer wrongly implies the manager must grant the request, rather than approve or decline it, and also omits the decision deadline and travel-booking condition. |
| S1-094 | two-sections | incomplete | incomplete | Yes | correct | The answer omits the request-and-approval process and the rule that new starters can work remotely after their first four weeks. |
| S1-097 | current-version | incomplete | incomplete |  |  | The response gives the receipt and alcohol conditions but omits that GBP 30 was the previous policy limit. |
| S1-100 | current-version | incomplete | incomplete | Yes |  | The answer omits that up to two devices may be registered and that the Company does not pay for personal devices; it also does not explicitly say nobody can approve the laptop. |
| S1-111 | fact | incomplete | incomplete |  |  | It correctly states the Sunday overtime rate but omits that directors and executives are not paid for overtime. |
| S1-116 | exception | incomplete | incomplete |  | correct | It gives the India limit of 10 days but omits the general 5-day limit included in the correct answer. |
| S2-005 | fact | incomplete | incomplete |  | correct | The claim answers no, but omits that lunch must be at least half an hour and no longer than one hour. |
| S2-008 | two-sections | incomplete | incomplete | Yes |  | The response gives the restoration conditions and scheduling deadline, but omits the 240-hour maximum carryover detail in the correct answer. |
| S2-011 | two-sections | wrong | incomplete | Yes | correct | The answer omits the 15-calendar-day grievance filing limit and incorrectly says no deadline is specified. |
| S2-012 | fact | incomplete | incomplete |  |  | The answer correctly says only one representative may serve at a time, but omits that the grievant may change representatives and must provide a signed written designation. |
| S2-013 | fact | incomplete | correct |  |  | It gives the correct rating-period dates but omits that annual appraisals must be completed within 45 days after the period ends. |
| S2-014 | fact | incomplete | incomplete |  |  | The answer correctly says a PIP is not required, but omits that rating officials should normally explain how the employee is falling short and how to improve. |
| S2-016 | current-version | incomplete | incomplete |  | correct | It correctly states the authorization requirement but omits that manual forwarding is allowed. |
| S2-017 | two-sections | incomplete | incomplete | Yes |  | The answer gives the authorization and data conditions but omits that AI use must follow GSA’s AI order and that use in GSA production environments must be approved. |
| S2-019 | fact | incomplete | incomplete |  |  | It identifies who takes role-based training but omits that all employees and contractors also take cybersecurity and privacy awareness training, as the correct answer specifies. |
| S2-022 | process | incomplete | correct |  |  | It omits that the user should then select a proper password following GSA’s guidelines. |
| S2-025 | old-version | incomplete | incomplete |  |  | It states the old download prohibition and its reason, but omits the instruction to obtain all software through the IT Service Desk. |

Marked down in run 2 only: S1-014, S1-024, S1-074, S1-095, S2-018.

## Current-version questions

| Question | Run 1 | Run 2 | Documents cited, run 1 | Old rule given as current |
|---|---|---|---|---|
| S1-016 | correct | correct | HR-04 (current) | No |
| S1-051 | correct | correct | HR-13 (current) | No |
| S1-079 | incomplete | correct | IT-03 (current) | No |
| S1-080 | incomplete | incomplete | IT-06 (current) | No |
| S1-093 | correct | correct | HR-04 (current) | No |
| S1-097 | incomplete | incomplete | HR-13 (current) | No |
| S1-100 | incomplete | incomplete | IT-06 (current) | No |
| S2-016 | incomplete | incomplete | gsa-it-rules-of-behavior (current) | No |

## Difference between the runs

The correct answers score moved by 1 question in each set, but the judge's verdict changed on 13 questions: S1-009, S1-012, S1-013, S1-014, S1-024, S1-049, S1-074, S1-079, S1-095, S2-011, S2-013, S2-018, S2-022. Some of that is the answer changing, and some is the judge.

## Limits

- The settings can't be tuned any more on these questions, because the final answers have been seen. A real improvement would need new test questions.
- Set 1 tuning scored 26 of 30 on correct answers, higher than either final set. Some of that gap is expected, because the settings were chosen on those questions.
- 8 expected answers were corrected before this run (`eval/questions-changelog.md`). Six of them are final questions. No others were changed after final answers were seen.
- The judge is the same model that writes the answers.
- Total spending for 005: $0.2280 of the $3 limit.
