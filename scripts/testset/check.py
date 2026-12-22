"""Run every test set check and save the report.

Usage: uv run python -m scripts.testset.check

Rerun it after every ingestion run, because the checks compare the questions
with the chunk files. Exits with 1 if any check fails.
"""

import csv
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

from policylens.ingestion.report import git_state, share
from scripts.testset.checks import CHUNK_FILES, check_sections, load_chunks
from scripts.testset.questions import QUESTIONS, QuestionFileError, load, validate

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "eval/results/002-test-set"
REPORT = RESULTS / "report.json"
HAND_REVIEW = RESULTS / "hand-review.csv"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def removed_ids(path: Path = HAND_REVIEW) -> set[str]:
    if not path.exists():
        return set()
    with path.open(newline="", encoding="utf-8") as f:
        return {row["question_id"] for row in csv.DictReader(f) if row["action"] == "removed"}


def build_report(questions: list[dict], format_errors: list[str], chunks_by_set: dict) -> dict:
    sections = check_sections(questions, chunks_by_set) if not format_errors else None
    total = sections["questions"] if sections else 0
    found = sections["all_sections_found"] if sections else 0
    return {
        "run_date": date.today().isoformat(),
        **git_state(),
        "versions": sorted({q.get("version") for q in questions if isinstance(q.get("version"), str)}),
        "counts": {
            "questions": len(questions),
            "set1": sum(q.get("set") == 1 for q in questions),
            "set2": sum(q.get("set") == 2 for q in questions),
        },
        "checks": {
            "format": {"passed": not format_errors, "errors": format_errors},
            "R6_sections_exist": (
                {"passed": not sections["failures"], **sections}
                if sections
                else {"passed": False, "skipped": "fix the format errors first"}
            ),
        },
        "metrics": {
            "correct_sections_found": {
                # With no answerable questions yet, there is nothing to measure.
                "value": share(found, total) if total else None,
                "target": 1.0,
                "met": bool(sections) and found == total,
            }
        },
    }


def main(
    questions_file: Path = QUESTIONS,
    chunk_files: dict[int, Path] = CHUNK_FILES,
    report_file: Path = REPORT,
    hand_review: Path = HAND_REVIEW,
) -> int:
    missing = [path for path in chunk_files.values() if not path.exists()]
    if missing:
        print("Stopped: run `uv run python -m policylens.ingestion` first", file=sys.stderr)
        return 1
    try:
        questions = load(questions_file)
    except (OSError, QuestionFileError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1

    chunks_by_set = {number: load_chunks(path) for number, path in chunk_files.items()}
    report = build_report(questions, validate(questions, removed_ids(hand_review)), chunks_by_set)
    report["files"] = {
        "questions_sha256": sha256(questions_file),
        **{f"chunks_set{n}_sha256": sha256(path) for n, path in chunk_files.items()},
    }
    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    counts = report["counts"]
    print(f"Questions: {counts['questions']} (Set 1: {counts['set1']}, Set 2: {counts['set2']})")
    failed = False
    for name, result in report["checks"].items():
        print(f"  {name}: {'passed' if result['passed'] else 'FAILED'}")
        for message in result.get("errors", []):
            print(f"    {message}")
        for failure in result.get("failures", []):
            print(f"    {failure['id']}: {failure['section']} ({failure['reason']})")
        failed = failed or not result["passed"]
    print(f"Report saved to {report_file.relative_to(ROOT) if report_file.is_relative_to(ROOT) else report_file}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
