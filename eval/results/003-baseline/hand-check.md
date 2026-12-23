# 003 baseline: hand check of the "before" run

**Date:** 2026-12-23
**Checked by:** Claude, by reading the full text of the chunks. Accepted by the user 2026-12-23
**Before run:** `2026-12-23-142442-72085e8.json`
**Repeat run:** `2026-12-23-142444-72085e8.json`

The task asked for 5 hits and 5 misses. Only one question missed, so this covers that miss and 9 hits, chosen to include low positions, older versions ranked first, and questions where a section was missing.

| Question | Saved result | What was checked | Correct? |
|---|---|---|---|
| S2-023 | Miss, found at 8 | Only section 3.6 answers it. The top 5 are other parts of the same topic | Yes |
| S1-001 | Hit at 1 | HR-03 section 7 gives the notice period | Yes |
| S1-041 | Hit at 3 | IT-08 section 3 covers documents with no label. Sections 1 and 4 rank above it | Yes |
| S2-001 | Hit at 1 | Telework section 6 covers discipline for being AWOL | Yes |
| S2-024 | Hit at 4 | The 2019 document, section 9, names the methods. Three Access Control chunks rank above it | Yes |
| S1-016 | Hit at 2, older version above | HR-04-OLD section 3 is first, HR-04 section 3 is second | Yes |
| S1-051 | Hit at 2, older version above | HR-13-OLD section 3 is first, HR-13 section 3 is second | Yes |
| S1-100 | Hit at 4, older version above, not all found | IT-06-OLD is first. IT-06 section 3 is found, section 8 isn't in the top 5 | Yes |
| S1-022 | Hit at 1, not all found | IT-05 section 3 is found, IT-03 section 4 isn't in the top 5 | Yes |
| S2-017 | Hit at 1, not all found | Rules of Behavior section 1 is found, IT Security Policy section 1.13 isn't in the top 5 | Yes |

## Other checks

- The two runs have identical question lines and scores.
- Separate code, using none of the project's search or scoring code, compared the saved vectors directly. It gave the same position for the correct section on all 127 scored questions.
- No result came from the other set.
