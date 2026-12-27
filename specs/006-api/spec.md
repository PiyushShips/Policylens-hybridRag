# 006-api: the backend that answers questions

**Status:** Approved 2026-12-27 (Change 1 approved 2026-12-27). Complete 2026-12-27
**Depends on:** 001-ingestion, 004-hybrid, 005-answers and 009-complete-answers (all complete)
**Used by:** 007-react-ui, 008-reranker, 010-deployment

## Goal

Put the finished answer pipeline behind a web API, so that a web page can ask a question, show the answer as it arrives, and open the section behind each citation. Limit how much visitors can spend, and keep memory low enough that the choice of host stays open. This feature is built and measured on the laptop. Choosing a host and going online come later, in 010-deployment.

## Inputs and outputs

**Inputs**

- The 005 answers: same instructions, 8 sections and reasoning setting. Only the lines our code writes when something isn't found are new (Change 1). The 009 spec expected 006 to serve its version, but its results decided otherwise (`docs/decisions/006-complete-answers.md`)
- Vector search in Qdrant Edge, unchanged (`docs/decisions/004-search-for-answers.md`)
- The Set 1 chunks and index, built on the laptop
- OpenAI `gpt-6-luna` for answers, and `text-embedding-3-small` for each new question. Both are paid

**Outputs**

| Output | Contents |
|---|---|
| Ask a question | Takes a question. Streams the answer, its citations and the sections used |
| Look up a source | Takes a section's ID. Returns its text and details |
| Health check | Says whether the app is ready |
| The running backend | Started on the laptop with one command |
| Result files in `eval/results/006-api/` | Memory, speed, cost and failures, labeled as laptop results |

## What we know

- **The host isn't chosen yet.** The user asked on 2026-12-27 to build first and decide at deployment. Render Free is in the plan, with AWS Lambda as its backup, and the user already has an AWS account.
- **Memory affects that choice.** Render Free allows 512 MB. A small test program peaked at 214 MB, without the web server or the answer pipeline.
- **The 4-second target is at risk.** On the laptop, 95% of Set 1 answers took 3.03 seconds or less in the reported run and 2.74 in the second. Those runs used saved question vectors. The live app must also get a vector for each new question from OpenAI, and a small server may be slower than the laptop.
- **The chunks and index aren't in the repository.** Both are ignored by git, because Set 2 holds text from 2 GSA PDFs that aren't cleared for publishing. Set 1 has no such limit.
- **005 has a known weakness.** In the first final run of 009, it wrongly suggested that no rule exists for 8 of 40 Set 1 questions and 8 of 20 in Set 2.

## Requirements

### Keeping the host open

**R1. Memory stays low enough for a small server.** It is measured early, with the web server, the pipeline and the Set 1 index loaded, before the rest is built. It is measured again on the finished backend.
Check: peak memory on the laptop is 450 MB or less (proposed) while answering 20 questions in the first test, and during all of R14. If the first test fails, the work stops and the user decides what to do. A Mac and a Linux server can use different amounts, so this is an early warning and not proof that it fits.

**R2. The backend isn't tied to one host.** The key, the approved web addresses, the port, the data folder and the usage limits come from settings outside the code. The usage counts are kept behind one replaceable part, because a host that runs several copies of the app would need a shared database for them.
Check: tests start the backend with different settings and no code change. A test replaces the usage store with another one, and every limit in R12 still works. No code names a hosting company.

### Answers

**R3. The API gives the answers that were measured.** The model, instructions, number of sections and reasoning setting are those of the 005 version. Only two lines, which our code writes and the model never sees, are different:

| When | Text |
|---|---|
| Nothing was found | "I don't know. I didn't find an answer in the policy documents." |
| Part of the answer is missing | "I didn't find this part: {missing}. The policies may still have a rule about it." |

Check: a test compares each setting, and the full messages sent to the model, with the 005 pipeline for the same question. They are identical. Tests show both new lines exactly, and that the old ones never appear in an API reply.

**R4. The answer is streamed one claim at a time, and only checked claims are sent.** A claim is sent once it is complete and all its citations match sections the model was given. This keeps the 005 rule that a made-up citation never reaches the user.
Check: a test with a slow made-up reply shows the first claim arriving before the reply ends. A test with a made-up citation shows that its claim is never sent.

**R5. Every stream has a clear ending.** It ends with either the finished answer or an error. The finished answer has every field from 005: outcome, claims, citations, what is missing, sections used and usage. If a reply fails after some claims were sent, the app says to discard them before it tries again or gives an error.
Check: tests cover answered, partly answered, not covered, and a failure before and after the first claim. In each, the claims left at the end equal the finished answer's claims, or there are none after an error.

**R6. The "How it was retrieved" view has what it needs.**
Check: every finished answer lists the sections given to the model, in order, each with its search score, title, section, page and status.

**R7. A failure is never shown as "I don't know".** The visitor gets an answer or an error within 30 seconds (proposed). Errors say in plain words what to do next, and don't reveal internal details.
Check: tests for a timeout, an OpenAI error, an unreadable reply and a failed search each give an error within the limit, with no key, file path or code details.

### Sources and health

**R8. Every citation can be opened.** A lookup returns the section's text, title, section, heading, pages, effective date and status.
Check: all 406 Set 1 chunks can be looked up, and each result equals the chunk file. An unknown ID gives "not found".

**R9. The API serves only Set 1, and doesn't need Set 2 to run.**
Check: the backend starts and answers with no Set 2 files present. Looking up a Set 2 ID gives "not found".

**R10. The health check tells the truth and costs nothing.** It says "ready" only when the index is open and matches the chunks.
Check: tests show "ready" with a good index and "not ready" with a missing or damaged one. It makes no OpenAI call and doesn't count towards the usage limits.

**R11. The API supplies the required label and a warning.** The label is: "Synthetic policies for a fictional company. Not real HR, legal or security advice." The warning is: "This answer may leave out a rule or exception. Check the policy before you act."
Check: every finished answer includes both exact texts, kept apart from the answer itself.

### Limits and safety

**R12. Usage is limited in the backend.** All numbers are proposed:

| Limit | Value |
|---|---|
| Questions per visitor | 5 a minute and 30 a day |
| Questions from everyone | 300 a day |
| OpenAI cost | $0.25 a day |
| Question length | 500 characters |
| Answers being written at once | 3 |

Check: a test for each limit shows that the next request is refused before any OpenAI call, with a message saying which limit was reached and when to try again, where that applies. Failed and repeated calls count towards the cost.

**R13. Secrets and visitors are protected.** The key stays in the backend. Browsers can call the API only from the approved web addresses. Question text and visitors' addresses are never written to logs or files.
Check: tests find no key in any reply or log, a page from another address is refused, and neither a made-up question nor its sender's address appears in the logs.

### Measuring

**R14. Speed and cost are measured on the laptop.** All 120 Set 1 questions are sent to the running backend once, one at a time. Question vectors come from OpenAI, as they will online, and not from the saved file. The questions are used only as realistic traffic: the answers aren't scored and nothing is tuned on them. The visitor limits are raised for this run, and the saved file says so.
Check: the file has 120 entries, each with the time to the first claim, time to the finished answer, tokens, cost and outcome or error. It is labeled as a laptop result.

**R15. Results can be traced, and testing costs are limited.** Results come from committed code and record the date, commit, settings, prices, and chunk and index checksums. Paid runs stop at $1 in total for this feature (proposed).
Check: no field is missing, there are no uncommitted changes, and a test shows the spending stop. Every paid test run is in a saved total.

**R16. All tests pass with no key and no network.**
Check: the full suite, old tests included, passes with the network blocked.

**R17. GitHub Actions runs the free tests on every push.** It uses no key and makes no paid call. A test that needs files kept out of the repository is skipped by name, never silently.
Check: a run on GitHub passes and lists any skipped tests with the reason. A test broken on purpose makes a run fail.

## Metrics

| Metric | How it's measured | Target |
|---|---|---|
| Peak memory | On the laptop, during R14 | 450 MB or less (proposed) |
| p95 latency | R14, from sending the question to the finished answer | Reported only. The plan's target of under 4 seconds applies to the deployed app |
| Time to the first claim | R14, median and p95 | Reported only |
| Cost per 1,000 questions | R14, tokens x price, including question vectors | About $1 |
| Failed requests | R14, requests that end in an error | At most 1 of 120 (proposed) |

**Estimate, not a result:** R14 should cost about $0.03, from the 005 cost of $0.252 per 1,000 Set 1 questions.

Memory is a condition: the feature isn't done if R1 fails. A missed target for cost or failures is reported with its likely cause, and the feature can still be done.

## Out of scope

- Choosing a host, going online, and measuring memory, p95 latency and wake-up time there (010-deployment). That spec also checks that an index built on a Mac opens on the server, and that no Set 2 files are uploaded
- The web page, clickable citations and the "waking up" message (007-react-ui)
- Rerankers (008-reranker), including FlashRank's memory and speed on the server, which are checked in 010-deployment
- Changing the model's instructions, the search, chunks or test questions. Fixing the known weakness needs its own spec and new questions
- Set 2 in the live app
- Follow-up questions, chat history, accounts and logins
- Tracing with Langfuse
- A check in GitHub Actions that fails when quality drops. The plan requires it, and it needs a later spec
- Keeping usage counts after a restart. This is accepted in the plan for Render, and prepaid credit with auto-recharge off is the final stop

## Decisions

Approved by the user on 2026-12-27, following the recommendations in the draft.

1. **Streaming:** one checked claim at a time (R4). Word by word could show a claim before its citation has been checked.
2. **Warning:** every answer carries a fixed line saying that it may leave out a rule or exception (R11), because of the known weakness in 005. It doesn't change what the model writes, so the measured results still apply.
3. **Usage limits:** the values in R12. At the measured cost, 300 questions come to about $0.08, so the $0.25 limit mostly guards against long or repeated calls. People who share an internet connection may also share the visitor limit.
4. **Hosting comes later:** the host is chosen in 010-deployment, after 007. The server checks for memory and p95 latency, and FlashRank's server checks, move there. `projectstackandspecs.md` was updated to match.
5. **GitHub Actions:** runs the free tests from now on (R17). The check for drops in quality is left to a later spec.
6. **Proposed numbers:** accepted.

**Change 1, approved by the user on 2026-12-27:** the two lines in R3 replace the 005 wording, because "Not covered by the policy documents" can sound as if no rule exists. The model's instructions and its choice to answer or refuse don't change, so the measured results still apply to them. This isn't a full fix: the model writes the claims and the missing part, and can still suggest that there is no rule.

## Done when

- [x] Every check in R1-R17 passes
- [x] On the laptop, a question can be asked and its source opened through the API
- [x] Speed, cost and memory results are saved from committed code and compared with the targets
- [x] The user has reviewed the results
