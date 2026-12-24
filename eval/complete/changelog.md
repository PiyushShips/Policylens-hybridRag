# Changelog for the 009 questions

Every change to `questions.jsonl` or `old-tuning-points.jsonl` after version 2.0, newest first, with the reason (spec 009 R4). Questions and points are never changed to raise a score.

To change either file: edit it, raise `version` on every line of both files, add an entry here headed `## <version> (<date>)`, have the user review what changed, then run `uv run python -m scripts.complete.questions`. The check fails if the files changed and the version and entry weren't updated.

## 2.0 (2026-12-24)

First frozen version, approved after the user reviewed every question and point.

| | Answerable | Not covered | Total |
|---|---|---|---|
| Set 1 tuning | 16 | 4 | 20 |
| Set 1 final | 32 | 8 | 40 |
| Set 2 final | 16 | 4 | 20 |

It also has needed and extra points for the 30 answerable Set 1 tuning questions of test set 1.1. Test set 1.1 itself isn't changed.

**When it was frozen:** before any final question was answered, and before any tuning round in 009. The instructions for the 009 answers were already written by then, using made-up cases only.

**Limits:** Claude wrote the questions and points, and had seen the 005 results. The user reviewed all of them.
