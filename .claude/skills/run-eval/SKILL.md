---
name: run-eval
description: Run one PolicyLens search on the frozen test set, save the result, compare it with earlier runs, then stop for the user.
argument-hint: <search and reason, for example baseline "before result">
disable-model-invocation: true
---

# Run an eval

Run the search named in `$ARGUMENTS` on all 150 questions. If no search or reason was given, ask for it.

## Rules

- **Use the same questions every time.** Never edit, drop or reword a question to raise a score. If one is wrong, stop and tell the user. A correction needs a new test set version, a changelog entry, and a rerun of every search being compared.
- **Never tune on Set 2 or Set 1 final.** Only Set 1 tuning may be used to choose settings, and only when the feature's spec allows tuning.
- **Save every run and keep it,** including bad ones. Never delete, edit or overwrite a result file.
- **Rerun only for a reason you can write down,** such as a bug that was fixed. A low score is not a bug.
- **Report only numbers from saved files.** Never estimate one.

## Before the run

1. Read the feature's `spec.md`, `plan.md` and `tasks.md`. If any isn't Approved, stop.
2. Check that the settings in the code match the plan.
3. Run `uv run pytest`. If a test fails, stop.
4. Run `git status --short`. If the code has uncommitted changes, ask the user to commit them, and wait. Use `--allow-uncommitted` only for an experiment the user asked for. Its result is never a headline number.
5. If the chunks or questions changed since the last run, tell the user first: new text is a paid OpenAI call, and every search being compared must be rerun.

## Run

```
uv run --env-file .env python -m scripts.eval.run <search> --reason "<reason>"
```

If it stops with a message, report the message and fix the cause. Don't work around a check.

## After the run

1. Read the new file in `eval/results/`. Confirm that `uncommitted_changes` is false, and that `exact_check.scores_match` is true if the search has an exact check.
2. Show Recall@5 and MRR for Set 1 final, Set 1 tuning and Set 2 separately, with the number of questions in each, next to the project targets. Label targets as targets. Never combine the two sets.
3. Show all sections found, older version above, and the question types that did worst.
4. Compare it with earlier runs. Two runs can be compared only if their test set version and their question and chunk checksums are the same. Say so if they aren't. If this is the first run, say there is nothing to compare it with.
5. If they can be compared, run the comparison. It saves a file next to the after file:

   ```
   uv run python -m scripts.eval.compare <before file> <after file>
   ```

   Report the verdict for each set and part exactly as given: "clearly better", "clearly worse" or "no clear difference". List the questions that got worse as well as those that got better. Never call "no clear difference" an improvement, even if a score went up. If it refuses to compare, report why, and don't compare by hand.
6. One question is about 1.4 points in Set 1 final and 4 points in Set 2. Mention this whenever a score changes by one or two questions.

## Answer runs (005)

The rules above also apply to answers. These commands are paid, except `grade`. Each paid one adds its cost to `spending.json`, and stops at $1 a run and $3 for all of 005.

1. Answer the tuning questions, at most 6 runs. Final questions wait until the settings are chosen and committed:

   ```
   uv run --env-file .env python -m scripts.answers.run tuning --reason "<reason>"
   ```

2. Give the verdicts and scores:

   ```
   uv run --env-file .env python -m scripts.answers.judge <answers file> --reason "<reason>"
   ```

3. For final questions, the user grades 36 answers before the judge runs. Make the page, then save the file they download. **Never show or mention a judge's verdict, or your own view of an answer, before the grades are saved:**

   ```
   uv run python -m scripts.answers.grade sheet <answers file>
   uv run python -m scripts.answers.grade save <downloaded file>
   ```

4. Report every metric with its count and its target, for each set and part separately. The first final run is the reported one, even if the second is better. If the user and the judge agree on fewer than 90% of claims, say that the judge's scores can't be used.

## Complete answer runs (009)

The rules above also apply here, with the 60 final and 55 tuning questions of 009. `005` is the version before, and `009` the version after. Commands that answer or judge are paid, and stop at $1 a run and $3 for all of 009. The rest are free.

1. Answer the tuning questions, in the order in the 009 plan. At most 6 rounds. `--sections` and `--split` change the settings of a 009 round:

   ```
   uv run --env-file .env python -m scripts.complete.run tuning --version 009 --sections 16 --split --reason "<reason>"
   ```

2. Judge every round, then pick the winner by the plan's rule. The 005 round is shown for comparison only:

   ```
   uv run --env-file .env python -m scripts.complete.judge <answers file> --reason "<reason>"
   uv run python -m scripts.complete.score winner
   ```

3. Put the winner's settings in `settings.py`, and wait for the user to agree and commit. Then answer the final questions twice with each version, all from the same commit:

   ```
   uv run --env-file .env python -m scripts.complete.run final --version 005 --reason "<reason>"
   ```

4. The user grades 30 answers from the first 009 run before any final answer is judged. **Never show or mention a verdict, or your own view of an answer, before these grades are saved:**

   ```
   uv run python -m scripts.complete.grade sheet
   uv run python -m scripts.complete.grade save <downloaded file>
   ```

5. Judge all 4 final runs. Then work out the agreement with the user, compare the first run of each version, and compare the two runs of each version:

   ```
   uv run python -m scripts.complete.grade agreement
   uv run python -m scripts.complete.score compare <first 005 answers file> <first 009 answers file>
   uv run python -m scripts.complete.score repeat <first answers file> <second answers file>
   ```

6. Report every metric with its count and target, before and after, for each set separately. Say which version the spec's rule picks, even if it is 005. If the agreement on claims or on needed points is below 90%, say that the scores it covers can't be used.

## Finish

Explain in simple words what the result means, better or not. Then **stop**. Don't change a setting, start another run, update the README, commit or push.
