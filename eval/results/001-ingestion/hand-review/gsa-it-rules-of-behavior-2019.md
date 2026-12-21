# Hand review: gsa-it-rules-of-behavior-2019

**Document:** GSA Information Technology (IT) General Rules of Behavior, CIO 2104.1B CHGE 1  
**Chunk file:** set2.jsonl, SHA-256 `008e49742b22c929f4cec7adfecdbc37f5c3a491025e19cde43158d56a8f2013`

| Who | What | Date |
|---|---|---|
| Claude | First comparison, using images of the PDF pages | 2026-12-21 |
| User | Checked `gsa-it-rules-of-behavior-2019:9:1` against page 2 onward of the PDF: correct | 2026-12-21 |

## What was compared

Every chunk, all 5 pages. Includes the rules table, which runs across pages 2 to 4. For each chunk: section number, heading, chapter, pages, text and tables.

## Errors and notes

- **Fixed: rules separated from their category.** The parser cut "Personal Use" into three rows, two with a blank category, and did the same to other categories. Rows are now reread from the drawn table lines, which also fixed missing spaces such as "OrderCIO".
- **Not fixed, minor:** the stray "- " before "of Federal Automated Information Resources" in section 6, reference a.
- **Not fixed, minor:** on page 3 the second Privacy rule has a blank category, because the PDF leaves that cell blank after the page break. It follows the Privacy row in the same chunk.
- **Note:** the section 11 chunk includes "e-Signed by David Shive on 2019-04-02". This comes from the PDF's signature field and doesn't show in the page image that was used.

## Chunks checked

| Chunk | Chapter | Section | Heading | Pages | Section correct |
|---|---|---|---|---|---|
| `gsa-it-rules-of-behavior-2019:opening:1` | none | unknown | unknown | 1-1 | Yes |
| `gsa-it-rules-of-behavior-2019:order:1` | none | unknown | ORDER | 1-1 | Yes |
| `gsa-it-rules-of-behavior-2019:1:1` | none | 1 | Purpose | 1-1 | Yes |
| `gsa-it-rules-of-behavior-2019:2:1` | none | 2 | Cancellation | 1-1 | Yes |
| `gsa-it-rules-of-behavior-2019:3:1` | none | 3 | Explanation of Change | 1-1 | Yes |
| `gsa-it-rules-of-behavior-2019:4:1` | none | 4 | Objectives | 1-1 | Yes |
| `gsa-it-rules-of-behavior-2019:5:1` | none | 5 | Applicability | 1-1 | Yes |
| `gsa-it-rules-of-behavior-2019:6:1` | none | 6 | References | 1-2 | Yes |
| `gsa-it-rules-of-behavior-2019:7:1` | none | 7 | Roles and Responsibilities | 2-2 | Yes |
| `gsa-it-rules-of-behavior-2019:8:1` | none | 8 | Penalties for Non-compliance | 2-2 | Yes |
| `gsa-it-rules-of-behavior-2019:9:1` | none | 9 | IT General Rules of Behavior | 2-4 | Yes |
| `gsa-it-rules-of-behavior-2019:9:2` | none | 9 | IT General Rules of Behavior | 4-4 | Yes |
| `gsa-it-rules-of-behavior-2019:10:1` | none | 10 | Deviations | 5-5 | Yes |
| `gsa-it-rules-of-behavior-2019:11:1` | none | 11 | Signature | 5-5 | Yes |
