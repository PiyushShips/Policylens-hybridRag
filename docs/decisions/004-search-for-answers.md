# 004: Search by meaning only

**Date:** 2026-12-23
**Feature:** 004-hybrid, T6
**Decided by the user:** 2026-12-23, after seeing the results

## Decision

From 005 onward, the app uses vector search alone in Qdrant Edge. Hybrid search stays in the code and the README as a tested experiment, and isn't live.

## Options

| Option | Result |
|---|---|
| Vector search alone in Qdrant Edge (chosen) | Same scores as the Chroma baseline, and simpler than hybrid |
| Hybrid: vectors and BM25 keywords, merged with RRF | No clear difference from the baseline in any set or part |

## Evidence

Vector search alone, then hybrid:

| | Questions | Recall@5 | MRR | Up | Down | Sign test | Verdict |
|---|---|---|---|---|---|---|---|
| Set 1 final | 72 | 1.0 → 0.9861 | 0.9178 → 0.8888 | 2 | 7 | 0.1797 | no clear difference |
| Set 1 tuning | 30 | 1.0 → 1.0 | 0.9111 → 0.9027 | 1 | 2 | 1.0 | no clear difference |
| Set 2 | 25 | 0.96 → 0.96 | 0.915 → 0.9373 | 2 | 1 | 1.0 | no clear difference |

| | All sections found | Older version above the current one |
|---|---|---|
| Set 1 final | 7 → 7 of 11 | 4 → 3 of 7 |
| Set 1 tuning | 2 → 3 of 3 | 0 → 1 of 3 |
| Set 2 | 0 → 0 of 3 | 0 → 0 of 1 |

Files, in `eval/results/`:
- Before: `003-baseline/2026-12-23-142442-72085e8.json`
- Vector search alone in Qdrant Edge: `004-hybrid/2026-12-23-150231-595cd98-qdrant-vector.json`
- Hybrid: `004-hybrid/2026-12-23-150232-595cd98-hybrid.json`
- Comparison: `004-hybrid/comparison-baseline-to-2026-12-23-150232-595cd98-hybrid.json`

## Reason

The rule was fixed before any hybrid score was seen (spec 004, decision 3): use hybrid only if Set 1 final is clearly better and nothing is clearly worse. It wasn't, so the simpler search stays (constitution 5).

In all 10 questions that got worse, the correct section came lower by words than by meaning. The policies share many everyday words, so matching words often pointed to another section. `eval/results/004-hybrid/hand-check.md` has the details.

## Limits

- This doesn't show that hybrid search is worse. The drop on Set 1 final is also within what chance could explain.
- Only one hybrid version was tested, with Qdrant's default settings. Other weights might do better, but testing them on these questions would be tuning on the final set.
- The policies are small in number, and Set 1 is clearly written. With more documents, or with codes and part numbers that need exact matches, hybrid search could be worth testing again.
- Older policies still rank above current ones in some questions. 005 has to handle that.
