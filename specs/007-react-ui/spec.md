# 007-react-ui: the web page

**Status:** Approved 2026-12-28
**Depends on:** 006-api (complete)
**Used by:** 010-deployment

## Goal

Give visitors a web page where they can ask a question, read the cited answer, open the policy section behind each citation, and see which sections the search found. The page must be as honest as the API behind it: "I don't know", missing parts, old policies and errors are all shown plainly. This feature is built and checked on the laptop. Going online comes later, in 010-deployment.

## Inputs and outputs

**Inputs**

- The 006 API, unchanged: ask a question, look up a source, health check
- The 9 mockups in `mockups/`, which set the layout and look. Where a mockup and this spec disagree, this spec wins

**Outputs**

| Output | Contents |
|---|---|
| Home view | Heading, question box, 4 example questions, ready status (mockups 01, 07) |
| Answer view | Question, claims with their citations, warning, box for the next question (02, 03, 05, 08) |
| Source panel | The cited section: beside the answer on a computer, over it on a phone (03, 09) |
| "How it was retrieved" view | The sections given to the model, with scores (04) |
| Messages | Waking up, limits and errors (06) |
| Result file and screenshots in `eval/results/007-react-ui/` | The checks with the real backend, labeled as laptop results |

## What we know

- **The API already sends everything the mockups show.** No backend change is expected. If one turns out to be needed, the work stops and the 006 spec is changed first.
- **The mockups don't cover everything.** These are missing, and are specified below: tables in policy text (54 of the 406 sections have one), a cited section from an old policy, the retrieval view on a phone, a source that won't open, a lost connection, and 5 of the API's messages (`visitor_per_day`, `everyone_per_day`, `cost_per_day`, `at_once`, `not_ready`).
- **The wait comes before the first claim.** In 006, the median was 0.8 seconds to the first claim and 0.84 to the finished answer. The view shown while nothing has arrived therefore matters more than the one between claims.
- **005 has a known weakness.** An answer can wrongly suggest that no rule exists, so the API's warning must be easy to see.

## Requirements

### Asking

**R1. A visitor can ask a question by typing it or choosing an example.** The button and the Enter key both send it. The 4 examples are those in mockup 01. While an answer is being written, a second question can't be sent.
Check: tests send a question in all three ways, and exactly one request is made each time. Pressing Enter or the button repeatedly during an answer makes no further request.

**R2. The question's length is checked before sending.** Empty questions can't be sent. Over 500 characters, the page shows the count, as in mockup 06, and doesn't send. Characters are counted as the API counts them.
Check: tests with 0, 500 and 501 characters, with spaces at the ends and with emoji, agree with the API's own rule.

**R3. Each question stands alone.** A new question replaces the previous answer, and nothing suggests that the app remembers earlier ones.
Check: a test asks two questions. The second request contains only the second question, and the first answer is gone from the page.

### Answers

**R4. Claims appear as they arrive, each with its own citations.** Until the first claim arrives, the page shows that it is working. If the API says to discard claims, they are removed at once.
Check: a test with a slow made-up stream shows the first claim before the stream ends. After a discard, no discarded text is on the page. At the end, the claims shown equal those in the finished answer, in the same order.

**R5. All three outcomes are shown in the API's own words.**

| Outcome | What the page shows |
|---|---|
| Answered | The claims |
| Partly answered | The claims, then the API's line about the missing part, set apart from them |
| Not covered | The API's "I don't know" line and no citations, with a link to the sections it checked |

Check: a test for each outcome finds the API's exact text. It may be split between a heading and a line below, as in mockup 05.

**R6. The label and the warning are always shown.** The label, "Synthetic policies for a fictional company. Not real HR, legal or security advice.", is on every view, including before any question and during errors. The API's warning is on every finished answer.
Check: tests find the exact label in every view, and the exact warning with all three outcomes. A test compares the page's label with the API's.

### Sources

**R7. Every citation opens its section with one click or tap.** Its label names the policy and the section. The panel shows the title, section, heading, status, pages, version, effective date and full text. The answer stays in place when the panel closes.
Check: tests open and close every citation of a made-up answer, and compare each field with the API's reply.

**R8. The policy text is complete and readable.** Tables are shown as tables, and numbered paragraphs keep their numbers. Only a heading already shown above the text may be left out.
Check: a test displays all 406 Set 1 sections and compares their words and numbers with the API's text. Nothing else is missing, added or out of order. All 54 with tables show a table, with no leftover table symbols.

**R9. Old policies are clearly marked.** "Superseded" is shown in words, not only by color, on the citation, in the source panel and in the retrieval view.
Check: a test with a superseded citation finds the word in all three places.

**R10. "How it was retrieved" shows what the search found.** It shows every section given to the model, in order, with its rank, heading, policy, section, page, status, score and whether it was cited. It also shows the number read, the number cited and the time taken. Each section can be opened as in R7. The view is available for all three outcomes.
Check: tests compare every value with a made-up finished answer, for each outcome. No number is written into the page's code.

### When things go wrong

**R11. Every failure says what happened and what to do next.** The API's own message is shown. An error is never shown as "I don't know", and the visitor's question is kept so it can be sent again.

| Situation | What the visitor can do |
|---|---|
| `too_slow`, `failed`, or the connection is lost | Try again |
| `visitor_per_minute`, `at_once` | Try again after a countdown |
| `visitor_per_day`, `everyone_per_day`, `cost_per_day` | Read when to come back. No countdown |
| `question_length`, `bad_request` | Change the question |
| `not_ready` | Wait, as in R12 |
| Anything else, such as `not_allowed` or an unknown code | Read the API's message, or a general one if there is none |
| A source won't open | Try again in the panel. The answer stays |

Check: a test for each row, including a stream that stops halfway. If no ending arrives within 35 seconds (proposed: the API's limit is 30), the page stops waiting and shows an error. The page never resends a question by itself, because each one is paid for.

**R12. The page shows whether the backend is ready.** It asks the health check when it opens, and shows "Waking up", with the text "PolicyLens is starting. This can take a little while.", if there is no "ready" within half a second (proposed), until there is one. A question typed meanwhile is kept, but can't be sent yet. The home view appears without waiting for the backend. While it waits, the page asks again every 2 seconds (proposed), so it notices quickly. The 2 minutes (proposed) is only when it gives up: it then says that PolicyLens can't be reached and offers to try again.
Check: the home view is usable for typing while the health check has no reply. "Ready" appears within 2.5 seconds of the backend becoming ready. With a backend that replies within half a second, "Waking up" never appears. Tests with a backend that is ready, slow, not ready and unreachable show the right status each time. "Ready" is never shown without a "ready" reply.

### For everyone

**R13. It works on phones and computers.**
Check: at widths of 320, 390, 768 and 1280 pixels, every view has no sideways scrolling of the page, and nothing is cut off or overlapping. A wide table may scroll inside its own area. The user compares the finished page with the 9 mockups and accepts it.

**R14. It can be used with a keyboard and a screen reader.** Text has enough contrast, controls have names, and the start and end of an answer and any errors are announced. Closing a panel returns to the citation that opened it, and animation stops for people who turned it off on their device.
Check: an automatic accessibility check finds no WCAG 2.2 AA failures in any view. A test completes the whole visit, from question to source and back, with the keyboard only.

### Safety and privacy

**R15. Text from visitors, the model and policies is never run as code.**
Check: a test puts HTML and script in the question, a claim, the missing part and a source. All of it appears as plain text and nothing runs.

**R16. The page keeps secrets and visitors' questions private.** It holds no key. It contacts only the backend and its own address, so there are no outside fonts, trackers or analytics. Questions aren't saved in the browser or put in the web address.
Check: a search of the built files finds no key. A test records every request during a visit and finds no other address. Browser storage and the web address don't contain the question.

**R17. The page isn't tied to one host.** The backend's address is a setting.
Check: the page is built with two different addresses and no code change, and each build calls the right one. No code names a hosting company.

### Checking

**R18. The page works with the real backend.** 10 questions are asked through the page, in a real browser: the 4 examples, 3 whose answers should cite a table or an old policy, and 3 the policies don't cover. They are newly written, not taken from the test sets. This checks the page, not the quality of the answers: nothing is scored or tuned.
Check: the saved file has 10 entries, each with its outcome or error, whether the page showed what the API sent, and whether every citation opened. It records the date, commit and cost, and comes from committed code. Paid runs in 007 stop at $0.25 in total (proposed).

**R19. The free tests run on every push.** They use a made-up backend, no key and no outside network. The existing Python tests still pass.
Check: a run on GitHub passes, and a page test broken on purpose makes one fail.

## Metrics

All targets are proposed.

| Metric | How it's measured | Target |
|---|---|---|
| Complete visits | R18: the page shows what the API sent, and every citation opens | 10 of 10 |
| Accessibility failures | R14, all views | 0 |
| Delay added by the page | From the answer's last piece arriving to it being shown, slowest of the 10 in R18 | 100 milliseconds or less |
| Response to a click or key | From sending a question, or opening a source or view, to a visible change, slowest in the browser tests. The source's text may follow | 100 milliseconds or less |
| Download size | All files needed for the first view, compressed | 300 KB or less |

**Estimate, not a result:** R18 should cost under 1 cent, from the 006 result of $0.2601 per 1,000 questions.

If a visit in R18 fails because of OpenAI or the internet connection, it is reported, and that question may be asked once more. A failure caused by the page must be fixed and all 10 repeated. Every run is saved.

## Out of scope

- Choosing a host. The user wants the app to respond as fast as it can (2026-12-28), so 010 must weigh hosts that don't sleep, and their cost, against free ones that do
- Going online, the real wake-up time, and the demo video for the README (010-deployment)
- Any change to the API, the answers, the search or the usage limits
- Follow-up questions, chat history, accounts, and sharing or saving answers
- Opening the original PDF. The panel shows the section's text and page number
- Dark mode, a logo and other languages
- Set 2 (GSA) documents
- Collecting feedback or analytics

## Decisions

Approved by the user on 2026-12-28, following the recommendations in the draft.

1. **One question at a time** (R3), as in the mockups. A chat look would suggest that follow-ups work, and the API doesn't remember earlier questions. "Chat" in `projectstackandspecs.md` was clarified to match.
2. **Test-only tools for the page:** one for its parts, one that drives a real browser, and an accessibility checker. `plan.md` names them, and none reaches visitors. This is an addition to the locked stack.
3. **"How it was retrieved" is a separate view,** as in mockup 04, because the table needs the width. The arrow in mockup 03 points right instead of down.
4. **The waking message** is "PolicyLens is starting. This can take a little while." No host is chosen, so no time is promised. 010 can add the measured time.
5. **Proposed numbers:** accepted.
6. **Speed:** the user wants the app to respond as fast as it can. R12 and the metrics were tightened, and 010 must weigh this when choosing the host.

## Done when

- [ ] Every check in R1-R19 passes
- [ ] On the laptop, a visitor can ask a question and open its source
- [ ] The results of R18 and the metrics are saved from committed code
- [ ] The user has compared the page with the mockups and accepted it
