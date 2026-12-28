# PolicyLens: final stack and specs

Final draft, locked 2026-12-19. This is the single source of truth and replaces `STACK.md` and `PROJECT_PLAN.md`.

**Project:** PolicyLens, a portfolio app that answers questions about HR and IT security policies, with section-level citations, and says "I don't know" when the documents don't cover the question.

**Status:** planning only. No code, specs, skills or policy documents have been created yet.

---

# Part 1: Tech stack

## 1.1 Locked stack

| Layer | Tool |
|---|---|
| Frontend | React, Vite, TypeScript, Tailwind |
| Backend | Python, FastAPI |
| RAG pipeline | LangChain (LCEL) |
| PDF parsing | PyMuPDF, through `pymupdf4llm` |
| Embeddings | OpenAI `text-embedding-3-small` |
| Baseline database | Chroma (vector search only) |
| Final database | Qdrant, vector search only, run inside the backend with Qdrant Edge (changed on 2026-12-23: Edge instead of Qdrant Cloud, and no hybrid search, because 004 showed no clear gain; see `docs/decisions/004-search-for-answers.md`) |
| Reranker, live candidate | FlashRank, smallest model; goes live only if it passes the checks in 008 |
| Reranker, test only | Cohere `rerank-v5.0-fast`, free trial key |
| Answer model | OpenAI `gpt-6-luna` |
| Evaluation | pytest, own test questions, `gpt-6-luna` as judge (changed from `gpt-6.1-terra` on 2026-12-23 to cut cost; see `specs/005-answers/spec.md`, decision 6) |
| Version control and tests | GitHub, GitHub Actions |
| Page tests, test only | `vitest`, `@playwright/test` and `@axe-core/playwright` (added 2026-12-28) |
| Development | Claude Code, spec-driven, plain Markdown specs |

**Deferred to their own specs:** tracing (Langfuse Hobby).

**Docker:** not needed for now. Decided with the host in 010-deployment.

**Not using:** Docling, Streamlit, Pinecone, LangGraph, Next.js.

## 1.2 Architecture

```text
Index:    policy PDFs -> pymupdf4llm -> section chunks -> embeddings -> Qdrant
                                                       -> embeddings -> Chroma (baseline only)
Answer:   React <-> FastAPI <-> LangChain <-> Qdrant, then OpenAI -> cited answer, streamed
          (FlashRank sits between Qdrant and OpenAI only if it passes 008)
Measure:  test questions -> eval runner -> same LangChain pipeline -> saved results -> README
```

## 1.3 Free hosting setup

**The backend host is undecided** (changed 2026-12-27: the user chose to build first and pick the host in 010-deployment). Render Free, AWS (the user already has an account) and any other option are compared there. The Render details below are kept for that comparison.

Limits checked 2026-12-19. Recheck before deploying.

| Part | Service | Main limit |
|---|---|---|
| Frontend | Vercel Hobby | 100 GB a month, non-commercial use only |
| Backend | Undecided; first candidate Render Free | 512 MB RAM, 0.1 CPU; sleeps after 15 idle minutes, about 1 minute to wake; files not kept |
| Final database | Qdrant Edge, inside the backend | No account, card or server. Shares the backend's 512 MB. In beta. Replaced Qdrant Cloud Free on 2026-12-23, which now requires a credit card |
| Baseline database | Chroma on the laptop | Not deployed |
| Tests | GitHub Actions, public repo | Free standard runners |
| Test-only reranker | Cohere trial key | 1,000 calls a month, 10 rerank calls a minute; Cohere may use the inputs and outputs |
| Models | OpenAI, paid | Estimated $10-20 for the whole project |

**Accepted tradeoffs** (2, 3 and 5 are written for Render; review them once the host is chosen)

1. The live app uses vector search alone unless FlashRank passes the checks in 008. Cohere is never used live on a trial key: its terms don't permit production use.
2. Slow first visit when the backend is asleep: show a "waking up" message and put a demo video in the README. Report wake-up time separately from p95 latency.
3. Usage limits may reset when Render restarts, so use prepaid OpenAI credit with auto-recharge off.
4. Keep a script that rebuilds the index. The weekly search test is no longer needed, because Qdrant Edge is never suspended (changed 2026-12-23).
5. Parse PDFs and build the index on the laptop, never on Render.

**Main risk:** the backend may not fit in 512 MB. It now holds the search index too: a small test program peaked at 214 MB with 766 made-up chunks. 006-api checks memory early on the laptop, with a limit of 450 MB, and 010-deployment checks it on the server (changed 2026-12-27). A Mac and a Linux server can differ, so the laptop result is only an early warning. AWS Lambda would add Docker and a small database for usage limits.

## 1.4 Documents

About 50 documents and 560 pages in total. The two sets are indexed, tested and reported separately.

### Set 1: fictional company (40 documents, about 120 pages; changed from 240 on 2026-12-20)

Used in the live demo. The policies say "the Company" and never name one.

- **HR (18):** annual leave, sick leave, parental leave, remote work, working abroad, hours and overtime, code of conduct, anti-harassment, discipline, grievances, performance reviews, pay and bonuses, expenses and travel, training, recruitment and referrals, probation and onboarding, outside work, leaving the company
- **IT security (17):** information security, acceptable use, passwords and MFA, access control, VPN and remote access, personal devices, company laptops, data classification, data retention, encryption, incident reporting, email and phishing, software installation, cloud services, AI tools, vendor security, backup and recovery
- **Superseded versions (5):** annual leave, remote work, expenses, passwords, personal devices

### Set 2: real GSA documents (10 documents, 443 pages)

Real-world check. Never used for tuning. Links and page counts checked 2026-12-19.

| Type | Document | Pages |
|---|---|---|
| HR | [Telework, 6040.1A](https://www.gsa.gov/directives-library/gsa-telework-policy) | 23 |
| HR | [Time and Leave, 6010.1F](https://www.gsa.gov/directives-library/time-and-leave-administration-policy-2) | 147 |
| HR | [Maintaining Discipline, 9751.1B](https://www.gsa.gov/directives-library/maintaining-discipline-2) | 25 |
| HR | [Grievance Procedures, 9771.1B](https://www.gsa.gov/directives-library/gsa-administrative-grievance-procedures) | 20 |
| HR | [Performance Appraisal, 9430.2C](https://www.gsa.gov/directives-library/gsa-associate-employee-performance-plan-and-appraisal-system-1) | 54 |
| IT | [IT Rules of Behavior, 2104.1C](https://www.gsa.gov/directives-library/gsa-information-technology-it-general-rules-of-behavior-4) | 9 |
| IT | [IT Security Policy, 2100.1R](https://www.gsa.gov/directives-library/gsa-information-technology-it-security-policy-16) | 74 |
| IT | [Access Control, Rev 8](https://origin-www.gsa.gov/system/files/Access-Control-%28AC%29-%5BCIO-IT-Security-01-07-Rev-8%5D.pdf) | 52 |
| IT | [Identification and Authentication, Rev 8](https://www.gsa.gov/system/files/Identification-and-Authentication-%28IA%29-%5BCIO-IT-Security-01-01-Rev-8%5D.pdf) | 34 |
| IT, superseded | [IT Rules of Behavior, 2104.1B (2019)](https://www.gsa.gov/cdnstatic/IT_General_Rules_of_Behavior_CIO_21041B_CHGE_1_04-02-2019.pdf) | 5 |

GSA can replace a file without changing its link, so save our own copies with the download date and a checksum.

### Document rules

1. Write Set 1 from scratch. Don't copy or lightly reword private companies' policies, SANS templates or paid standards.
2. Never use internal documents from an employer, client or college.
3. Refer to the employer only as "the Company", and use invented names for any people, products or places of work.
4. Label the demo: "Synthetic policies for a fictional company. Not real HR, legal or security advice."
5. Credit GSA with links, don't use its logo or imply endorsement, and check each PDF for third-party material before republishing it.
6. Always describe Set 1 as synthetic, including on the resume.

---

# Part 2: Spec-driven development

## 2.1 The loop

```text
/write-spec -> user approves -> /plan-feature -> user approves
-> /build-task (repeat) -> /run-eval (from 003 onward) -> commit
```

Each feature has three files: `spec.md` (what and how we check it), `plan.md` (how) and `tasks.md` (small steps, each with a test).

## 2.2 Project structure

```text
CLAUDE.md                  # short: stack, commands, rules
docs/
  constitution.md          # principles that always apply
  decisions/               # why Qdrant, why PyMuPDF, etc.
specs/
  000-corpus/  001-ingestion/  002-test-set/  003-baseline/
  004-hybrid/  005-answers/    006-api/       007-react-ui/
  008-reranker/  009-complete-answers/          010-deployment/
.claude/skills/            # the five skills in 2.4
data/
  synthetic/               # Set 1
  gsa/                     # Set 2, with sources and download dates
eval/
  questions.jsonl
  results/                 # one file per run
```

## 2.3 Specs

Built in number order, except 008 and 009. The quality comparison in 008 runs after 004, and its server checks run during 010 (changed 2026-12-27, from 006). 009 is built before 006 (added 2026-12-23, because 005 missed its target for correct answers). 010 is built after 007 (added 2026-12-27).

| Spec | What it must do | Done when |
|---|---|---|
| 000-corpus | Company profile, fact sheet of key rules, 40 policies exported to PDF; GSA copies saved | Policies match the fact sheet; every planted conflict and gap is listed; sources and dates recorded |
| 001-ingestion | Turn PDFs into section chunks with title, section number, page, effective date and status (current or superseded) | Every chunk has all fields or "unknown"; 5 documents hand-checked, at least 2 from GSA |
| 002-test-set | About 120 questions on Set 1 and 30 on Set 2, with correct section and answer, including 20-30 unanswerable | Every question reviewed by hand; Set 1 split into tuning (about 30%) and final |
| 003-baseline | Chroma vector search, plus the eval script | Recall@5 and MRR saved as "before" for both sets |
| 004-hybrid | Qdrant vector + BM25, same chunks, embeddings and questions | "After" results saved and compared, better or not |
| 005-answers | Cited answers, and "I don't know" when not covered | Faithfulness, citation, refusal and cost results saved and compared with the targets |
| 006-api | Streaming chat, source lookup, health check, usage limits | Memory on the laptop is 450 MB or less (checked early); API tests pass; latency and cost on the laptop logged over 100+ requests |
| 007-react-ui | A page for asking one question at a time (changed 2026-12-28 from "Chat"), clickable citations, "How it was retrieved" view | A visitor can ask a question and open its source |
| 008-reranker | Compare vector search alone, with FlashRank and with Cohere on the same questions | Quality and added delay saved for all three; go-live decision recorded with evidence |
| 009-complete-answers | Answers that include everything the person needs, and never suggest there is no rule when one wasn't found | Before and after saved on the same new questions and compared with the targets; which version the app uses is recorded with evidence |
| 010-deployment | Choose the host, put the app online | Host choice recorded with evidence; memory fits the host; no Set 2 files online; p95 latency and cost logged over 100+ requests to the deployed app; wake-up time reported separately, if the host sleeps |

**FlashRank goes live only if all three are true:**

1. It clearly improves Recall@5 or MRR over vector search alone. Set the exact margin in the 008 spec before running the comparison.
2. The app stays within the chosen host's memory limit (512 MB on Render Free).
3. p95 latency stays under 4 seconds.

If it goes live, rerun the 005 answer tests with it on. Otherwise vector search alone stays live. If FlashRank is live and fails or times out, the app falls back to the vector search results.

**README comparison table:** Chroma, Qdrant vector search, Qdrant hybrid, vector search + FlashRank, vector search + Cohere, with Recall@5, MRR, added delay and which version is live.

**Corpus design (000):** vary length (2-25 pages), style and layout; include tables, appendices and cross-references; add exceptions by role or country; overlap related policies; add headers, footers and page numbers.

## 2.4 Skills

Stored as `.claude/skills/<name>/SKILL.md`.

| Skill | What it does and enforces | Create |
|---|---|---|
| `/write-spec` | Drafts a spec; every requirement has a check; includes a metric and what's out of scope; no code; stops for approval | Before 000 |
| `/plan-feature` | Turns an approved spec into a plan and small tasks, each with a test; locked stack only; stops for approval | Before 000 |
| `/build-task` | Builds one task, runs its tests, shows the results, stops | During 001 |
| `/run-eval` | Same questions each time; never edits questions to raise a score; saves and compares every run | During 003 |
| `/update-results` | Updates the README table using only saved result files | After 004 |

## 2.5 Metrics and targets

Targets, not results. Adjust after the baseline, with a written reason. Report Set 1 and Set 2 separately.

| Metric | How it's measured | Target |
|---|---|---|
| Recall@5 | Answerable questions whose correct section is in the top 5 | 85-90%+ |
| MRR | Average of 1/rank of the correct section | 0.75+ |
| Faithfulness | Judge checks claims against the retrieved text; 30-40 answers also graded by hand | 90%+ |
| Citation accuracy | Citations that point to a section supporting the claim | 90%+ |
| Correct refusals | Unanswerable questions declined; wrong refusals also tracked | 85%+ |
| p95 latency | Measured on the deployed app | Under 4 seconds |
| Cost per 1,000 questions | Logged tokens x price | About $1 (estimate) |

## 2.6 Rules

1. No code without an approved spec and task.
2. Change the spec first, then the plan and tasks, then the code.
3. A feature isn't done until its result is saved, even if it is disappointing.
4. Each result file records the date, git commit, settings and test set version.
5. If documents, chunking or questions change, rerun the baseline, vector search in Qdrant and hybrid.
6. Never tune on Set 2 or on the final part of Set 1.
7. Write or rewrite the final questions by hand, without copying policy wording.
8. Only measured numbers go in the README or resume. Headline numbers come from the live version; anything else is labeled as an experiment.
9. GitHub Actions runs the tests and fails if quality drops below the set level.

Specs and skills can be added or changed at any time. Commit each change with a short reason.

---

# Part 3: Still open

- Project folder: the user will create it in VS Code
- GitHub repository: to be created when building starts (planned for 2026-12-20)
- App logo: later

# Next step

On the user's go-ahead, draft for review: `CLAUDE.md`, `docs/constitution.md`, the `/write-spec` and `/plan-feature` skills, and `specs/000-corpus/spec.md`. No app code.
