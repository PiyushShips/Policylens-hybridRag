# 007-react-ui: tasks

**Status:** Approved 2026-12-28
**Plan:** `plan.md`

Build in order. Stop after each task. **Paid** marks tasks that call OpenAI.

From T3 on, every task also runs these **page checks** on each view it adds, in Chromium and WebKit: no accessibility failures, no sideways scrolling or cut-off text at 320, 390, 768 and 1280 pixels, a visible change within 100 milliseconds of a click or key, and at most 300 KB for the first view. The user gets screenshots to compare with the mockups.

- [x] **T1. Setup, and a stream in a real browser (riskiest)**
  - **Do:** create `frontend/` with the tools in the plan. Write `api.ts`, `visit.ts`, the fake backend and its samples, and a bare page with no design that shows claims as they arrive. Add the Python tests that compare the samples with the real API.
  - **Covers:** R4, R11, R16, R17
  - **Test:** in both browsers, the first claim is visible while the stream is still open. Pieces cut at every possible place give the same events. After a discard, a lost connection, or no ending within the time limit (tested with a short one), no claim is left. The samples have the same fields, codes and texts as replies from the real API with a fake OpenAI. Builds with two backend addresses each call the right one, and no built file holds a key. The page also reads the health check and one section from the real backend, which is free.

- [x] **T2. Policy text**
  - **Do:** write `policy.tsx`, which turns a section's text into paragraphs, lists and tables.
  - **Covers:** R8, R15
  - **Test:** for all 406 sections, the words and numbers shown equal the API's text in the same order, apart from a heading already shown above. All 54 with tables give a table, with no table symbols left. HTML in the text stays plain text. An unknown pattern is shown, not dropped. Where `data/app/` is missing, the 406-section test is skipped by name, and a few made-up sections of every kind are still tested.

- [x] **T3. Home view, asking and ready status**
  - **Do:** write the home view, question box, examples, label and status, with the mockups' look (01, 07).
  - **Covers:** R1, R2, R3, R6, R12, R13, R14
  - **Test:** typing with Enter, the button and an example each send exactly one request, and repeated presses during an answer send none. Lengths of 0, 500 and 501, with spaces and emoji, agree with the API's rule in a shared list that Python also checks. Typing works while the health check has no reply. "Ready" appears within 2.5 seconds of the backend being ready and never without its reply. "Waking up" doesn't appear if the reply comes within half a second, and the page gives up after the limit. The label equals the API's. The page checks pass.

- [x] **T4. Answer view**
  - **Do:** write the answer view: working state, claims with citations, the three outcomes and the warning (02, 03, 05, 08). Citations don't open yet.
  - **Covers:** R3, R4, R5, R6, R9, R13, R14
  - **Test:** each outcome shows the API's exact text, and "not covered" shows no citation. The claims at the end equal the finished answer's. A citation from an old policy says "Superseded". A second question sends only itself, and the first answer is gone. The start and end of an answer are announced to screen readers. The page checks pass.

- [x] **T5. Source panel**
  - **Do:** write the panel: beside the answer on a computer, over it on a phone (03, 09).
  - **Covers:** R7, R8, R9, R11, R13, R14
  - **Test:** every citation opens with one click, and each field equals the API's reply. Closing returns to the citation that opened it, with the answer in place. A wide table scrolls inside the panel only. An old policy says "Superseded". If the section can't be fetched, the panel offers to try again and the answer stays. The page checks pass with the panel open.

- [ ] **T6. "How it was retrieved" view**
  - **Do:** write the separate view (04), a narrow layout for phones, and the links to it from all three outcomes.
  - **Covers:** R6, R9, R10, R13, R14
  - **Test:** every value equals the made-up answer's, for each outcome and with different numbers of sections. Each section opens. "Back to answer" and the browser's Back button both return to the same answer. The page checks pass.

- [ ] **T7. When things go wrong, and the safety checks**
  - **Do:** write the messages for every row in R11 (06), and the checks that cover the whole page.
  - **Covers:** R6, R11, R13, R14, R15, R16
  - **Test:** every row in R11 shows the right message and choices, keeps the question, and never says "I don't know". The countdown ends at the right time, and daily limits have none. Nothing is sent again without a click. HTML and script in the question, claims, missing part and source appear as plain text. A whole visit contacts only the page's own address and the backend, and leaves the question in no storage or address. A whole visit works with the keyboard only. Animation stops when the device asks for that. The page checks pass.

- [ ] **T8. GitHub Actions**
  - **Do:** add a second job to `tests.yml` that installs from the lock file, checks types, builds the page and runs its tests in both browsers. The user pushes.
  - **Covers:** R19
  - **Test:** both jobs pass on GitHub, with skipped tests listed by name. A page test broken on purpose, on a separate branch that the user pushes, makes the run fail. The branch isn't merged.

- [ ] **T9. Ten real questions, and the report (paid)**
  - **Do:** write `visit.py`. It starts the real backend and the built page, asks the 10 questions in a real browser, and opens every citation. Show the user the 10 questions first. Test it with a fake OpenAI, then the user commits before the run. Then write `report.md` and update `CLAUDE.md` and the README's status table.
  - **Covers:** R13, R18
  - **Test:** none of the 10 questions is in a test set. The file has 10 entries with no missing field, comes from committed code and holds no key. In all 10, the page shows what the API sent and every citation opens. The page adds 100 milliseconds or less in the slowest. The spending stop works in a test, and the cost is in `spending.json`. The report shows each metric next to its target. All Python and page tests pass. The user compares the page with the 9 mockups and accepts it.
