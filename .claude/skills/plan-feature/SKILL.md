---
name: plan-feature
description: Turn one approved PolicyLens spec into a technical plan and small tested tasks, then stop for the user's approval. Writes no code.
argument-hint: <feature, for example 001-ingestion>
disable-model-invocation: true
---

# Plan a feature

Write `plan.md` and `tasks.md` in `specs/$ARGUMENTS/`. If no feature was given, ask which one.

## Before writing

1. Read the feature's `spec.md`. **If its status isn't Approved, stop and tell the user.**
2. If the spec has unanswered open questions that affect the design, ask them first.
3. Read `projectstackandspecs.md`, `docs/constitution.md` and any existing code this feature touches.

## plan.md

1. **Status:** `Draft, awaiting approval`
2. **Approach:** how it will work, in a short paragraph
3. **Components and files:** what will be created or changed
4. **Data formats:** fields, types and one small example
5. **Choices and tradeoffs:** the options considered and why this one was chosen
6. **Risks:** what could fail, and how we'd find out early
7. **Coverage:** a table matching every requirement to the tasks that meet it

## tasks.md

List the tasks as checkboxes in build order, numbered T1, T2 and so on. Each one has:

- **Do:** one small change that can be reviewed in a single sitting
- **Covers:** the requirement numbers
- **Test:** how we know it works, written so that it can pass or fail

Put the riskiest task as early as possible.

## Rules

- Use only the locked stack. If something else seems necessary, explain why and ask. Don't add it to the plan yet.
- Plan only what the spec asks for.
- If the spec turns out to be wrong or incomplete, stop and propose a change to the spec first.
- Write no app code.

## Finish

Check that every requirement is covered by a task and every task has a test. Then summarize the plan, point out the main risk, and **stop**.

Change the status to `Approved <date>` only after the user clearly approves. Don't start building.
