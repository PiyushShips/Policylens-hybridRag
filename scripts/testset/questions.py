"""Load the test questions and check that every field has an allowed value.

The questions themselves are written by hand (spec decision 1). This module only
checks their format. See `specs/002-test-set/plan.md` for the fields.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "eval/questions.jsonl"

TYPES = (
    "fact",
    "exception",
    "current-version",
    "old-version",
    "two-sections",
    "process",
    "unanswerable",
)
PARTS = ("tuning", "final", "unsplit")
WRITERS = ("claude", "user")
STYLES = ("normal", "casual")
NOT_COVERED = "not covered"
NEAR_MISS = "near miss"
SECTION_KEYS = ("doc_id", "chapter", "section")

# Field name -> the Python type its value must have.
FIELDS = {
    "id": str,
    "set": int,
    "part": str,
    "type": str,
    "question": str,
    "answerable": bool,
    "answer": str,
    "sections": list,
    "paragraphs": list,
    "also_acceptable": list,
    "rule_ids": list,
    "gap_id": str,
    "written_by": str,
    "style": str,
    "version": str,
}


class QuestionFileError(Exception):
    """The questions file can't be read as JSON Lines."""


def load(path: Path = QUESTIONS) -> list[dict]:
    """Read one JSON object per line. Blank lines are not allowed."""
    questions = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            question = json.loads(line)
        except json.JSONDecodeError as error:
            raise QuestionFileError(f"{path.name} line {number}: not valid JSON ({error.msg})")
        if not isinstance(question, dict):
            raise QuestionFileError(f"{path.name} line {number}: not a JSON object")
        questions.append(question)
    return questions


def _id_key(question_id: str) -> tuple[int, int]:
    match = re.fullmatch(r"S([12])-(\d{3})", question_id)
    return (int(match[1]), int(match[2])) if match else (9, 999)


def field_errors(question: dict) -> list[str]:
    """Problems with one question on its own."""
    name = question.get("id") if isinstance(question.get("id"), str) else "(no id)"
    errors = []

    def error(message: str) -> None:
        errors.append(f"{name}: {message}")

    missing = [field for field in FIELDS if field not in question]
    extra = [field for field in question if field not in FIELDS]
    if missing:
        error(f"missing field(s) {', '.join(missing)}")
    if extra:
        error(f"unknown field(s) {', '.join(extra)}")
    for field, kind in FIELDS.items():
        value = question.get(field)
        # bool is a kind of int in Python, so `set: true` must be caught by hand.
        if field in question and (not isinstance(value, kind) or (kind is int and isinstance(value, bool))):
            error(f"{field} must be {kind.__name__}, not {type(value).__name__}")
    if errors:
        return errors

    if not re.fullmatch(rf"S{question['set']}-\d{{3}}", question["id"]):
        error(f"id must look like S{question['set']}-001 for a Set {question['set']} question")
    if question["set"] not in (1, 2):
        error("set must be 1 or 2")
    if question["part"] not in PARTS:
        error(f"part must be one of {', '.join(PARTS)}")
    if question["type"] not in TYPES:
        error(f"type {question['type']!r} is not one of {', '.join(TYPES)}")
    if question["written_by"] not in WRITERS:
        error(f"written_by must be one of {', '.join(WRITERS)}")
    if question["style"] not in STYLES:
        error(f"style must be one of {', '.join(STYLES)}")
    for field in ("question", "answer", "version"):
        if not question[field].strip():
            error(f"{field} is empty")

    gap = question["gap_id"]
    if gap and gap != NEAR_MISS and not re.fullmatch(r"G\d{2}", gap):
        error(f"gap_id must be empty, {NEAR_MISS!r} or a gap ID such as G01")

    for field in ("sections", "also_acceptable"):
        for section in question[field]:
            if (
                not isinstance(section, dict)
                or set(section) != set(SECTION_KEYS)
                or not all(isinstance(section[key], str) and section[key] for key in SECTION_KEYS)
            ):
                error(f"each entry in {field} needs exactly {', '.join(SECTION_KEYS)}, all filled in: {section!r}")
    for field in ("paragraphs", "rule_ids"):
        if not all(isinstance(item, str) and item for item in question[field]):
            error(f"{field} must be a list of non-empty text")
        if question["set"] == 2 and question[field]:
            error(f"{field} is for Set 1 only")

    unanswerable = question["type"] == "unanswerable"
    if unanswerable == question["answerable"]:
        error("answerable must be false for type unanswerable, and true for every other type")
    if not question["answerable"]:
        if question["sections"] or question["paragraphs"] or question["rule_ids"] or question["also_acceptable"]:
            error("an unanswerable question can't have sections, paragraphs, rule IDs or also-acceptable sections")
        if question["answer"] != NOT_COVERED:
            error(f"an unanswerable question's answer must be {NOT_COVERED!r}")
    else:
        if not question["sections"]:
            error("an answerable question needs at least one section")
        if gap:
            error("only unanswerable questions have a gap_id")
    return errors


def validate(questions: list[dict], removed_ids: set[str] = frozenset()) -> list[str]:
    """Every format problem in the file, each naming its question."""
    errors = [message for question in questions for message in field_errors(question)]
    seen = set()
    for question in questions:
        question_id = question.get("id")
        if not isinstance(question_id, str):
            continue
        if question_id in seen:
            errors.append(f"{question_id}: id is used more than once")
        if question_id in removed_ids:
            errors.append(f"{question_id}: id belonged to a removed question and can't be reused")
        seen.add(question_id)
    ids = [q["id"] for q in questions if isinstance(q.get("id"), str)]
    if ids != sorted(ids, key=_id_key):
        errors.append("questions file: lines must be in question ID order")
    return errors
