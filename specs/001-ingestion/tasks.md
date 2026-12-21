# 001-ingestion: tasks

**Status:** Approved 2026-12-21
**Plan:** `plan.md`

Build in order, and stop after each task for the user. Tests are in `tests/ingestion/`. After every task, the full `uv run pytest` suite must also pass.

- [x] **T1. Set up ingestion and check the input files**
  - **Do:** create the package and `documents.py`, with the 40 expected Set 1 IDs and the 10 GSA IDs from `sources.csv`. Stop with a clear error for a missing, damaged or text-free PDF. Add the `/build-task` skill.
  - **Covers:** R1, R2
  - **Test:** exactly 40 and 10 documents are listed, and the 40 match `policies.csv` (read by the test only). Each kind of bad file stops with an error that names it. A missing GSA file's message includes the download command.

- [x] **T2. Read PDFs into clean blocks**
  - **Do:** write `read.py`. Recover empty blocks, drop headers, footers and contents pages, and keep a list of what was removed.
  - **Covers:** R10, R11
  - **Test:** all 11 effective dates and 3 headings that the parser missed are present. At least 99% of the words in each PDF are kept, not counting removed material. No block contains the synthetic label, "Docusign Envelope ID" or a "Page 2 of 3" line. No contents-page entries remain. The removed list contains no policy text.

- [x] **T3. Find the sections (riskiest)**
  - **Do:** write `sections.py` with the rules in the plan. Record the choice in `docs/decisions/001-finding-sections.md`.
  - **Covers:** R7, R8, R9
  - **Test:** in all 40 Set 1 policies, sections match the headings in the source files exactly. In the 9 GSA documents with an outline, every numbered outline entry is found, and no numbers are skipped between neighboring sections (added 2026-12-21). The 2019 Rules of Behavior gives sections 1 to 11 in order. No two sections in a document share a reference, including in Time and Leave and the IT Security Policy. Text with no clear section is kept as "unknown".

- [x] **T4. Read the document details**
  - **Do:** read title, number, version, effective date and status from the Set 1 PDFs. For GSA, use `sources.csv` and what the PDF prints.
  - **Covers:** R4, R5
  - **Test:** all five details match `policies.csv` for all 40 policies. Exactly 6 documents are superseded. A detail that isn't found gives "unknown".

- [ ] **T5. Turn sections into chunks**
  - **Do:** write `chunks.py`. Split long sections between paragraphs or table rows, repeat column headings, and rejoin tables that cross a page.
  - **Covers:** R3, R6, R7, R12, R13
  - **Test:** every chunk has every field, with no "unknown" in Set 1. No chunk is over 400 words unless it is a single paragraph or row, which is listed. No chunk mixes two sections. In Set 1, the title block is in the section 1 chunk. In Set 1, each chunk starts and ends on its stated pages, and every table row is in one chunk with its column headings. A sample table that crosses a page keeps its headings.

- [ ] **T6. Run everything and save the reports**
  - **Do:** write `report.py` and the command. Save both chunk files and both reports. Add the command to `CLAUDE.md`.
  - **Covers:** R1, R3, R5, R9, R10, R11, R14, metric: text kept
  - **Test:** the output has exactly the 50 expected documents. Two runs with the network off give identical chunk files. So does a run with the reference folder missing (tested on a copy). Text kept is reported for each set beside its 99% target.

- [ ] **T7. Check the fact sheet rules against the chunks**
  - **Do:** for each of the 323 rules, look for its value in the chunks for its section, and add the result to the Set 1 report.
  - **Covers:** metric: rules in the right chunk
  - **Test:** the result is saved beside its 100% target, with every miss listed. The check fails on a sample with a value in the wrong section.

- [ ] **T8. Review five documents by hand**
  - **Do:** compare chunks with the PDF pages for HR-13, IT-03-OLD, IT-01 and Rules of Behavior 2019 in full, and for at least 30 chunks across the chapters of Time and Leave. Also check one GSA table that crosses a page. Claude does the first comparison and the user confirms it. Each record says who checked what.
  - **Covers:** R6, R12, R15, metric: correct section, Set 2
  - **Test:** five records are saved, listing what was compared and every error. The Set 2 score is saved beside its 90% target. Reading errors are fixed and T6-T7 are run again.

- [ ] **T9. Finish and accept**
  - **Do:** go through the spec's "Done when" list and update the status in `CLAUDE.md`.
  - **Covers:** all requirements
  - **Test:** all tests pass, all three metrics are saved and compared with their targets, and the user accepts the results.
