"""Compare two saved eval runs, and show what got worse as well as what got better.

Usage: uv run python -m scripts.eval.compare <before file> <after file>

The verdict rule was fixed in `specs/004-hybrid/spec.md` (R10) before any hybrid
score was seen. A difference is clear only if a two-sided sign test on the
questions that moved gives less than 0.05. The comparison is saved next to the
after file. Exits with 1 if the two runs can't be compared fairly.
"""

import json
import subprocess
import sys
from math import comb
from pathlib import Path

from scripts.eval.inputs import sha256
from scripts.eval.results import ResultError, check_record
from scripts.eval.score import GROUPS, MRR_TOP
from scripts.testset.questions import QUESTIONS, load

ROOT = Path(__file__).resolve().parents[2]
SCORING = "scripts/eval/score.py"
CLEAR_BELOW = 0.05
NOT_FOUND = MRR_TOP + 1  # a question with no correct section in the top 10
MUST_MATCH = ("test_set_version", "questions_sha256", "chunks_set1_sha256", "chunks_set2_sha256", "vectors_sha256")
MAIN_SCORES = ("questions", "hits_at_5", "recall_at_5", "mrr")


class CompareError(Exception):
    """The two runs can't be compared fairly."""


def sign_test(up: int, down: int) -> float:
    """How likely a split this uneven is by chance, if up and down were equally likely."""
    moved = up + down
    tail = sum(comb(moved, n) for n in range(max(up, down), moved + 1))
    return min(1.0, 2 * tail / 2**moved)


def verdict(up: int, down: int) -> str:
    if sign_test(up, down) >= CLEAR_BELOW:
        return "no clear difference"
    return "clearly better" if up > down else "clearly worse"


def check_scoring(before: dict, after: dict, repository: Path) -> None:
    """R9: the scoring code must be the same in both runs, and now."""
    first, second = (record["run"]["git_commit"] for record in (before, after))
    for commits in ([first, second], [first]):  # one commit alone is compared with the files as they are now
        command = ["git", "-C", str(repository), "diff", "--quiet", *commits, "--", SCORING]
        code = subprocess.run(command, capture_output=True).returncode
        if code == 1:
            raise CompareError(f"{SCORING} has changed since the before run, so the scores can't be compared")
        if code:
            raise CompareError(f"can't check {SCORING}: git doesn't know commit {' or '.join(commits)}")


def compare_group(name: str, before: dict, after: dict, questions: list[dict]) -> dict:
    """Everything that changed in one set and part."""
    old, new = before["scores"][name], after["scores"][name]
    old_lines, new_lines = ({line["id"]: line for line in record["questions"]} for record in (before, after))
    own = [q for q in questions if (q["set"], q["part"]) == GROUPS[name] and q["answerable"]]

    moved = []
    for question in own:
        was, now = (lines[question["id"]]["first_hit"] or NOT_FOUND for lines in (old_lines, new_lines))
        if was != now:
            moved.append({"id": question["id"], "type": question["type"], "before": was, "after": now})
    up = sum(item["after"] < item["before"] for item in moved)
    down = len(moved) - up

    several = [question["id"] for question in own if len(question["sections"]) > 1]
    older_old, older_new = (set(scores["older_version_above"]["ids"]) for scores in (old, new))
    return {
        "scores": {key: {"before": old[key], "after": new[key]} for key in MAIN_SCORES},
        "up": up,
        "down": down,
        "same": len(own) - len(moved),
        "sign_test": round(sign_test(up, down), 4),
        "verdict": verdict(up, down),
        "moved": moved,
        "all_sections_found": {
            "questions": len(several),
            "before": old["all_sections_found"]["all_found"],
            "after": new["all_sections_found"]["all_found"],
            "gained": [i for i in several if new_lines[i]["all_found_at_5"] and not old_lines[i]["all_found_at_5"]],
            "lost": [i for i in several if old_lines[i]["all_found_at_5"] and not new_lines[i]["all_found_at_5"]],
        },
        "older_version_above": {
            "questions": new["older_version_above"]["questions"],
            "before": len(older_old),
            "after": len(older_new),
            "fixed": sorted(older_old - older_new),
            "new": sorted(older_new - older_old),
        },
        "by_type": {
            kind: {key: {"before": scores[key], "after": new["by_type"][kind][key]} for key in MAIN_SCORES}
            for kind, scores in old["by_type"].items()
        },
    }


def compare(before: dict, after: dict, questions: list[dict]) -> dict:
    different = [key for key in MUST_MATCH if before["inputs"][key] != after["inputs"][key]]
    if different:
        raise CompareError(f"the two runs used different inputs: {', '.join(different)}")
    for record in (before, after):
        check_record(record, questions)
    return {name: compare_group(name, before, after, questions) for name in GROUPS}


def show(groups: dict) -> None:
    for name, group in groups.items():
        recall, mrr = group["scores"]["recall_at_5"], group["scores"]["mrr"]
        found, older = group["all_sections_found"], group["older_version_above"]
        print(f"{name}: {group['verdict']} ({group['up']} up, {group['down']} down, {group['same']} same)")
        print(f"  Recall@5 {recall['before']} -> {recall['after']}, MRR {mrr['before']} -> {mrr['after']}")
        print(f"  all sections found {found['before']} -> {found['after']} of {found['questions']}")
        print(f"  older version above {older['before']} -> {older['after']} of {older['questions']}")
        for item in group["moved"]:
            places = ("not in the top 10" if item[key] == NOT_FOUND else str(item[key]) for key in ("before", "after"))
            print(f"    {item['id']} ({item['type']}): {' -> '.join(places)}")


def main(
    arguments: list[str] | None = None, questions_file: Path = QUESTIONS, repository: Path = ROOT
) -> int:
    arguments = sys.argv[1:] if arguments is None else arguments
    if len(arguments) != 2:
        print("Usage: python -m scripts.eval.compare <before file> <after file>", file=sys.stderr)
        return 2
    before_file, after_file = map(Path, arguments)
    try:
        before, after = (json.loads(path.read_text(encoding="utf-8")) for path in (before_file, after_file))
        if sha256(questions_file) != after["inputs"]["questions_sha256"]:
            raise CompareError(f"{questions_file.name} has changed since the after run")
        check_scoring(before, after, repository)
        groups = compare(before, after, load(questions_file))
    except (OSError, json.JSONDecodeError, CompareError, ResultError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1

    record = {
        "before": {"file": before_file.name, **before["run"]},
        "after": {"file": after_file.name, **after["run"]},
        "rule": f"clear if a two-sided sign test on the questions that moved gives less than {CLEAR_BELOW}",
        "not_found_counts_as": NOT_FOUND,
        "groups": groups,
    }
    content = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    path = after_file.parent / f"comparison-{before['run']['search']}-to-{after_file.name}"
    if path.exists() and path.read_text(encoding="utf-8") != content:
        print(f"Stopped: {path.name} already exists with different contents, and isn't overwritten", file=sys.stderr)
        return 1
    path.write_text(content, encoding="utf-8")
    show(groups)
    print(f"Saved to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
