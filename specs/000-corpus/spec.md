# 000-corpus: policy documents

**Status:** Approved 2026-12-20. Complete 2026-12-20
**Depends on:** nothing
**Used by:** 001-ingestion, 002-test-set and every later spec

## Goal

Create the documents PolicyLens will answer questions about: 40 synthetic policies (Set 1) and saved copies of 10 real GSA documents (Set 2). Set 1 is written from a fact sheet, so we know the correct answers, the deliberate conflicts and the gaps before any testing starts.

## Inputs and outputs

**Inputs:** the document lists, links and rules in section 1.4 of `projectstackandspecs.md`.

**Outputs**

| Output | Contents |
|---|---|
| Company profile | Size, countries, roles and departments. Refers only to "the Company" |
| Fact sheet | The key rules, each with an ID, value, policy and section |
| Planted-case list | Every deliberate conflict, exception and gap |
| Set 1 | 40 policies: editable source plus PDF, in `data/synthetic/` |
| Set 2 | 10 GSA PDFs, in `data/gsa/` |
| Source record | Where each GSA file came from, when, and its checksum |

## Requirements

### Company profile and fact sheet

**R1. The company profile is written and approved before any policy.**
Check: the profile is marked approved, and no policy uses a country, role or department that isn't in it.

**R2. The fact sheet lists the key rules for all 40 policies.** Each rule has an ID, a value, the policy and the section number.
Check: every policy has at least 5 rules (proposed), and no rule has an empty field.

**R3. The policies match the fact sheet.**
Check: for every rule, the named section exists and states the same value. Zero mismatches.

### Set 1: synthetic policies

**R4. Set 1 contains the 40 policies named in the plan:** 18 HR, 17 IT security and 5 superseded versions.
Check: the files match the plan's list, with none missing or extra.

**R5. Every policy states its title, policy number, version, effective date, status, owner and numbered sections.**
Check: all seven are present in every PDF. Each superseded policy names the version that replaced it.

**R6. Policies vary in length and layout.**
Check:
- Each PDF is 2–25 pages, and Set 1 totals 100–150 pages (changed from 200–280 on 2026-12-20, see decision 4).
- There are at least 3 visibly different layouts (proposed).
- At least 10 policies contain a table, 8 have an appendix and 20 refer to another policy by name (proposed).
- Every PDF has a header, a footer and page numbers.

**R7. Every PDF contains real, selectable text.**
Check: text can be extracted from every page, with no pages that are only an image.

**R8. The writing is original and the Company stays unnamed.**
Check: the user confirms that no private company policy, SANS template or paid standard was copied or lightly reworded. A search finds no real company named as the employer, and all people, products and places of work are invented (countries may be real).

### Planted cases

**R9. Each superseded policy differs from its current version in at least 3 rules (proposed).**
Check: the planted-case list shows the old value, new value and both sections for each difference.

**R10. At least 10 rules have an exception by role or country (proposed).**
Check: each is listed with the general rule, the exception and where both appear.

**R11. At least 15 plausible topics are deliberately left out (proposed),** to support the unanswerable questions in 002.
Check: each gap is listed, and a search of all 40 policies confirms that none of them answers it.

**R12. There are no accidental conflicts.**
Check: related policies are compared with each other. Every conflict found is either fixed or added to the planted-case list.

### Set 2: GSA documents

**R13. All 10 GSA documents in the plan are saved as our own copies.**
Check: 10 PDFs open correctly, and their page counts match the plan (443 in total) or the difference is recorded.

**R14. The source of each GSA file is recorded.**
Check: each entry has a title, document number, link, download date, page count, checksum and status (current or superseded). Recalculating each checksum gives the same value.

**R15. GSA files are checked for third-party material before they're published in the repository.**
Check: each entry says "checked, OK to publish" or "don't publish". Files that aren't cleared stay out of GitHub, and the record links to the original.

### Labels

**R16. Set 1 is clearly labeled as synthetic.**
Check: every PDF and the `data/synthetic/` readme include "Synthetic policies for a fictional company. Not real HR, legal or security advice."

## Metric

| Metric | How it's measured | Target |
|---|---|---|
| Fact match | Fact sheet rules stated correctly in the named section | 100% |
| Unlisted conflicts | Conflicts found in review that aren't on the planted-case list | 0 |

## Out of scope

- Splitting documents into chunks or extracting fields (001-ingestion)
- Writing test questions (002-test-set)
- Scanned documents, other languages and file types other than PDF
- Legal accuracy. These are invented company rules, not statements of any country's law

## Decisions

Approved by the user on 2026-12-20.

1. **Countries:** the Company operates in the UK and India.
2. **Writing:** Claude drafts the policies from the approved fact sheet, in batches of about 5. The user reviews each batch before the next one starts. *Changed 2026-12-20:* the user asked for this work to be finished without stopping, so Claude runs T3-T18 in one go and the user reviews the profile, fact sheet and policies together at the end (T19). Nothing is marked as approved by the user before then.
3. **Proposed numbers:** the numbers marked "proposed" apply for now and are reviewed after the first batch. Any change is made here first.
4. **Length, 2026-12-20:** the user chose about 120 pages for Set 1 in place of 240. The first policy covered its subject fully in 3 pages, against a planned 7, so the longer target would have needed padding.
5. **Proposed numbers, 2026-12-20:** the user accepted the remaining proposed numbers as they are, and accepted the finished set.

## Done when

- [x] The company profile and fact sheet are approved
- [x] All 40 policies exist as PDFs and match the fact sheet
- [x] Every planted conflict, exception and gap is listed
- [x] All 10 GSA documents are saved, with sources, dates and checksums
- [x] Both metrics meet their targets
- [x] The user has reviewed the finished set
