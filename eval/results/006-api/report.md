# 006: results for the API, on the laptop

**Date:** 2026-12-27. **Status:** accepted by the user 2026-12-27.
**Reported run:** `2026-12-27-144246-58d3c0b-laptop.json`, the first and only complete run.
**Settings:** the 005 answers (`gpt-6-luna`, 8 sections, medium reasoning), unchanged except for the two "I didn't find" lines (spec, Change 1).

**These are laptop results, not results for a deployed app.** The finished backend was started as it would be online and asked all 120 Set 1 questions, one at a time. The answers weren't scored, and nothing was tuned on them.

## In short

**The API met every target that applies to it.** It answered all 120 questions with no failures, for about a quarter of the cost target, and stayed well under the memory limit.

## Results

| Metric | Result | Target | Met |
|---|---|---|---|
| Peak memory | 297.9 MB | 450 MB or less | Yes |
| Cost per 1,000 questions, with question vectors | $0.2601 | About $1 | Yes |
| Failed requests | 0 of 120 | At most 1 of 120 | Yes |
| Seconds to the finished answer: median, 95th percentile | 0.84, 2.68 | Reported only | - |
| Seconds to the first claim: median, 95th percentile | 0.8, 2.59 | Reported only | - |

The plan's target of under 4 seconds for 95% of answers applies to the deployed app, so it is judged in 010.

- **Outcomes:** 90 answered, 12 partly answered and 18 not covered. These are counts, not scores.
- **No question needed a second try.**
- **Cost of the run:** $0.0312. Every paid run in 006 together: $0.0325 of the $1 limit.

## What stands out

- **Streaming hardly helps yet.** For the 69 answers with one claim, it appeared a median of 0.05 seconds before the end. For the 33 with more, the median was 0.17 seconds and the most was 0.62. The model spends most of its time before it writes. Streaming still ensures that nothing unchecked is shown.
- **One answer took over 4 seconds:** S1-001, at 4.35. It was the first question after the backend started. It was also the slowest in the T3 trial, where it was the first answer too. The likely cause is one-time work on the first question, but this wasn't tested. It matters more on a host that sleeps.
- **The other slow answers were long.** The next five used 473 to 645 output tokens, including the model's reasoning.

## Other checks in 006

| Check | Result | File |
|---|---|---|
| First memory test, with made-up replies, 3 questions at once | 322.1 MB | `2026-12-27-132738-0357b27-memory.json` |
| Live question vectors find the same 8 sections as the saved ones | 35 of 35 tuning questions | `2026-12-27-134228-1859bad-trial.json` |
| Tests on GitHub's Linux computers | Passed, with 63 tests skipped because they need files that aren't published | GitHub Actions, commit `1607d6d` |

## Limits

- **The laptop is faster than a small server.** Render Free, for example, has a tenth of a processor. Speed and memory have to be measured again in 010.
- **Questions were asked one at a time.** The first memory test had 3 at once, but with made-up replies. Real answers for several visitors at once haven't been measured.
- **Speed also depends on OpenAI and the internet connection,** and this was one run on one afternoon.
- **The 005 weakness remains.** An answer can suggest that no rule exists when one wasn't found. The new wording and the fixed warning reduce the risk, but don't remove it.
- **Usage counts start again when the backend restarts.** Prepaid OpenAI credit, with auto-recharge off, is the final stop.
