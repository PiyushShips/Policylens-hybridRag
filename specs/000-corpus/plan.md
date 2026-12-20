# 000-corpus: plan

**Status:** Approved 2026-12-20
**Spec:** `spec.md`, approved 2026-12-20

## Approach

Facts come first, documents second. We agree the company profile, then a fact sheet holding every key rule, then the list of planted cases. Claude writes each policy from those facts as a simple HTML file. A small script turns each file into a PDF using PyMuPDF, which is already in the stack. A second script reads the finished PDFs and checks them against the fact sheet, because the PDFs are what the app will index. Policies are written in 8 batches of 5 and checked after each batch. The user reviews everything together at the end (spec decision 2, changed 2026-12-20). The GSA documents are a separate, smaller job: download, record and check.

## What was tested before planning

A throwaway test on 2026-12-20, outside the project, made a 3-page PDF with PyMuPDF and read it back.

| Finding | Effect on the plan |
|---|---|
| PyMuPDF can create PDFs from HTML with headings, lists, bordered tables, headers, footers and page numbers | No new tool is needed |
| The text was selectable, and `pymupdf4llm` recovered the headings and section numbers | The method suits 001-ingestion |
| A table that crossed a page was split, without repeating its header row | T1 must find a way to keep short tables on one page |
| `pymupdf4llm` added an empty column to one table, possibly because of the centered header cells | T1 tries left-aligned header cells |
| Installing on Python 3.15 (this laptop's default) failed because `onnxruntime` has no build for it. Python 3.13 worked | The project uses Python 3.13 |
| Since version 2.0, the `pymupdf4llm` code ships inside the `pymupdf` package, and the old package is an empty placeholder | Install `pymupdf` 2.3. It's the same tool, so the stack doesn't change |

Three of the 10 GSA links were also checked, and all three responded.

## Components and files

```text
pyproject.toml                    # Python 3.13, pymupdf, pytest
.gitignore                        # .env, .venv, and GSA PDFs until cleared
data/synthetic/
  README.md                       # synthetic label, what's here
  reference/                      # answer key: 001 must never index this folder
    company-profile.md
    policies.csv                  # one row per policy
    facts.csv                     # the fact sheet
    planted-cases.csv             # conflicts, exceptions, gaps
  source/<policy_id>.html         # editable policies
  pdf/<policy_id>.pdf             # generated, never edited by hand
data/gsa/
  README.md                       # credit and links
  sources.csv                     # source record
  <doc_id>.pdf
scripts/corpus/
  render.py                       # HTML + policies.csv -> PDF
  layouts/{a,b,c}.css             # three layouts
  fetch_gsa.py                    # download, count pages, checksum
tests/corpus/                     # pytest checks for the requirements
```

## Data formats

All records are CSV files, so they can be reviewed in a spreadsheet. Dates are `YYYY-MM-DD`.

**`policies.csv`**: `policy_id`, `title`, `set_group` (`hr`, `it`, `superseded`), `version`, `effective_date`, `status` (`current`, `superseded`), `owner`, `replaced_by` (blank if current), `layout` (`a`, `b`, `c`), `target_pages` (integer), `batch` (1-8)

`render.py` prints the title block, header and footer from this file, so those details are written in only one place.

**`facts.csv`**

| Field | Type | Example |
|---|---|---|
| `rule_id` | text, unique | `HR-01-R03` |
| `policy_id` | text | `HR-01` |
| `section` | text | `4.2` |
| `topic` | text, shared across policies | `annual-leave-carry-over` |
| `rule` | one sentence | Unused leave that can be carried into the next year |
| `value` | exact wording the section must contain | `5 days` |
| `applies_to` | role or country from the profile, or `all` | `all` |

`topic` is what makes conflicts findable: two rules with the same topic but different values must be a planted case or a mistake.

**`planted-cases.csv`**: `case_id`, `type` (`conflict`, `exception`, `gap`), `topic`, `first_rule`, `first_value`, `first_section`, `second_rule`, `second_value`, `second_section`, `search_terms`, `note`

- Conflict: first is the old rule, second is the new one.
- Exception: first is the general rule, second is the exception.
- Gap: the rule fields are blank, and `search_terms` lists words that must not appear in any policy.

**`sources.csv`**: `doc_id`, `title`, `number`, `page_url`, `file_url`, `downloaded_on`, `expected_pages`, `pages`, `sha256`, `status` (`current`, `superseded`), `publish` (`checked, OK to publish`, `don't publish`), `note`

**Policy source**: the body only, with section numbers typed out so they never shift.

```html
<h2>4. Carrying over leave</h2>
<p>4.2 Employees may carry over up to 5 days of unused leave.</p>
```

The values above are examples, not decided rules.

## Choices and tradeoffs

| Choice | Alternatives | Why |
|---|---|---|
| Create PDFs with PyMuPDF | Word or Google Docs export; a browser; another PDF library | Already in the stack, repeatable and tested. Its styling is more basic than a browser's |
| Write policies in HTML | Markdown | PyMuPDF reads HTML directly. Markdown would need an extra converter |
| CSV records | JSON, YAML | Easy to review in a spreadsheet. Long text is less comfortable |
| Check the PDFs, not the HTML | Check the source files | The PDF is what gets indexed, so this also catches rendering faults |
| Plain text search for `value`, plus a human review | Ask a model to judge | Free and repeatable. It can't tell whether a value is used in the right sentence, so review is still needed |
| GSA PDFs stay out of git until cleared | Remove them later | A file committed by mistake stays in the history |

## Risks

| Risk | How we find out early |
|---|---|
| **Main risk: policies contradict each other by accident.** This would make correct answers look wrong in every later test | The fact sheet is compared by `topic` before any writing (T6), each batch is checked as it's written, and all 40 are compared at the end (T17) |
| Policies sound alike, making retrieval unrealistic | Batch 1 mixes lengths, all 3 layouts and both departments. The user judges it before batch 2 |
| PDFs look fine but extract badly | T1 reads a sample of each layout back with `pymupdf4llm` |
| A value is present but in the wrong sentence | Each batch's rules are read in context, as well as searched for |
| A "gap" is answered in different words | Search the terms, then read the closest sections (T17) |
| GSA has replaced or moved a file | T2 downloads everything near the start and records any page count difference |
| User review becomes the bottleneck: about 120 pages | Batches of 5, each with a short summary of its rules and planted cases |

## Coverage

| Requirement | Tasks |
|---|---|
| R1 Company profile | T3, T7, T8, T10-T16 |
| R2 Fact sheet | T4, T5, T6 |
| R3 Policies match facts | T7, T8, T10-T16, T19 |
| R4 The 40 policies | T4, T7, T19 |
| R5 Required details | T1, T7, T8, T10-T16 |
| R6 Length and layout | T1, T7, T8, T9, T10-T16, T19 |
| R7 Selectable text | T1, T7, T8, T10-T16 |
| R8 Original, unnamed | T3, T8, T10-T16, T19 |
| R9 Superseded differences | T6 |
| R10 Exceptions | T6 |
| R11 Gaps | T6, T17 |
| R12 No accidental conflicts | T6, T8, T10-T16, T17 |
| R13 GSA copies | T2 |
| R14 GSA sources | T2 |
| R15 Third-party check | T2, T18 |
| R16 Synthetic label | T1, T7, T19 |
| Metric: fact match | T19 |
| Metric: unlisted conflicts | T17 |
