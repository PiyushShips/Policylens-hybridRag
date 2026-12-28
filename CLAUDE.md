# PolicyLens

A portfolio RAG app that answers questions about HR and IT security policies, cites the exact section, and says "I don't know" when the documents don't cover the question.

## Read first

- `projectstackandspecs.md`: the locked plan (stack, documents, specs, targets). It wins if another file disagrees.
- `docs/constitution.md`: the principles every feature must follow.
- `specs/<feature>/`: `spec.md`, then `plan.md`, then `tasks.md` for the feature in progress.

## Status

`000-corpus` is complete (2026-12-20). `001-ingestion` is complete (2026-12-21), with results in `eval/results/001-ingestion/`. `002-test-set` is complete (2026-12-22): 150 questions frozen, now at version 1.1 (8 answers corrected 2026-12-23, see `eval/questions-changelog.md`), with results in `eval/results/002-test-set/`. `003-baseline` is complete (2026-12-23), with the "before" run in `eval/results/003-baseline/`. `004-hybrid` is complete (2026-12-23), with results in `eval/results/004-hybrid/`: hybrid showed no clear difference, so the user chose vector search alone. `005-answers` is complete (2026-12-23), with results in `eval/results/005-answers/report.md`: every target was met except correct answers (56 of 72 in Set 1 final, 14 of 25 in Set 2). The final questions have been answered, so nothing can be tuned on this test set any more. `009-complete-answers` is complete (2026-12-24), with results in `eval/results/009-complete-answers/report.md`. By the rule in its spec the 005 version stays in use (`docs/decisions/006-complete-answers.md`): 009 gave more complete answers, but missed correct refusals in Set 1. Its final questions have been answered, so they can't be used for tuning either. `006-api` is complete (2026-12-27), with laptop results in `eval/results/006-api/report.md`: 120 of 120 questions answered, 95% within 2.68 seconds, $0.26 per 1,000 questions and 297.9 MB at peak. It serves the 005 answers with new "I didn't find" lines, from Set 1 only. GitHub Actions runs the free tests on every push. `007-react-ui` is complete (2026-12-28), with laptop results in `eval/results/007-react-ui/report.md`: 10 of 10 real visits complete, 0 accessibility failures, at most 17.9 ms added by the page and an 80.7 KB first view. The user accepted the page. `010-deployment` is next, and has no spec yet. The host is undecided and is chosen there. The user wants the app to respond as fast as it can, so 010 must weigh hosts that don't sleep, and look at why the first question after a start is the slowest.

## Working rules

1. Don't write code without an approved spec and task. "Approved" means the file's status line says so, and only the user can approve.
2. Stop after each stage (spec, plan, each task) and wait for the user. An "ok" to an explanation is not approval to build.
3. If something needs to change, update the spec first, then the plan and tasks, then the code.
4. Use only the locked stack. To change it, bring evidence and ask first.
5. Never invent or estimate a result. Only numbers from saved files in `eval/results/` go in the README.
6. Never tune on Set 2 (GSA) or on the final part of Set 1.
7. Keep secrets in `.env`, which is never committed. Don't ask the user to paste keys into chat.
8. Commit or push only when the user asks.

## Stack

- **Frontend:** React, Vite, TypeScript, Tailwind
- **Backend:** Python, FastAPI
- **Pipeline:** LangChain (LCEL), `pymupdf4llm` for PDF parsing
- **Databases:** Chroma (baseline), Qdrant vector search, run inside the app with Qdrant Edge (final). Hybrid search was tested in 004 and isn't used
- **Models:** OpenAI `text-embedding-3-small`, `gpt-6-luna` for answers and as judge
- **Rerankers:** FlashRank (live only if it passes 008), Cohere `rerank-v5.0-fast` (test only, never live on a trial key)
- **Tests:** pytest, GitHub Actions, and for the page `vitest`, `@playwright/test` and `@axe-core/playwright` (test only)

**Not using:** Docling, Streamlit, Pinecone, LangGraph, Next.js.

## Commands

- `uv sync`: install everything (Python 3.13)
- `uv run pytest`: run all tests
- `uv run python scripts/corpus/fetch_gsa.py`: download any GSA PDFs that are missing
- `uv run python scripts/corpus/render.py`: rebuild the synthetic policy PDFs from their sources
- `uv run python -m policylens.ingestion`: turn all 50 PDFs into chunk files in `data/chunks/`, with reports in `eval/results/001-ingestion/`
- `uv run python -m scripts.ingestion.check_rules`: check the 323 fact sheet rules against the chunks and add the result to the Set 1 report. Run it after every ingestion run, which rewrites that report
- `uv run python -m scripts.testset.check`: check `eval/questions.jsonl` against the chunks and save `eval/results/002-test-set/report.json`. Rerun it after every ingestion run, since it compares the questions with the chunk files. The test set is frozen: to change `eval/questions.jsonl`, raise `version` on every question and add an entry to `eval/questions-changelog.md`, or the check fails
- `uv run python -m scripts.testset.split`: fill in the tuning/final `part` of every question in `eval/questions.jsonl`. Run once; running it again changes nothing and reports "No change"
- `uv run --env-file .env python -m policylens.search.build`: embed any new or changed chunks and questions, including the 009 ones, with OpenAI (a paid call), rebuild the Chroma index in `data/chroma/`, and check it against an exact calculation. Text already saved in `data/embeddings/` costs nothing. Shows no scores
- `uv run --env-file .env python -m scripts.eval.run baseline --reason "..."`: run and score all 150 questions with the baseline search, and save a new file in `eval/results/003-baseline/`. Refuses uncommitted code. Follow `/run-eval`
- `uv run python -m policylens.search.build_hybrid`: rebuild the Qdrant Edge index in `data/qdrant/` from the saved vectors, and check that it is complete, exact and repeatable. Free, with no key or network. Run it after any change to the chunks, once `policylens.search.build` has embedded them. Shows no scores
- `uv run python -m scripts.eval.run qdrant-vector --reason "..."` and the same with `hybrid`: run and score all 150 questions with Qdrant Edge, by meaning only or with keywords too, and save a new file in `eval/results/004-hybrid/`. Free, with no key. Follow `/run-eval`
- `uv run python -m scripts.eval.compare <before file> <after file>`: compare two saved runs, with a verdict and every question that moved, and save it next to the after file
- `uv run python -m scripts.eval.readme`: rewrite the results table in `README.md` from the saved result files. Free. Follow `/update-results`, and never edit the table by hand
- `uv run --env-file .env python -m scripts.answers.probe --reason "..."`: try the real answer model on 12 made-up cases, 6 of them attacks, and save every reply in `eval/results/005-answers/`. **Paid,** about a tenth of a cent a run. Every paid run in 005 is added to `spending.json` there, which stops at $1 a run and $3 in total
- `uv run --env-file .env python -m scripts.answers.judge --test --reason "..."`: test the judge on 12 made-up answers with known faults. It must get at least 11 right before it judges anything real. **Paid,** about a quarter of a cent a run. Rerun it if the judge's instructions or model change
- `uv run --env-file .env python -m scripts.answers.run tuning --reason "..."`: answer the 35 tuning questions and save every answer. Refuses uncommitted code. **Paid,** about a cent a run. At most 6 runs, and none once final answers exist. Follow `/run-eval`
- `uv run --env-file .env python -m scripts.answers.run final --reason "..."`: answer the 115 final questions with the settings in `settings.py`. **Paid,** about 3 cents. At most 2 runs, and both were used on 2026-12-23
- `uv run python -m scripts.answers.grade sheet <answers file>`, then `save <downloaded file>`: make the hand-grading page in `data/grading/`, and save the grades. Final answers can be judged only after that
- `uv run --env-file .env python -m scripts.answers.judge <answers file> --reason "..."`: judge a saved answers file and save the scores next to it. **Paid,** about a cent for 35 questions. Add `--corrected-answers` to judge a tuning run again after expected answers were corrected
- `uv run python -m scripts.answers.grade pick`: pick the 36 final questions for hand grading. Done once in 005 T5, and refused once final answers exist
- `uv run python -m scripts.complete.questions`: check the 80 questions of 009 and the points for the 30 old tuning ones in `eval/complete/` against the chunks, 1.1 and the review record, and save `eval/results/009-complete-answers/questions-report.json`. Free. Frozen at version 2.0 on 2026-12-24: to change either file, raise `version` on every line of both, add an entry to `eval/complete/changelog.md`, and have the user review the change, or the check fails. `--part tuning` checks only the tuning questions
- `uv run --env-file .env python -m scripts.complete.judge --test --reason "..."`: test the 009 judge on 16 made-up answers, twice. It must get at least 15 right, catch every kind of fault, and repeat at least 15 verdicts. **Paid,** about a cent a run. Each version of the judge can be tested once, and at most 3 versions in total. Every paid run in 009 is added to `eval/results/009-complete-answers/spending.json`, with the same limits as 005
- `uv run --env-file .env python -m scripts.complete.probe --repeat 5 --reason "..."`: try the 009 answers on 20 made-up cases, the 12 from 005 and 8 new ones, 5 times each, and save every reply. A case passes only if every try does. Add `--old` to run the 005 version for comparison. **Paid,** about 1.5 cents with 5 tries. Rerun it if the 009 instructions change
- `uv run python -m scripts.complete.grade pick`: pick the 30 final questions of 009 for hand grading. Free. Done once in 009 T7, and refused once final answers exist
- `uv run --env-file .env python -m scripts.complete.run tuning --version 009 --sections 16 --reason "..."`: answer the 55 tuning questions of 009. Refuses uncommitted code. **Paid,** about 3 cents. 5 of at most 6 rounds were used, and none can be run now that final answers exist. Follow `/run-eval`
- `uv run --env-file .env python -m scripts.complete.run final --version 009 --reason "..."`: answer the 60 final questions of 009, with `005` or `009`. **Paid,** 2 to 5 cents. At most 2 runs of each version, and all 4 were used on 2026-12-24
- `uv run --env-file .env python -m scripts.complete.judge <answers file> --reason "..."`: judge a saved 009 answers file and save the scores next to it. **Paid,** about 3 cents. Final answers can be judged only after the user's grades are saved
- `uv run python -m scripts.complete.score winner`: pick the best 009 tuning round by the plan's rule, and save the choice. Free
- `uv run python -m scripts.complete.grade sheet`, then `save <downloaded file>`: make the page for grading 30 final answers in `data/grading/`, and save the grades. Free. Done once in 009 T9
- `uv run python -m scripts.complete.grade agreement`: compare the user's 009 grades with the judge, and save the result. Free
- `uv run python -m scripts.complete.score compare <005 answers file> <009 answers file>`: compare the first final runs, and say which version the spec's rule picks. `repeat <first> <second>` compares two runs of one version. Free. Each result is saved once
- `uv run python -m policylens.api.package`: make `data/app/`, the only folder the live app reads, with the Set 1 chunks, vectors and index and nothing from Set 2. Free. Rerun it after any change to the chunks, once `policylens.search.build` has embedded them
- `uv run python -m scripts.api.memory --reason "..."`: measure the peak memory of a bare web server with the pipeline and the Set 1 index, over 20 questions with made-up replies, and save it in `eval/results/006-api/`. Free. Refuses uncommitted code
- `uv run --env-file .env python -m scripts.api.trial --reason "..."`: compare the sections found with live and saved question vectors for the 35 tuning questions, then stream 5 real answers, and save the result in `eval/results/006-api/`. Nothing is scored. Refuses uncommitted code. **Paid,** about a tenth of a cent. Every paid run in 006 is added to `spending.json` there, which stops at $1 in total
- `uv run --env-file .env python -m policylens.api`: start the backend on `http://127.0.0.1:8000`, reading `data/app/`. Starting it is free. **Each question asked is paid,** about 0.03 cents, up to the app's own limit of $0.25 a day, and isn't added to `spending.json`. The counts start again when it restarts. Without `--env-file .env` it starts with no key, and every question gives an error
- `uv run --env-file .env python -m scripts.api.measure --reason "..."`: start the real backend, send it all 120 Set 1 questions one at a time, and save its speed, cost, failures and peak memory in `eval/results/006-api/`. No answer is saved or scored. Refuses uncommitted code. **Paid,** about 3 cents. The first complete run, on 2026-12-27, is the reported one
- `cd frontend && npm ci`: install the page's tools from the lock file. The browser tests also need `npx playwright install chromium webkit` once, which downloads two browsers outside the project
- `cd frontend && npm run dev`: show the page on `http://localhost:5173`, using the backend on `http://127.0.0.1:8000`. Free, but each question asked is paid if that backend has a key
- `cd frontend && npm run build`: check the types and build the page into `frontend/dist/`. Set `VITE_API_URL` to use another backend address. It is public, so never put a secret in it
- `cd frontend && npm test`: test the page's logic and the display of policy text, with no browser. Free. The check of all 406 sections is skipped if `data/app/` is missing
- `cd frontend && npm run test:browser`: test the page in Chromium and WebKit with a made-up backend. One test starts the real backend with no key, and is skipped if `data/app/` is missing. Free. Pictures of every view are saved in `frontend/build/screens/`. If `samples.json` or `lengths.json` in `frontend/tests/` changes, also run `uv run pytest tests/ui`, which compares them with the real API
- `uv run --env-file .env python -m scripts.ui.visit --reason "..."`: run the browser tests, then ask 10 questions through the page in a real browser with the real backend, and save the result and pictures in `eval/results/007-react-ui/`. Checks the page, and scores nothing. Refuses uncommitted code. **Paid,** about a quarter of a cent. Every paid run in 007 is added to `spending.json` there, which stops at $0.25 in total. The first run, on 2026-12-28, is the reported one

Add each new command here once it exists and has been run successfully.

## Skills

- `/write-spec <feature>`: draft a spec, then stop for approval
- `/plan-feature <feature>`: turn an approved spec into a plan and tasks, then stop for approval
- `/build-task <feature> <task>`: build one approved task, run its tests, then stop
- `/run-eval <search and reason>`: run one search on the frozen test set, save the result, compare it with earlier runs, then stop
- `/update-results`: update the README results table using only saved result files, check the text around it, then stop
