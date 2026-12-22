"""R15 freezing, plus the checks that apply once the test set is frozen (R13, R14, R16).

A frozen file has one version number, such as 1.0, on every question. The report
keeps the version and SHA-256 of the last frozen file that passed. If the file
changes, its version must be newer and `eval/questions-changelog.md` must have an
entry for that version, or the check fails. A failed run keeps the old record, so
running the check again can't hide a change.
"""

import re
from pathlib import Path

from scripts.testset.split import check_split

DRAFT = "draft"
VERSION = re.compile(r"^\d+\.\d+$")
ENTRY = re.compile(r"^## (\d+\.\d+)\b", re.M)
ROOT = Path(__file__).resolve().parents[2]
CHANGELOG = ROOT / "eval/questions-changelog.md"


def changelog_versions(path: Path) -> list[str]:
    return ENTRY.findall(path.read_text(encoding="utf-8")) if path.exists() else []


def as_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def file_version(questions: list[dict]) -> str | None:
    versions = {q.get("version") for q in questions}
    return versions.pop() if len(versions) == 1 else None


def check_frozen(questions: list[dict], questions_sha256: str, previous: dict | None, logged: list[str]) -> dict:
    """Return the R15 result and the frozen record to save in the report."""
    version = file_version(questions)
    failures = []
    if version is None:
        failures.append("questions have different versions: " + ", ".join(sorted({str(q.get("version")) for q in questions})))
    elif version == DRAFT:
        if previous:
            failures.append(f"the file was frozen at version {previous['version']} but is now marked draft")
    elif not VERSION.match(version):
        failures.append(f"version {version!r} isn't a number like 1.0")
    else:
        if version not in logged:
            failures.append(f"the changelog has no entry for version {version}")
        if previous and questions_sha256 != previous["questions_sha256"]:
            if not VERSION.match(previous["version"]) or as_tuple(version) <= as_tuple(previous["version"]):
                failures.append(
                    f"questions.jsonl changed since version {previous['version']} was frozen; "
                    "raise the version and add a changelog entry"
                )
    frozen = version not in (None, DRAFT)
    record = {"version": version, "questions_sha256": questions_sha256} if frozen and not failures else previous
    return {
        "passed": not failures,
        "version": version,
        "frozen": frozen,
        "changelog_versions": logged,
        "failures": failures,
    }, record


def check_review(questions: list[dict], review: dict[str, dict]) -> dict:
    """R16: every question has a reviewer and a date in the hand-review record."""
    missing = [q["id"] for q in questions if not (review.get(q["id"], {}).get("reviewed_by") and review[q["id"]].get("date"))]
    return {
        "reviewed": len(questions) - len(missing),
        "questions": len(questions),
        "failures": [{"id": qid, "reason": "no reviewer and date in hand-review.csv"} for qid in missing],
    }


def frozen_only(result: dict, frozen: bool) -> dict:
    """A check that must pass once the file is frozen. Before that it is reported but not enforced."""
    passed = not result["failures"]
    if frozen:
        return {"passed": passed, **result}
    return {"passed": True, "enforced": False, "would_pass": passed, "note": "enforced once the file is frozen", **result}


def split_result(questions: list[dict], frozen: bool) -> dict:
    result = check_split(questions)
    return frozen_only({k: v for k, v in result.items() if k != "passed"}, frozen)
