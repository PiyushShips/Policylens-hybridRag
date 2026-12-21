---
name: build-task
description: Build one approved PolicyLens task, run its tests, show the results, then stop for the user.
argument-hint: <feature and task, for example 001-ingestion T2>
disable-model-invocation: true
---

# Build one task

Build the task named in `$ARGUMENTS`. If no task was given, use the first unticked task of the current feature in `CLAUDE.md`, and say which one it is.

## Before building

1. Read the feature's `spec.md`, `plan.md` and `tasks.md`. **If any of them isn't marked Approved, stop and tell the user.**
2. Check that every earlier task is ticked. If one isn't, stop and ask.
3. Read the code this task touches.

## Build

1. Do only what the task's **Do** line says. Leave later tasks alone.
2. Write the tests from its **Test** line. Every part of that line needs a check.
3. Use only the locked stack.
4. If the spec or plan turns out to be wrong, stop and propose the change there first. Never loosen a test or a target to make it pass.

## Check

1. Run the task's tests, then the full `uv run pytest` suite.
2. Report real results. Name any test that failed or was skipped, and why.
3. Never estimate a number.

## Finish

1. Tick the task in `tasks.md` only if every test passes. If the user has to confirm something, leave it unticked until they do.
2. Add any new command to `CLAUDE.md` once it has been run successfully.
3. Explain in simple words what was built, why it matters and what the tests showed.
4. **Stop.** Don't start the next task, commit or push.
