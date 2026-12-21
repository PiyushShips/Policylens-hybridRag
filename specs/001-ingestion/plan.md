# 001-ingestion: plan

**Status:** Approved 2026-12-21
**Spec:** `spec.md`, approved 2026-12-20

## Approach

Each PDF goes through four steps. **Read:** `pymupdf4llm` returns every page as blocks (heading, text, list, table, header, footer) with their positions. We drop repeated headers, footers and contents pages, and recover any text the parser missed. **Find sections:** each block is assigned to a section, using the PDF's own outline where it has one and numbered headings where it doesn't. **Chunk:** each section becomes one chunk, or several if it's over 400 words. **Save and check:** chunks are written to one file for each set, along with a report. It all runs on the laptop, with no new dependencies.

## What was tested before planning

Throwaway tests on 2026-12-21, outside the project, on all 50 PDFs. These are planning evidence, not results.

| Finding | Effect on the plan |
|---|---|
| The parser labels each block with a type and a position | Most headers and footers can be dropped by label, not by guessing from the text |
| Some labels are wrong. "CIO-IT Security-01-07, Revision 8" is sometimes labeled as text or a heading | Text that repeats in the same place across pages is also dropped |
| **The parser silently left 15 blocks empty:** 11 effective dates and 3 section headings in Set 1, and a signature line in Set 2 | Empty blocks are read again from the same position with plain PyMuPDF. This recovered the text in all 15 |
| Every numbered heading in the other 37 Set 1 policies matched its source | A simple numbering rule is enough for Set 1 |
| 9 of the 10 GSA PDFs have a built-in outline, with levels and positions. It includes headings that the parser labeled as list items, such as Telework 4.4 and 8.4 | The outline is the main guide to sections in those 9 |
| The 2019 Rules of Behavior has no outline | It needs the numbering rule: 1, 2, 3 and so on, in order |
| The IT Security Policy PDF contains a second document, the GSA Cybersecurity Handbook, from page 24. Its sections 1, 2 and 3 repeat earlier numbers | "Handbook" is treated like a chapter in the section reference |
| When a table continues on a new page, the parser turns its first row into column headings | Continued tables get the original headings back, and that row becomes a normal row. A split table also repeats the heading above it, and rows the parser cut apart are reread with PyMuPDF's table finder (both added in T8, 2026-12-21). If the PDF printed the headings again, the extra copy is dropped and counted in the report (spec decision 6, added 2026-12-21) |
| No GSA PDF was found to state an effective date for the document itself | All 10 will be "unknown", as spec decision 2 allows |
| A second run with the network blocked gave identical output for all 50 PDFs. It took 29 seconds with 4 processes | R14 looks achievable, and tests can parse everything once and share it |

## Components and files

```text
policylens/ingestion/
  documents.py       # expected documents, and errors for bad files
  details.py         # title, number, version, date and status
  read.py            # PDF -> clean blocks with page numbers
  sections.py        # blocks -> sections
  chunks.py          # sections -> chunks, including tables and long sections
  report.py          # counts and metrics
  __main__.py        # runs everything
scripts/ingestion/
  check_rules.py     # fact sheet rules against the chunks (added in T7; ingestion can't read the answer key)
tests/ingestion/     # one test file for each module, plus checks on the full output
data/chunks/
  set1.jsonl  set2.jsonl                     # generated, not in git
eval/results/001-ingestion/
  report-set1.json  report-set2.json         # saved reports and metrics
  hand-review/<doc_id>.md                    # five review records
docs/decisions/001-finding-sections.md       # why the outline comes first
.claude/skills/build-task/SKILL.md           # due during 001 in the locked plan
```

Also changed: `pyproject.toml` (test paths), `.gitignore` (`data/chunks/`) and `CLAUDE.md` (the new command).

Command: `uv run python -m policylens.ingestion`

## Data formats

**Chunk files:** one JSON object per line, in document and page order.

| Field | Type | Example |
|---|---|---|
| `chunk_id` | text, unique | `HR-13:7:1` (document, section, part) |
| `set` | 1 or 2 | `1` |
| `doc_id` | text | `HR-13` |
| `doc_number` | text | `HR-13`, or `HRM 6010.1F` for GSA |
| `title` | text | `Expenses and Travel Policy` |
| `version` | text | `4.0`, `Revision 8` or `unknown` |
| `effective_date` | `YYYY-MM-DD` or `unknown` | `2026-01-01` |
| `status` | `current` or `superseded` | `current` |
| `chapter` | text, or `none` if the document has no chapters | `Chapter 6: Annual Leave` |
| `section` | text | `7`, `Appendix A` or `unknown` |
| `heading` | text | `Meals` |
| `first_page`, `last_page` | integer, from 1 | `2`, `2` |
| `text` | Markdown | `7. Meals ...` |

**Reports:** run date, git commit, settings, SHA-256 of the chunk file, the counts the spec asks for, and the metrics beside their targets.

## How sections are decided

1. **Set 1:** a heading such as `4. Booking leave` or `Appendix A. ...` starts a section. Smaller unnumbered headings stay in the text. When chunks are made, the title block joins section 1 (spec decision 5, added 2026-12-21).
2. **GSA with an outline:** each numbered or appendix entry starts a section, at the position the outline gives. Chapter entries set the chapter. *Added 2026-12-21, during T3:* outlines can leave sections out, so a numbered heading or paragraph also starts a section when its number fits between its neighbors.
3. **GSA without an outline:** top-level numbers that continue in order start a section.
4. **Unnumbered headings:** before the first numbered section, a heading such as "Purpose" becomes its own section, with an "unknown" number. Later ones, such as the repeated "Control:" in Access Control, stay in the text of their numbered section.
5. **Headings with no text of their own:** these don't become chunks. The heading is kept in the first section below them.
6. **Anything else:** text is kept, and its section is "unknown".

These rules apply to every document of that kind. None is written for one named document.

## Choices and tradeoffs

| Choice | Alternatives | Why |
|---|---|---|
| Use the PDF outline first for GSA | Parser headings only; a rule for each document | It has the correct levels and finds headings the parser misses. Not every PDF has one, so a fallback is needed |
| Our own section splitter | LangChain's text splitters | They don't track pages, chapters or table headings, which are what citations need. LangChain starts in 003 |
| List the 40 expected Set 1 IDs in the code | Read `policies.csv`; accept any file in the folder | R1 bans reading the answer key, and without a list a missing file would go unnoticed |
| JSON Lines for chunks | CSV, a database | Handles long text and tables, and is easy to load in 003 and 004 |
| Keep chunk files out of git, and save their checksum | Commit them | Set 2 includes text from two PDFs we chose not to publish. Anyone with the PDFs can rebuild the files and compare |
| Parse with 4 processes | One at a time | Much faster, and the results stay in a fixed order |

## Risks

| Risk | How we find out early |
|---|---|
| **Main risk: a GSA section gets the wrong number, chapter or boundary.** Citations would look right but point to the wrong place | Sections are built in T3, before chunking. Found sections are compared with the outline, and T8 checks them by hand |
| The parser drops text in a way we haven't seen | T2 measures the words kept on every page, not only the total |
| Dropping repeated text removes real policy text | T2 lists everything it removed, so the list can be read |
| A table row is cut in half by a page break, as in Maintaining Discipline pages 14-15 | Both halves are kept, with the column headings. T8 checks a table that crosses a page |
| GitHub Actions won't have the two unpublished GSA PDFs | Those tests skip with a clear message there, and must pass on the laptop |
| Fixes for GSA turn into tuning | Only reading errors are fixed (spec decision 3), and each fix is noted in the decision record |

## Coverage

| Requirement | Tasks |
|---|---|
| R1 All 50, nothing else | T1, T6 |
| R2 Problem files | T1 |
| R3 Every field | T5, T6 |
| R4 Set 1 details | T4 |
| R5 Superseded | T4, T6 |
| R6 Page numbers | T5, T8 |
| R7 One section per chunk | T3, T5 |
| R8 Unique references | T3 |
| R9 Unclear sections kept | T3, T6 |
| R10 No text lost | T2, T6 |
| R11 Repeated text removed | T2, T6 |
| R12 Tables | T5, T8 |
| R13 400-word limit | T5 |
| R14 Repeatable, offline | T6 |
| R15 Hand review | T8 |
| Metric: rules in the right chunk | T7 |
| Metric: correct section, Set 2 | T8 |
| Metric: text kept | T6 |
