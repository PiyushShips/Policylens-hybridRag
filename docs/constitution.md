# PolicyLens constitution

**Status:** Approved 2026-12-20

These principles apply to every feature. A spec, plan or task that breaks one must be changed, or the principle must be amended first (see the end).

## 1. Answers come from the documents

- Every factual claim in an answer cites a policy section that supports it.
- If the documents don't cover a question, the app says so. It doesn't fill the gap from the model's general knowledge.
- When a policy has been superseded, the app answers from the current version unless the user asks about the old one.

## 2. Specs come before code

- Each feature moves through spec, plan, tasks, build and verify, in that order.
- The user approves the spec, then the plan and tasks, before any code is written.
- Every requirement has a check that can pass or fail.
- Changes start in the spec, then move to the plan and tasks, then the code.

## 3. Results are measured and reported honestly

- Only measured numbers appear in the README or on a resume. Targets are labeled as targets.
- Headline numbers come from the live version. Everything else is labeled as an experiment.
- Every run is saved, including disappointing ones, with its date, git commit, settings and test set version.
- Questions are never changed to raise a score. If a question is wrong, the correction is recorded and affected runs are repeated.

## 4. Comparisons are fair

- Compared versions use the same documents, chunks, embeddings and questions. Only the part being tested changes.
- If the documents, chunking or questions change, both the baseline and hybrid are rerun.
- Set 2 and the final part of Set 1 are never used for tuning.
- Set 1 and Set 2 results are reported separately.

## 5. Complexity has to earn its place

- Start with the simplest version that meets the spec.
- A new component stays only if a measured result shows that it helps.
- Important choices are recorded in `docs/decisions/` with the options, the evidence and the reason.

## 6. Documents are used responsibly

- Set 1 is written from scratch and always described as synthetic.
- Internal documents from an employer, client or college are never used.
- GSA documents are credited and linked, with no logo and no suggestion of endorsement.
- The demo says: "Synthetic policies for a fictional company. Not real HR, legal or security advice."

## 7. Costs and secrets are controlled

- API keys stay on the server, in environment variables. They never reach the browser or the repository.
- OpenAI uses prepaid credit with auto-recharge off.
- The live app enforces usage limits in the backend.

## Changing this document

The user approves every change. Each one is committed on its own with a short reason.
