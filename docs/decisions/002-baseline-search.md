# 002: How the baseline searches and is scored

**Date:** 2026-12-23
**Feature:** 003-baseline, T6

These choices were fixed before any score was seen. 004 uses the same embedded text, vectors and scoring, so only the search changes.

## 1. What text is embedded

**Decision:** the policy title, the section heading, then the chunk's text. A heading of "unknown" is left out.

| Option | Result |
|---|---|
| Chunk text only | Simplest, but 365 of the 406 Set 1 chunks don't contain their policy's title, and 152 of the 766 Set 2 chunks don't contain their heading |
| Title, heading and text (chosen) | Every chunk says which policy it's from |
| Also add version, status and dates | Not chosen. The baseline should show how often old versions get in the way, not try to fix it |

**Evidence:** counts from the chunk files. The options were not compared by score, so we can't say how much the title and heading help.

**Reason:** with text only, the baseline could be weak for a reason unrelated to vector search, and hybrid search would look better than it deserves.

## 2. How widely Chroma searches

**Decision:** `ef_search` and `ef_construction` are both 1,000, more than the 766 chunks in the larger set.

| Option | Top 5 different from the exact calculation |
|---|---|
| Chroma's defaults | 7 of 150 questions, with 766 made-up vectors |
| 1,000 (chosen) | 0 of 150 with the same made-up vectors, and 0 of 150 with the real vectors and questions |
| No index, exact calculation only | Always exact, but then the baseline wouldn't be Chroma, which is in the locked stack |

**Evidence:** a trial on 2026-12-23 while planning, and the check in `policylens.search.build` on the real data (T3). The defaults were not tried on the real data.

**Reason:** a miss should show a limit of vector search, not a shortcut taken by the database. With so few chunks, a wide search is practical. If a set grows to 1,000 chunks, the code stops and asks for a higher number.

## 3. What "top 5" counts

**Decision:** five chunks, not five sections.

| Option | Result |
|---|---|
| Chunks (chosen) | Matches what the answer model would receive |
| Sections, with parts of a split section counted once | Could give a higher score, because a long section would take one place instead of several |

**Evidence:** in Set 1, every section is one chunk, so both options give the same score. In Set 2, 91 sections are split, and 10 of the 25 answerable questions depend on one of them.

**Reason:** if one long section fills several of the five places, the answer model sees less, and the score should show that.

## Limits

- Scores move in steps. One question is about 1.4 points in Set 1 final (72 questions) and 4 points in Set 2 (25 questions).
- Chroma's scores differ from the exact ones by about 0.000002, so scores are rounded to 5 decimals and ties go in chunk ID order.
