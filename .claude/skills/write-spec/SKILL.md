---
name: write-spec
description: Draft the spec for one PolicyLens feature, with a check for every requirement, then stop for the user's approval. Writes no code.
argument-hint: <feature, for example 001-ingestion>
disable-model-invocation: true
---

# Write a spec

Draft `specs/$ARGUMENTS/spec.md`. If no feature was given, ask which one.

## Before writing

1. Read `projectstackandspecs.md`, `docs/constitution.md` and the specs this feature depends on.
2. Find the feature's row in section 2.3 of the plan. Its "Done when" column is the minimum the spec must cover.
3. If a spec this feature depends on isn't approved, say so and ask whether to continue.
4. If `spec.md` already exists, revise it instead of replacing it. If it was approved, set it back to Draft and say what changed.

## What the spec contains

1. **Status:** `Draft, awaiting approval`
2. **Goal:** what this feature does and why, in two or three sentences
3. **Inputs and outputs:** what it needs and what it produces
4. **Requirements:** numbered R1, R2 and so on, each followed by a **Check**
5. **Metric:** at least one number, with its target and how it's measured
6. **Out of scope:** what this feature won't do, and which spec covers it if one does
7. **Open questions:** decisions for the user, each with a recommendation
8. **Done when:** a short final checklist

## Rules

- Describe what must be true, not how to build it. Design and library choices belong in `plan.md`.
- Every check must be able to pass or fail. Replace words such as "good", "fast" or "robust" with something testable.
- Don't make up facts or results. List anything unknown under Open questions.
- Mark any number that isn't in the plan as "proposed".
- Write no code and create no other files.

## Finish

Check that every requirement has a check and that nothing conflicts with the plan or constitution. Then summarize the spec in a few lines, list the open questions, and **stop**.

Change the status to `Approved <date>` only after the user clearly approves the spec. Don't start the plan.
