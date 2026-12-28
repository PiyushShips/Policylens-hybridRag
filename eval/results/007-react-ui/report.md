# 007: results for the web page, on the laptop

**Date:** 2026-12-28. **Status:** the user compared the page with the 9 mockups and accepted it on 2026-12-28.
**Reported run:** `2026-12-28-222045-f1c6992-visits.json`, the first and only run. Pictures of every visit are in the folder with the same name.
**Settings:** the finished 006 backend, unchanged, and the built page in Chromium.

**These are laptop results, not results for a deployed app.** 10 questions were asked through the page in a real browser. This checks the page, not the answers: nothing was scored, and nothing was tuned.

## In short

**The page met every target.** In all 10 visits it showed exactly what the API sent, and every citation opened the right section.

## Results

| Metric | Result | Target | Met |
|---|---|---|---|
| Complete visits | 10 of 10 | 10 of 10 | Yes |
| Accessibility failures | 0 in 168 checks | 0 | Yes |
| Delay added by the page, slowest of the 10 | 17.9 ms | 100 ms or less | Yes |
| Response to a click or key, slowest of 18 in the browser tests | 46.2 ms | 100 ms or less | Yes |
| Download size of the first view, compressed | 80.7 KB | 300 KB or less | Yes |

**Cost of the run:** $0.0025, of the $0.25 limit for all of 007.

## The 10 visits

| # | Question | Outcome | Citations opened | Seconds to answer |
|---|---|---|---|---|
| 1 | How fast must I report a lost laptop? | answered | 1 of 1 | 6.48 |
| 2 | Can I use a USB stick? | answered | 1 of 1 | 1.95 |
| 3 | When do shift workers call in sick? | answered | 1 of 1 | 2 |
| 4 | How do I raise a grievance? | answered | 4 of 4 | 4.47 |
| 5 | What do the four performance ratings mean? | answered | 4 of 4 | 1.16 |
| 6 | What does each incident grade mean, and how quickly is each one handled? | answered | 5 of 5 | 2.24 |
| 7 | What did the old annual leave policy from 2023 say about unused leave? | answered | 3 of 3 | 2.31 |
| 8 | Where can I park my bicycle? | not covered | none to open | 0.96 |
| 9 | What is on the canteen menu this week? | not covered | none to open | 0.94 |
| 10 | Is there a company choir I can join? | not covered | none to open | 1.04 |

- **What was compared:** the question, every claim, citation and warning, the full text and details of each cited section, and every value in "How it was retrieved".
- **Tables and old policies:** questions 5 and 6 cited a table, and question 7 cited a superseded policy, as planned.
- **No question needed a second try,** and the page contacted only its own address and the backend.

## What stands out

- **The wait is the backend and OpenAI, not the page.** The page added at most 17.9 ms to answers that took 0.94 to 6.48 seconds.
- **The first question was the slowest again,** at 6.48 seconds. The first question after a start was also the slowest in both 006 runs. The likely cause is one-time work, but this still hasn't been tested. It matters for 010, above all on a host that sleeps.
- **Some answers cite one section several times.** All 4 claims about the performance ratings have the same citation. That is correct, but it repeats itself on the page.

## Limits

- **How the delay is measured:** in the page, from its code receiving the last piece of the answer to the finished answer being drawn. Time the browser needs before that isn't included.
- **10 questions on one laptop, on one evening.** Speed also depends on OpenAI and the internet connection.
- **Real answers were checked only in Chromium.** WebKit, the engine behind Safari, was tested with made-up replies. No real phone was used.
- **None of the 10 answers was partly answered.** That view was tested only with made-up replies.
- **An automatic check can't find every accessibility problem.** No person using a screen reader has tried the page.
