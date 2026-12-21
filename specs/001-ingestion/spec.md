# 001-ingestion: PDFs to section chunks

**Status:** Approved 2026-12-20
**Depends on:** 000-corpus (complete 2026-12-20)
**Used by:** 002-test-set, 003-baseline, 004-hybrid, 005-answers

## Goal

Turn the 50 policy PDFs into chunks: pieces of text that each belong to one section and carry the details needed to cite it. Search, citations and "which version is current" all depend on these details, so a mistake here would look like a search or answer mistake later.

## Inputs and outputs

**Inputs**

- 40 PDFs in `data/synthetic/pdf/` (Set 1)
- 10 PDFs in `data/gsa/`, plus `data/gsa/sources.csv` for their titles, numbers, links and status (Set 2)

**Outputs**

- One chunk file for each set, which 003 and 004 both index without changes
- A short report for each set: documents, pages, chunks, longest chunk, and how many chunks have an "unknown" field

**Each chunk has**

| Field | Meaning |
|---|---|
| Chunk ID | Unique, and the same on every run |
| Set | Set 1 or Set 2 |
| Document ID, number and title | For example `HR-01`, Annual Leave Policy |
| Version | As printed in the document |
| Effective date | As stated in the document |
| Status | Current or superseded |
| Section number and heading | Including the chapter when there is one, such as Chapter 6, section 3.1 |
| First and last page | PDF page numbers, counted from 1 |
| Text | The section's text, with tables kept as tables |

A value that can't be found is stored as "unknown". It is never guessed.

## What we know about the documents

Measured on 2026-12-20 by running `pymupdf4llm` on all 10 GSA documents and 3 synthetic ones.

| Finding | Why it matters |
|---|---|
| Headers and footers stay in the text. In Access Control, the running header is read as a heading 9 times | They would fill chunks with repeated text and create false sections |
| In Time and Leave, 32 section numbers are used more than once, because numbering restarts in each chapter | "Section 3.1" alone can't identify a section |
| The 2019 Rules of Behavior has at least 10 numbered sections, but only 2 are marked as headings | Headings alone would miss most of its sections |
| Access Control, Identification and Authentication, and the IT Security Policy contain tables of contents | Contents pages could be mistaken for real sections |
| The longest block under one heading is about 2,580 words in Set 2, and 217 words in the 3 synthetic documents | Some GSA sections must be split |
| Some tables continue on the next page without their header row | Rows could lose their meaning |

## Requirements

### Reading the documents

**R1. All 50 PDFs are processed, and nothing else is.** The answer key in `data/synthetic/reference/` is never read by the ingestion code.
Check: the output contains exactly the 40 and 10 expected document IDs. Ingestion gives the same output when the reference folder is missing.

**R2. A problem file stops the run with a clear message.** This covers a missing, damaged or text-free PDF.
Check: a test for each case stops with an error that names the file. If a GSA file is missing, the message says how to download it.

### Chunk details

**R3. Every chunk has every field, filled in or "unknown".**
Check: no field is missing or empty in either set. Set 1 has no "unknown" values.

**R4. Set 1 document details are correct.** They are read from the PDFs.
Check: title, number, version, effective date and status match `policies.csv` for all 40 policies.

**R5. Superseded documents are marked.**
Check: exactly 6 documents are superseded: 5 in Set 1 and the 2019 Rules of Behavior in Set 2. Every chunk has its document's status.

**R6. Page numbers are correct.**
Check: for every Set 1 chunk, the start of its text is on its first page and the end is on its last page. In Set 2, this is checked in the hand review.

### Sections

**R7. Each chunk belongs to one section.** In Set 1, a section is a numbered heading or an appendix, and paragraph numbers such as 4.2 stay in the text. The title block at the top of each policy is kept with section 1 (decision 5).
Check: every section and appendix in all 40 policies has at least one chunk, and no chunk contains text from two sections.

**R8. Section references are unique within a document.** When numbering restarts, the chapter is included.
Check: no two different sections in a document share the same reference. Time and Leave chunks name their chapter.

**R9. Text without a clear section is kept.** Its section is "unknown".
Check: the report counts these chunks for each document.

### Text

**R10. No policy text is lost.**
Check: at least 99% (proposed) of the words in each PDF, not counting the material removed under R11, appear in its chunks.

**R11. Repeated page headers, footers, page numbers and contents pages are removed.**
Check: no chunk contains the synthetic label, "Docusign Envelope ID" or a "Page 2 of 3" line. No chunk is made up of contents-page entries.
When a table continues on a new page, column headings that the PDF prints again also count as repeated text (decision 6). The report counts them.

**R12. Tables stay readable.**
Check: every table row in Set 1 is in one chunk, together with its column headings. In Set 2, this is checked in the hand review, including one table that crosses a page.

**R13. No chunk is longer than 400 words (proposed).** Longer sections are split between paragraphs or table rows, and each part keeps its section details.
Check: the longest chunk is within the limit. A single paragraph or table row above the limit is listed in the report.

### Running it

**R14. Ingestion is repeatable and runs on the laptop without calling a paid service.**
Check: two runs give identical files, with the network switched off.

**R15. Five documents are checked by hand, including at least two from GSA.** Proposed: HR-13 (tables), IT-03-OLD (superseded), IT-01 (longest in Set 1), GSA Time and Leave (chapters), and GSA Rules of Behavior 2019 (few headings).
Check: a saved record for each document lists what was compared with the PDF and any errors. For Time and Leave, at least 30 chunks spread across its chapters are checked (proposed). The other four are checked in full.

## Metrics

Set 1 and Set 2 are reported separately.

| Metric | How it's measured | Target |
|---|---|---|
| Rules in the right chunk, Set 1 | The 323 fact sheet rules whose value is in a chunk for the correct section | 100% (proposed) |
| Correct section, Set 2 | Hand-checked chunks with the right section number and heading | At least 90% (proposed) |
| Text kept, both sets | Words in the PDFs that appear in the chunks, as in R10 | At least 99% (proposed) |

## Out of scope

- Embeddings, Chroma and search (003-baseline)
- Qdrant and keyword search (004-hybrid)
- Test questions (002-test-set)
- Scanned documents, image text and file types other than PDF
- Uploading documents through the app

## Decisions

Approved by the user on 2026-12-20.

1. **Chunk size in Set 1:** a chunk is a whole section, not a single paragraph. Paragraph numbers such as 5.2 stay in the text, so citations can still point to them.
2. **GSA dates:** the effective date is "unknown" unless the PDF states one. The app relies on status, not dates, to choose the current version.
3. **Tuning on Set 2:** fixes for reading errors, such as a missed heading, are allowed. Set 2 search or answer scores are never used to choose chunk sizes or other settings.
4. **Proposed numbers:** accepted for now. If the 400-word limit changes later, 003 and 004 must both be run again.
5. **Title block in Set 1 (added 2026-12-21):** the title, number, version, date, status and owner printed above section 1 are kept in the section 1 chunk. This loses no text and leaves no "unknown" section. The downside is that a question about the owner is cited to section 1.
6. **Reprinted column headings (added 2026-12-21):** when a table is rejoined across pages, its headings are kept once in each chunk. The extra copies in the PDF are treated as repeated text under R11, so R10 doesn't count them as lost. The 99% target is unchanged.

## Done when

- [x] Every chunk has all fields or "unknown"
- [x] All 50 documents are processed, and the report is saved for each set
- [x] Five documents are checked by hand, including at least two from GSA
- [x] All three metrics are saved and compared with their targets
- [x] The user has reviewed the results (accepted 2026-12-21)
