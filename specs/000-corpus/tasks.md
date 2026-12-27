# 000-corpus: tasks

**Status:** Approved 2026-12-20
**Plan:** `plan.md`

Build in order. *Changed 2026-12-20:* T3-T18 run without stopping, and every user approval listed in them moves to T19 (spec decision 2). "All checks" means the pytest suite in `tests/corpus/`.

## Foundations

- [x] **T1. Set up the project and make a sample PDF in each layout**
  - **Do:** add `pyproject.toml` (Python 3.13), `.gitignore`, `render.py` and three layouts. Render one placeholder document, which isn't a real policy, in each layout. Keep short tables on one page and fix the extra table column.
  - **Covers:** R5, R6, R7, R16
  - **Test:** in all three PDFs, every page has selectable text, a header, a footer and a page number. The title details and synthetic label are present. `pymupdf4llm` returns every section heading and a table with the right rows and columns. The user agrees the layouts look different.

- [x] **T2. Download the GSA documents**
  - **Do:** write `fetch_gsa.py`, save the 10 PDFs and fill in `sources.csv`. Keep all of them out of git for now, with `publish` set to `don't publish`.
  - **Covers:** R13, R14, R15
  - **Test:** 10 PDFs open. Each page count matches the plan or has a note. Recalculated checksums match. No required field is empty. `.gitignore` excludes all 10.

- [x] **T3. Write the company profile**
  - **Do:** draft size, countries (UK and India), roles, departments, and invented names for people, products and places.
  - **Covers:** R1, R8
  - **Test:** every listed part is present, the employer is only "the Company", and the user marks the profile approved.

## Fact sheet

- [x] **T4. List the 40 policies and write the HR facts**
  - **Do:** fill in `policies.csv`, then add at least 5 rules for each of the 18 HR policies.
  - **Covers:** R2, R4
  - **Test:** 18 HR, 17 IT and 5 superseded rows match the plan's list. Target pages total 100-150. Every HR policy has 5 or more rules with no empty field. Owners and `applies_to` values come from the profile.

- [x] **T5. Write the IT security facts**
  - **Do:** add at least 5 rules for each of the 17 IT policies.
  - **Covers:** R2
  - **Test:** every IT policy has 5 or more rules with no empty field, and `applies_to` values come from the profile.

- [x] **T6. Write the superseded facts and the planted cases**
  - **Do:** add the rules for the 5 old versions. List the conflicts, exceptions and gaps in `planted-cases.csv`.
  - **Covers:** R2, R9, R10, R11, R12
  - **Test:** each old version has 5 or more rules and at least 3 listed differences. There are 10 or more exceptions and 15 or more gaps. Every value and section matches `facts.csv`. Rules sharing a topic but not a value are all listed as planted cases. The user approves the fact sheet.

- [x] **T7. Write the policy checks**
  - **Do:** add pytest checks that read the PDFs and compare them with the records.
  - **Covers:** R1, R3, R4, R5, R6, R7, R16
  - **Test:** the checks pass on a correct sample. They fail on samples with a wrong value, a missing section, a missing title detail, a page with no text and a missing label.

## Writing the policies

Each batch has the same steps and test.

- **Do:** write 5 policies from the approved facts and render them. Read each rule in context, and compare the batch with related policies already written.
- **Covers:** R1, R3, R5, R6, R7, R8, R12
- **Test:** all checks pass for every policy written so far, with zero fact mismatches. Each PDF is 2-25 pages. Every conflict found is fixed or listed. The user approves the batch, including that the writing is original and only profile names are used.

- [x] **T8. Batch 1:** annual leave, annual leave (old), passwords and MFA, passwords (old), information security
- [x] **T9. Review the proposed numbers**
  - **Do:** go through the numbers marked "proposed" in the spec with the user, using batch 1 as evidence. Change the spec first if any of them move.
  - **Covers:** R6, and the proposed numbers in R2, R9, R10 and R11
  - **Test:** the spec records the user's decision to keep or change each one.
- [x] **T10. Batch 2:** expenses and travel, expenses (old), sick leave, parental leave, hours and overtime
- [x] **T11. Batch 3:** remote work, remote work (old), working abroad, VPN and remote access, company laptops
- [x] **T12. Batch 4:** personal devices, personal devices (old), acceptable use, software installation, access control
- [x] **T13. Batch 5:** code of conduct, anti-harassment, discipline, grievances, outside work
- [x] **T14. Batch 6:** performance reviews, pay and bonuses, training, recruitment and referrals, probation and onboarding
- [x] **T15. Batch 7:** data classification, data retention, encryption, incident reporting, email and phishing
- [x] **T16. Batch 8:** cloud services, AI tools, vendor security, backup and recovery, leaving the company

## Final checks

- [x] **T17. Check all 40 policies for conflicts and gaps**
  - **Do:** compare related policies across the whole set. Search for every gap's terms, then read the closest sections.
  - **Covers:** R11, R12
  - **Test:** zero unlisted conflicts remain. Every gap's search finds nothing, and the reading confirms that no policy answers it.

- [x] **T18. Check the GSA documents for third-party material**
  - **Do:** look through all 10 PDFs for outside images, text and logos. Record a decision for each, and allow only the cleared files into git. Write `data/gsa/README.md` with credit and links.
  - **Covers:** R15
  - **Test:** every entry has one of the two allowed decisions and a note. `.gitignore` excludes exactly the files that aren't cleared. The readme links to all 10 originals and uses no GSA logo.

- [x] **T19. Finish and accept the set**
  - **Do:** write `data/synthetic/README.md`, render all 40 PDFs again, run all checks and search for real company names.
  - **Covers:** R3, R4, R6, R8, R16, both metrics
  - **Test:** all checks pass on exactly 40 PDFs totaling 100-150 pages. At least 3 layouts are used, 10 policies have a table, 8 have an appendix and 20 name another policy. Fact match is 100% and unlisted conflicts are 0. The readme has the synthetic label. The user confirms R8 and accepts the finished set.
  - **Changed 2026-12-27 (approved by the user, during 006 T7):** the test that each saved PDF is up to date no longer needs every byte to match. Positions may differ by up to 0.001 points, because GitHub's processor rounded four table boxes in HR-09 by 0.00006. Everything else must still match exactly.
