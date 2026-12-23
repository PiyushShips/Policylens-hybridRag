---
name: update-results
description: Update the PolicyLens README results table using only saved result files, check the text around it, then stop for the user.
disable-model-invocation: true
---

# Update the README results

Bring the results in `README.md` up to date with the files in `eval/results/`.

## Rules

- **Use only numbers from saved files.** Never type, estimate or round a number in the table by hand. The command writes it.
- **Show every search that was compared,** including those that did worse. Never drop a row because it looks bad.
- **Never pick the best run.** The command uses the newest run of each search on committed code, whatever it scored.
- **Report Set 1 and Set 2 separately.** Never combine or average them.
- **Never call "no clear difference" an improvement.**
- **Headline numbers come from the live version.** Label everything else as an experiment, or as not live yet.
- **Label targets as targets.**
- **Don't run an eval here.** If a result is missing, say so and suggest `/run-eval`.

## Steps

1. Run `git status --short`, and tell the user about any result files that aren't committed. The README links to them, so they must be committed with it.
2. If there is a new search to show, or the live version has changed, update `ROWS` in `scripts/eval/readme.py`. The status must match a record in `docs/decisions/`. If there is no record, ask the user.
3. Run the command:

   ```
   uv run python -m scripts.eval.readme
   ```

   If it stops with a message, report the message and fix the cause. Never edit the table by hand to get around it.
4. Read the rest of the README. Correct any sentence that no longer matches the results, the decisions or the project status. Every claim needs a file that supports it.
5. Run `uv run pytest tests/eval`.

## Finish

Show the new table, and say in simple words what changed and what it means, better or not. Name any result that is still missing. Then **stop**. Don't commit or push.
