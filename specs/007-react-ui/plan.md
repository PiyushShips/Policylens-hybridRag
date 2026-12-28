# 007-react-ui: plan

**Status:** Approved 2026-12-28
**Spec:** `spec.md`, approved 2026-12-28

## Approach

A small React app in a new `frontend/` folder. It is one page with three views: home, answer, and "How it was retrieved". The page asks the 006 API a question, reads the stream as it arrives, and shows each claim at once. Policy sections are fetched when a citation is opened. When built, the page is a handful of plain files that any web host can serve.

To keep it fast, it has no outside fonts and only one library that visitors download: React.

## How a question is shown

```text
question -> "working on it" straight away -> claim -> claim -> finished answer
                                             discard: remove the claims, keep working
                                             error, lost connection or 35 s: remove the claims, show the message
```

- **One list of states** covers the whole visit: idle, working, finished or failed. Every event from the API moves the page from one state to the next in one function, which can be tested without a browser.
- **The finished answer replaces the claims shown so far.** They should be equal, and this way the page always matches the API.
- **A lost connection:** the API can't send "discard" then, so the page removes the claims itself.
- **Backend status:** the page asks `/api/health` when it opens, then every 2 seconds until it is ready, for up to 2 minutes. It asks again after `not_ready` or a lost connection.

## Components and files

```text
frontend/
  index.html
  package.json, package-lock.json   # exact versions
  vite.config.ts, tsconfig.json
  playwright.config.ts
  src/
    main.tsx, App.tsx      # start, and which view is shown
    api.ts                 # the three API calls, and the stream reader
    visit.ts               # the states of a visit
    health.ts              # ready, waking up or can't be reached
    policy.tsx             # policy text to paragraphs, lists and tables
    words.ts               # fixed texts, citation names, dates, question length
    views/                 # Home, Answer, Retrieval
    parts/                 # QuestionBox, Citation, SourcePanel, Message, Status
    style.css              # Tailwind, with the mockups' colors and sizes
  tests/
    unit/                  # logic and policy text, no browser
    browser/               # the whole page in a real browser
    fake-backend.ts        # made-up replies: slow, broken, limited or not ready
    samples.json           # made-up replies, also checked by Python
scripts/ui/visit.py        # the 10 real questions, paid
tests/ui/                  # Python tests: samples and fixed texts match the real API
eval/results/007-react-ui/
```

Also changed:

- `.github/workflows/tests.yml` and `tests/api/test_workflow.py`: a second job for the page
- `.gitignore`: Playwright's reports
- `CLAUDE.md`: new commands, once each has been run
- `README.md`: the status table, at the end

Nothing in `policylens/` changes.

## Tools

The spec approved three kinds of test tool. These three were approved by the user on 2026-12-28. Versions were checked on 2026-12-28, and all of them support Node 26, which is on this Mac.

| Tool | Why | Reaches visitors |
|---|---|---|
| `vitest` 5.1.2 | Tests the page's logic. Made for Vite | No |
| `@playwright/test` 1.66.1 | Drives a real browser. It can test Chromium and WebKit, the engine behind Safari and iPhones | No |
| `@axe-core/playwright` 4.14.1 | The accessibility checker | No |

Playwright also downloads its own copies of the two browsers to this Mac, outside the project.

**From the locked stack:** `react` and `react-dom` 19.3.1, `vite` 8.4.6, `typescript` 7.1.2, `tailwindcss` 4.3.5, and what connects them: `@vitejs/plugin-react` 6.4.0, `@tailwindcss/vite` 4.3.5, and the `@types` packages for React and Node.

## Data formats

**From the API:** exactly the events, sources and errors in the 006 plan. The page adds no fields.

**The page's own state,** made-up example:

```ts
{ step: "working", question: "How many days can I carry over?",
  claims: [{ text: "You can carry over up to 5 days.", chunk_ids: ["HR-01:5:1"], citations: [/* ... */] }] }
```

| Step | Also holds |
|---|---|
| `idle` | Nothing |
| `working` | The question and the claims so far |
| `finished` | The question and the API's `answer` event |
| `failed` | The question, the error's code and message, and when to try again, if known |

**Setting:** `VITE_API_URL`, the backend's address, read when the page is built. The default is `http://127.0.0.1:8000`. It is public, and never a secret.

**Citation names:** the title without "Policy" at the end, then "section 6" or "Appendix A", as in the mockups. "Superseded" is added for an old policy.

**Policy text:** a look at all 406 sections on 2026-12-28 found only headings, numbered paragraphs (`6.1` or `A.1`), bullets, tables and plain lines. `policy.tsx` handles these. Anything it doesn't recognize is shown as plain text, never dropped.

**Result file:** `<date>-<commit>-visits.json`, with the date, commit, settings, browser, cost, the 10 entries and the four measured metrics. The accessibility count is in the report. `spending.json` counts the paid runs.

## Choices and tradeoffs

| Choice | Alternatives | Why |
|---|---|---|
| Our own stream reader, about 30 lines | The browser's `EventSource`; a library | `EventSource` can't send a question in a POST request. A library adds a download for little work |
| Our own policy text formatter | A Markdown library | Five simple patterns. Smaller, and it never turns text into HTML |
| React's own state | A state or data library | One question at a time needs no more |
| The device's own font | Inter, as an extra file | Shows at once with no download. On a Mac or iPhone it looks close to the mockups. On Windows and Android the letters differ slightly |
| The browser's built-in dialog for the phone panel | Our own | Keyboard and screen reader behavior come with it |
| Retrieval view kept in the browser's history | Only a button | The browser's Back button returns to the answer instead of leaving the page. The address never has the question |
| A fake backend in Node for page tests | The Python backend with a fake OpenAI | It can be slow or broken on demand, and runs on GitHub, where `data/app/` doesn't exist. Python tests keep its replies in the real API's form |
| Tests of logic without a browser, everything visible in a real one | A simulated browser | Layout, focus and streaming are only real in a browser, and it saves three packages |
| Test in Chromium and WebKit | Chromium only | Streaming and phone layout are where Safari may differ |

## Speed

- The home view needs no reply from the backend.
- "Working on it" appears before the request is sent.
- The first request to `/api/health` also opens the connection to the backend, so the first question doesn't have to wait for that.
- Sections already opened are kept in memory until the page closes, so reopening one is immediate.
- The download size is checked in every test run, so it can't grow unnoticed.

## Risks

| Risk | How we find out early |
|---|---|
| The stream is held back or cut differently in a real browser, above all in Safari | T1 tests it in both browsers, before anything is designed. Pieces are also cut in the middle of a word and of a `£`-like character |
| The fake backend drifts away from the real one | Python tests compare its samples with the real API's fields, codes and texts, from T1 on |
| The formatter loses policy text | T2 checks every word of all 406 sections |
| The mockups' light gray text has too little contrast | The accessibility check runs in each task from T3. If a color fails, it is darkened slightly and shown to the user |
| A backend that falls asleep while the page is open makes the next question slow | The page shows the error and then "Waking up". The real behavior depends on the host, so 010 checks it |
| TypeScript 7 or Vite 8 is too new for another tool | T1 installs and builds everything first |

## Expected cost

An estimate, not a result: T9 under 1 cent. Everything else is free. The limit is $0.25 for the whole feature.

## Coverage

| Requirement | Tasks |
|---|---|
| R1 asking | T3 |
| R2 question length | T3 |
| R3 one at a time | T3, T4 |
| R4 claims as they arrive | T1, T4 |
| R5 three outcomes | T4 |
| R6 label and warning | T3, T4, T6, T7 |
| R7 citations open | T5 |
| R8 policy text | T2, T5 |
| R9 old policies | T4, T5, T6 |
| R10 how it was retrieved | T6 |
| R11 failures | T1, T5, T7 |
| R12 ready status | T3 |
| R13 phones and computers | T3-T7, T9 |
| R14 keyboard and screen reader | T3-T7 |
| R15 text never runs | T2, T7 |
| R16 private | T1, T7 |
| R17 not tied to a host | T1 |
| R18 real backend | T9 |
| R19 GitHub Actions | T8 |
| Metrics: clicks and download size | T3-T7 |
| Metrics: complete visits and added delay | T9 |
