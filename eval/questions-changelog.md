# Test set changelog

Every change to `eval/questions.jsonl` after version 1.0, newest first, with the reason (spec 002 R15). Questions are never changed to raise a score.

To change the file: edit it, raise `version` on every question, add an entry here headed `## <version> (<date>)`, then run `uv run python -m scripts.testset.check`. The check fails if the file changed and the version and entry weren't updated.

## 1.0 (2026-12-22)

First frozen version, approved after the user's hand review of all 150 questions.

- Set 1: 120 questions (102 answerable, 18 unanswerable), split into 35 tuning and 85 final.
- Set 2: 30 questions (25 answerable, 5 unanswerable), all final.
- 7 Set 1 questions list also-acceptable sections (spec Change 1).
