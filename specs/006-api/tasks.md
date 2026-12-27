# 006-api: tasks

**Status:** Approved 2026-12-27
**Plan:** `plan.md`

Build in order. Stop after each task. **Paid** marks tasks that call OpenAI.

- [x] **T1. The app folder and the first memory test**
  - **Do:** add `fastapi` and `uvicorn`. Write `settings.py`, `package.py`, and `memory.py`, which starts a bare web server with the pipeline and the Set 1 index and answers 20 questions with made-up replies. The user commits before the saved run.
  - **Covers:** R1, R2, R9, R15, R16
  - **Test:** `data/app/` holds 406 chunks, all from Set 1, and no Set 2 chunk, vector or index. Its files match the checksums. The app loads it with every other data folder out of reach. Settings change with no code change. The memory file is saved from committed code with no missing field, and the peak is 450 MB or less. If it's higher, stop and ask the user.

- [x] **T2. Answers one claim at a time, with a fake OpenAI (riskiest)**
  - **Do:** write `stream.py`, move the OpenAI call's settings into one shared function in `model.py`, and add `API_WORDING`.
  - **Covers:** R3, R4, R5, R7, R16
  - **Test:** with a slow made-up reply, the first claim arrives before the reply ends. A claim with a made-up section is never sent. A section number cut in half, such as 1 of 12, is never used. A reply that breaks off, is cut short or is declined gives "discard" if claims were shown, then a retry, then an error. The claims left equal the finished answer's. The request equals 005's except for `stream`. Both new lines appear exactly, and the old ones never do. All 005 and 009 tests still pass.

- [x] **T3. First real check (paid)**
  - **Do:** write `trial.py`. Get live vectors for the 35 Set 1 tuning questions and compare the sections found. Then stream answers to 5 of them. The user commits before the run.
  - **Covers:** R3, R4, R15, R16
  - **Test:** all 35 questions find the same 8 sections in the same order as with saved vectors. If not, stop and show the user the differences. All 5 answers finish, their streamed claims equal the finished answer's, and the time to the first claim is saved. The spending stop works in a test with a fake OpenAI. The cost is in `spending.json`, and no file holds the key.

- [ ] **T4. Usage limits**
  - **Do:** write `usage.py`: the five limits in R12, and the store that keeps the counts.
  - **Covers:** R2, R12, R16
  - **Test:** with a made-up clock, each limit accepts the last allowed request and refuses the next, naming the limit and when to try again. Counts start again at the right time. Failed and repeated calls count towards the cost. The limits hold with many requests at once. A place is freed after an error. Every test also passes with a second, different store.

- [ ] **T5. Ask a question through the API**
  - **Do:** write `service.py`, `app.py` and `__main__.py` with `POST /api/ask`, using a fake OpenAI in the tests.
  - **Covers:** R2, R4, R5, R6, R7, R11, R12, R13, R16
  - **Test:** answered, partly answered and not covered each end with one `answer` event that has every field, the 8 sections with scores, the label and the warning. A timeout, an OpenAI error, an unreadable reply and a failed search each end with one `error` event within the limit, tested with a short limit. No error shows a key, path or code. Each refusal in the plan happens with no OpenAI call. A visitor can't get past the limit with a made-up address header. A visitor who leaves early still has their cost counted and their place freed. A made-up question and address appear in no log or file.

- [ ] **T6. Sources and health**
  - **Do:** add `GET /api/sources/{chunk_id}` and `GET /api/health`.
  - **Covers:** R8, R9, R10, R16
  - **Test:** all 406 chunks equal the chunk file. An unknown ID and a Set 2 ID give 404. Health is "ready" with a good index, and "not ready" with a missing, damaged or mismatched one, without stopping the app. Neither address calls OpenAI or counts towards a limit. In the real app, started with one command, health is ready and a source opens.

- [ ] **T7. GitHub Actions**
  - **Do:** write `tests.yml`, which installs from the lock file and runs all tests on every push, with no key, and lists skipped tests with their reasons. The user pushes.
  - **Covers:** R17
  - **Test:** the run on GitHub passes and lists every skipped test. A test broken on purpose, on a separate branch that the user pushes, makes the run fail. The branch isn't merged.

- [ ] **T8. Measure and report (paid)**
  - **Do:** write `measure.py`. It starts the real backend with raised visitor limits, sends all 120 Set 1 questions one at a time, and records the backend's peak memory. Test it with a fake OpenAI first. The user commits before the run. Then write `report.md` and update `CLAUDE.md`.
  - **Covers:** R1, R14, R15, R16
  - **Test:** the file has 120 entries with no missing field, is labeled as a laptop result, and holds no answer scores. p95, median, cost and failures match a separate recalculation. Peak memory is 450 MB or less. The report shows each metric next to its target and explains any miss. All tests pass with the network blocked. The user reviews the results.
