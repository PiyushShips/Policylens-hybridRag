# Test set changelog

Every change to `eval/questions.jsonl` after version 1.0, newest first, with the reason (spec 002 R15). Questions are never changed to raise a score.

To change the file: edit it, raise `version` on every question, add an entry here headed `## <version> (<date>)`, then run `uv run python -m scripts.testset.check`. The check fails if the file changed and the version and entry weren't updated.

## 1.1 (2026-12-23)

Corrected the answers to 8 Set 1 questions that disagreed with the policy text or left out part of the rule. Approved by the user. No question, section, type or tuning/final part changed.

| Question | Part | Answer in 1.0 | Answer in 1.1 | Policy text |
|---|---|---|---|---|
| S1-017 | tuning | Only when there is a sign that someone else may know it. Passwords don't expire on a schedule. | Only when there is a sign that someone else may know it, or if Information Security asks you to after an incident. Passwords don't expire on a schedule. | IT-03 3.4 |
| S1-035 | final | Receipts are needed for spending above GBP 10. | Receipts are needed for anything above GBP 10 in the UK or INR 1,000 in India. | HR-13 3.3 |
| S1-050 | tuning | Email and calendar only. Company files can't be opened on a personal device. | Company email and calendar, plus the sign-in app and the calling app, on a registered device. Quillbox, Larkspur and Pennywhistle aren't available on a personal device, so use your Company laptop for them. | IT-06 4.1, 4.2 |
| S1-054 | final | The budget is GBP 800 a year. If a course costs more than GBP 1,000 and you leave within 12 months of finishing it, you repay part of the cost, provided you signed a repayment agreement. | The budget is GBP 800 a year. If a course costs more than GBP 1,000 and you leave within 12 months of completing it, you repay the full cost if you leave in the first 3 months, two thirds in months 4 to 6, and one third in months 7 to 12. You owe nothing if there is no signed repayment agreement. | HR-14 6.2, 6.3 |
| S1-076 | final | On flights of 8 hours or more. Everyone else flies economy. | On flights longer than 8 hours. Everyone else books economy or standard class. | HR-13 5.1, 5.2 |
| S1-080 | final | After 2 minutes, with a device code of at least 6 digits. | After no more than 2 minutes. It must be protected by a code of at least 6 digits, a fingerprint or face recognition. | IT-06 5.1 |
| S1-104 | final | Only encrypted. | Only if it is encrypted and the data owner has approved it. Use a Quillbox link that works only for the named person. | IT-08 5.2 |
| S1-111 | final | Yes, 2 times the normal rate on Sundays and public holidays. | Yes, for approved overtime: overtime on a Sunday or a public holiday is paid at 2 times the normal hourly rate. Directors and executives aren't paid for overtime. | HR-06 5.1, 5.3, 5.4 |

S1-054 also cites paragraph 6.2 now.

**How it was found:** after three tuning rounds in 005 had been scored, S1-017 and S1-050 were seen to be marked wrong for answers that matched the policy. Claude then read all 127 answerable questions against the sections they cite, and searched both document sets for answers to the 23 "not covered" ones. The tuning scores were known by then, and the first two corrections can change which round wins. No final question had been answered.

**Limits of the check:** answers were compared with their cited sections, not with every other section, and by Claude, who also drafted the original answers.

## 1.0 (2026-12-22)

First frozen version, approved after the user's hand review of all 150 questions.

- Set 1: 120 questions (102 answerable, 18 unanswerable), split into 35 tuning and 85 final.
- Set 2: 30 questions (25 answerable, 5 unanswerable), all final.
- 7 Set 1 questions list also-acceptable sections (spec Change 1).
