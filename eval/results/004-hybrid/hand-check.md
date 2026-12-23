# 004 hybrid: check of the "after" run

**Date:** 2026-12-23
**Checked by:** Claude. The user reviewed the results on 2026-12-23
**Before:** `../003-baseline/2026-12-23-142442-72085e8.json`
**Control:** `2026-12-23-150231-595cd98-qdrant-vector.json`
**After:** `2026-12-23-150232-595cd98-hybrid.json`
**Repeat:** `2026-12-23-150232-595cd98-hybrid-2.json`

The task asked for up to 10 moved questions. All 15 were checked, by looking at where the correct section came in each list and which chunks were placed above it.

| Question | Before | After | Correct section in the meaning list | In the word list | Placed above it after the merge |
|---|---|---|---|---|---|
| S1-016 | 2 | 1 | 2 | 1 | Nothing. HR-04-OLD dropped, because it was 15th by words |
| S1-100 | 4 | 3 | 4 | 4 | IT-06-OLD, IT-07 |
| S1-005 | 2 | 4 | 2 | not in the top 20 | HR-06, HR-13 |
| S1-035 | 1 | 2 | 1 | 3 | HR-13 Appendix B |
| S1-070 | 1 | 2 | 1 | 5 | IT-05 section 3 |
| S1-080 | 2 | 4 | 2 | 20 | IT-06-OLD, IT-05 Appendix A, IT-01 |
| S1-082 | 1 | 2 | 1 | 3 | HR-03 section 4 |
| S1-091 | 3 | 6 | 3 | 19 | HR-05, HR-13, HR-01-OLD |
| S1-104 | 1 | 2 | 1 | 4 | IT-12 |
| S1-077 (tuning) | 2 | 1 | 2 | 2 | Nothing |
| S1-050 (tuning) | 2 | 4 | 2 | not in the top 20 | IT-06 sections 8 and 3, IT-06-OLD |
| S1-052 (tuning) | 1 | 2 | 1 | 5 | IT-03 section 3 |
| S2-018 | 2 | 1 | 2 | 2 | Nothing |
| S2-024 | 4 | 3 | 4 | 3 | Access Control, Telework |
| S2-023 | 8 | 10 | 8 | 20 | Other password sections |

**Pattern:** in all 10 questions that got worse, the correct section was lower in the word list than in the meaning list, or missing from its top 20. Both lists count equally, so the word list pulled it down.

## Other checks

- The control has the same Recall@5 and MRR as the baseline in every set and part, and the same top 5 for all 150 questions. So the change comes from keyword search and not from the new database.
- The two hybrid runs have identical question lines and scores.
- Separate code recounted Recall@5, MRR, the questions that moved and the sign test for each set and part. All agree with the comparison file.
- A separate merge of the two lists gave the same top 10 for all 15 questions.
