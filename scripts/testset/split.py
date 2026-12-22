"""Split Set 1 into tuning and final (R13); all of Set 2 is final (R14).

Usage: uv run python -m scripts.testset.split

Set 1 is grouped by type (unanswerable counts as one type). Each group is sorted
by a SHA-256 of the question ID, and the first 30% of it, at least 1 and never the
whole group, becomes tuning. The rest is final. Nothing random is involved, so
running it again gives the same parts.
"""

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from scripts.testset.questions import QUESTIONS, QuestionFileError, load, validate

TUNING_SHARE = 0.3
TUNING_RANGE = (33, 39)  # spec R13: 30% of 120, ±3


def order_key(question_id: str) -> str:
    return hashlib.sha256(question_id.encode("utf-8")).hexdigest()


def tuning_size(group_size: int) -> int:
    """30% of the group, rounded half up, at least 1, and leaving at least 1 for final."""
    size = max(1, int(group_size * TUNING_SHARE + 0.5))
    return min(size, group_size - 1) if group_size > 1 else size


def assign_parts(questions: list[dict]) -> list[dict]:
    """A copy of the questions with `part` filled in. The order of the file is kept."""
    groups = defaultdict(list)
    for question in questions:
        if question["set"] == 1:
            groups[question["type"]].append(question["id"])
    tuning = set()
    for ids in groups.values():
        tuning.update(sorted(ids, key=order_key)[: tuning_size(len(ids))])
    return [{**q, "part": "tuning" if q["id"] in tuning else "final"} for q in questions]


def check_split(questions: list[dict]) -> dict:
    """R13 and R14 on a split file."""
    failures = []
    unsplit = [q["id"] for q in questions if q["part"] not in ("tuning", "final")]
    if unsplit:
        failures.append(f"{len(unsplit)} questions are not split, for example {unsplit[0]}")
    set2_tuning = [q["id"] for q in questions if q["set"] == 2 and q["part"] == "tuning"]
    if set2_tuning:
        failures.append(f"Set 2 questions marked tuning: {', '.join(set2_tuning)}")
    set1 = [q for q in questions if q["set"] == 1]
    tuning = sum(q["part"] == "tuning" for q in set1)
    low, high = TUNING_RANGE
    if not low <= tuning <= high:
        failures.append(f"{tuning} Set 1 questions are tuning; the target is {low}-{high}")
    by_type = defaultdict(lambda: {"tuning": 0, "final": 0})
    for q in set1:
        if q["part"] in ("tuning", "final"):
            by_type[q["type"]][q["part"]] += 1
    for kind, parts in sorted(by_type.items()):
        for part, count in parts.items():
            if count == 0:
                failures.append(f"type {kind} has no {part} question")
    if not unsplit and assign_parts(questions) != questions:
        failures.append("running the split again would change some parts")
    return {
        "passed": not failures,
        "set1_tuning": tuning,
        "set1_final": len(set1) - tuning,
        "by_type": {kind: dict(parts) for kind, parts in sorted(by_type.items())},
        "failures": failures,
    }


def write(questions: list[dict], path: Path) -> None:
    path.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in questions), encoding="utf-8")


def main(questions_file: Path = QUESTIONS) -> int:
    try:
        questions = load(questions_file)
    except (OSError, QuestionFileError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    errors = validate(questions)
    if errors:
        print(f"Stopped: the question file has {len(errors)} format errors; run the check first", file=sys.stderr)
        return 1
    split = assign_parts(questions)
    if split == questions:
        print("No change: every question already has its part")
    else:
        write(split, questions_file)
        print(f"Wrote the parts to {questions_file}")
    result = check_split(split)
    print(f"Set 1: {result['set1_tuning']} tuning, {result['set1_final']} final")
    for kind, parts in result["by_type"].items():
        print(f"  {kind}: {parts['tuning']} tuning, {parts['final']} final")
    for failure in result["failures"]:
        print(f"  FAILED: {failure}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
