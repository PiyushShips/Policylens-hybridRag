"""Load the 009 questions and check them (R1-R4).

Usage: uv run python -m scripts.complete.questions [--part tuning]

`--part tuning` checks the tuning questions before the final ones are written, and
never freezes anything. Exits with 1 if any check fails.
See `specs/009-complete-answers/plan.md` for the fields.

`review.csv` has one row for each question and one for each point:

    question_id, kind, number, text, evidence, search_terms, cleared_chunks, reviewed_by, date, note

`kind` is `question`, `needed` or `extra`, and `number` counts from 1. `text` repeats
what the user reviewed, so a later change to the question or point needs a new review.
`evidence` is the policy sentence behind a point. `search_terms` and `cleared_chunks`
show that nothing answers an unanswerable question, as in 002.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from policylens.ingestion.report import git_state
from scripts.answers.files import SOURCES
from scripts.testset import questions as old_format
from scripts.testset.check import describe
from scripts.testset.checks import (
    CHUNK_FILES,
    UNKNOWN,
    check_not_covered,
    check_wording,
    load_chunks,
    section_texts_by_key,
    tokens,
)
from scripts.testset.freeze import DRAFT, VERSION, changelog_versions, check_frozen

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "eval/complete"
QUESTIONS = FOLDER / "questions.jsonl"
OLD_POINTS = FOLDER / "old-tuning-points.jsonl"
REVIEW = FOLDER / "review.csv"
CHANGELOG = FOLDER / "changelog.md"
REPORT = ROOT / "eval/results/009-complete-answers/questions-report.json"

KINDS = ("needed", "extra")
FIELDS = {
    "id": str, "set": int, "part": str, "answerable": bool, "version": str,
    "question": str, "needed": list, "extra": list, "gap": str,
}
OLD_POINT_FIELDS = {"id": str, "version": str, "needed": list, "extra": list}
POINT_KEYS = ("text", "doc_id", "chapter", "section", "paragraph")

# R1: (set, part) -> answerable and unanswerable questions wanted, each within COUNT_MARGIN.
WANTED = {(1, "tuning"): (16, 4), (1, "final"): (32, 8), (2, "final"): (16, 4)}
COUNT_MARGIN = 3
MIN_EVIDENCE_WORDS = 3
# Only this many words may be quoted from a GSA PDF that isn't cleared for publishing (002 plan).
MAX_UNCLEARED_WORDS = 8


# --- Format -----------------------------------------------------------------------


def _type_errors(record: dict, fields: dict[str, type]) -> list[str]:
    errors = []
    if missing := [f for f in fields if f not in record]:
        errors.append(f"missing field(s) {', '.join(missing)}")
    if unknown := [f for f in record if f not in fields]:
        errors.append(f"unknown field(s) {', '.join(unknown)}")
    for field, kind in fields.items():
        # bool is a kind of int in Python, so an exact type is needed.
        if field in record and type(record[field]) is not kind:
            errors.append(f"{field} must be {kind.__name__}, not {type(record[field]).__name__}")
    return errors


def _point_errors(record: dict) -> list[str]:
    return [
        f"{kind} point {number} needs exactly {', '.join(POINT_KEYS)}, all filled in"
        for kind in KINDS
        for number, point in enumerate(record[kind], start=1)
        if not isinstance(point, dict)
        or set(point) != set(POINT_KEYS)
        or not all(isinstance(value, str) and value.strip() for value in point.values())
    ]


def _version_errors(record: dict) -> list[str]:
    good = record["version"] == DRAFT or VERSION.match(record["version"])
    return [] if good else ["version must be draft or a number like 2.0"]


def question_errors(question: dict) -> list[str]:
    if errors := _type_errors(question, FIELDS):
        return errors
    errors = _point_errors(question) + _version_errors(question)
    if (question["set"], question["part"]) not in WANTED:
        errors.append("set and part must be 1 tuning, 1 final or 2 final")
    if not re.fullmatch(rf"C{question['set']}-\d{{3}}", question["id"]):
        errors.append(f"id must look like C{question['set']}-001")
    if not question["question"].strip():
        errors.append("question is empty")
    if question["answerable"]:
        if not question["needed"]:
            errors.append("an answerable question needs at least one needed point")
        if question["gap"]:
            errors.append("only an unanswerable question has a gap")
    else:
        if question["needed"] or question["extra"]:
            errors.append("an unanswerable question can't have points")
        if not question["gap"].strip():
            errors.append("an unanswerable question needs a gap saying why it isn't covered")
    return errors


def old_point_errors(record: dict) -> list[str]:
    if errors := _type_errors(record, OLD_POINT_FIELDS):
        return errors
    errors = _point_errors(record) + _version_errors(record)
    if not record["needed"]:
        errors.append("needs at least one needed point")
    return errors


def check_format(questions: list[dict], old_points: list[dict], old_questions: list[dict]) -> dict:
    """Every field is allowed, IDs are unique, and all answerable 1.1 tuning questions have points."""
    failures = []
    for records, find in ((questions, question_errors), (old_points, old_point_errors)):
        failures += [{"id": str(r.get("id", "(no id)")), "reason": reason} for r in records for reason in find(r)]
    ids = Counter(str(r.get("id")) for r in questions + old_points)
    failures += [{"id": id, "reason": "id is used more than once"} for id, count in ids.items() if count > 1]
    wanted = {q["id"] for q in old_questions if q["part"] == "tuning" and q["answerable"]}
    given = {str(r.get("id")) for r in old_points}
    failures += [{"id": id, "reason": "old tuning question has no points"} for id in sorted(wanted - given)]
    failures += [{"id": id, "reason": "not an answerable 1.1 tuning question"} for id in sorted(given - wanted)]
    return {"failures": failures}


# --- Sections and paragraphs -------------------------------------------------------


def points(record: dict, kinds: tuple[str, ...] = KINDS) -> list[tuple[str, int, dict]]:
    return [(kind, number, point) for kind in kinds for number, point in enumerate(record[kind], start=1)]


def section_key(point: dict) -> tuple[str, str, str]:
    return (point["doc_id"], point["chapter"], point["section"])


def needed_sections(question: dict) -> list[tuple[str, str, str]]:
    """The sections named in the needed points, without repeats (R5 uses these)."""
    return list(dict.fromkeys(section_key(point) for point in question["needed"]))


def paragraphs(section: str, text: str) -> dict[str, str]:
    """The section's text by paragraph number.

    Text before the first number, and all of a section that has no numbers, is kept
    under the section's own name. "Appendix A" has paragraphs A.1, A.2 and so on.
    """
    prefix = re.escape(section.removeprefix("Appendix "))
    label = re.compile(rf"^[^\w\n]*({prefix}(?:\.\d+)+)(?![\w])", re.M)
    found = list(label.finditer(text))
    parts = {section: text[: found[0].start()] if found else text}
    for match, following in zip(found, [*found[1:], None]):
        body = text[match.start() : following.start() if following else None]
        parts[match[1]] = parts.get(match[1], "") + "\n" + body
    return parts


def paragraph_lookup(chunks_by_set: dict[int, list[dict]]) -> dict[tuple[str, str, str], dict[str, str]]:
    return {
        key: paragraphs(key[2], text)
        for chunks in chunks_by_set.values()
        for key, text in section_texts_by_key(chunks).items()
    }


def check_paragraphs(records: list[dict], chunks_by_set: dict[int, list[dict]]) -> dict:
    """R3: every point names a real section in its question's set, and a paragraph inside it."""
    lookup = paragraph_lookup(chunks_by_set)
    documents = {n: {c["doc_id"] for c in chunks} for n, chunks in chunks_by_set.items()}
    failures = []
    for record in records:
        for kind, number, point in points(record):
            key = section_key(point)
            if point["section"] == UNKNOWN:
                reason = "section is unknown"
            elif key not in lookup:
                reason = "no chunk has this document, chapter and section"
            elif point["doc_id"] not in documents.get(record.get("set", 1), set()):
                reason = "the document is in the other set"
            elif not lookup[key].get(point["paragraph"], "").strip():
                reason = f"paragraph {point['paragraph']} isn't in section {point['section']}"
            else:
                continue
            failures.append({"id": record["id"], "point": f"{kind} {number}", "reason": reason})
    return {"failures": failures}


# --- Counts, repeats and wording -----------------------------------------------------


def check_counts(questions: list[dict], part: str | None = None) -> dict:
    """R1 and R2: how many questions, and at least half needing two or more sections."""
    columns, failures = {}, []
    for (number, column_part), wanted in WANTED.items():
        if part and column_part != part:
            continue
        name = f"Set {number} {column_part}"
        own = [q for q in questions if (q["set"], q["part"]) == (number, column_part)]
        answerable = [q for q in own if q["answerable"]]
        counts = (len(answerable), len(own) - len(answerable))
        several = sum(len(needed_sections(q)) >= 2 for q in answerable)
        columns[name] = {"answerable": counts[0], "unanswerable": counts[1], "two_or_more_sections": several}
        for kind, count, target in zip(("answerable", "unanswerable"), counts, wanted):
            if abs(count - target) > COUNT_MARGIN:
                failures.append({"id": name, "reason": f"{count} {kind} questions, wanted {target} give or take {COUNT_MARGIN}"})
        if several * 2 < len(answerable):
            failures.append({"id": name, "reason": f"{several} of {len(answerable)} answerable questions need two or more sections, wanted at least half"})
    return {"columns": columns, "failures": failures}


def _rules_of(question: dict) -> set[tuple[str, str, str]]:
    """Which rules a new question asks for: the paragraphs of its needed points."""
    return {(p["doc_id"], p["chapter"], p["paragraph"]) for p in question["needed"]}


def _rules_of_old(question: dict) -> set[tuple[str, str, str]]:
    """The same for a 1.1 question. Set 2 has no paragraphs there, so whole sections are used."""
    rules = set()
    for section in question["sections"]:
        prefix = section["section"].removeprefix("Appendix ") + "."
        own = [p for p in question["paragraphs"] if p.startswith(prefix)]
        rules |= {(section["doc_id"], section["chapter"], p) for p in own or [section["section"]]}
    return rules


def check_repeats(questions: list[dict], old_questions: list[dict]) -> dict:
    """R1: no question repeats an earlier one, or asks only for rules that one already asks for.

    Earlier means test set 1.1 and the new questions before it, so a final question
    can't repeat a tuning one. A partly shared rule is flagged for the user's review.
    """
    failures, flagged = [], []
    earlier = [(q["id"], q["set"], tokens(q["question"]), _rules_of_old(q), True) for q in old_questions]
    for question in questions:
        words, rules = tokens(question["question"]), _rules_of(question)
        sections = set(needed_sections(question))
        for id, number, other_words, other_rules, is_old in earlier:
            if number != question["set"]:
                continue
            pair = {"ids": [question["id"], id]}
            if words == other_words:
                failures.append({**pair, "reason": "same question text"})
            # Whole sections are compared with 1.1's Set 2 questions, paragraphs everywhere else.
            own = sections if is_old and number == 2 else rules
            if not own or not other_rules:
                continue
            if own <= other_rules or (not is_old and other_rules <= own):
                failures.append({**pair, "reason": "asks for the same rule"})
            elif own & other_rules:
                flagged.append({**pair, "reason": "shares a rule; keep or rewrite in review"})
        earlier.append((question["id"], question["set"], words, rules, False))
    return {"failures": failures, "flagged": flagged}


def check_copied(questions: list[dict], chunks_by_set: dict[int, list[dict]]) -> dict:
    """No question shares 6 words in a row with a section behind any of its points."""
    shaped = [{**q, "sections": q["needed"] + q["extra"]} for q in questions]
    return check_wording(shaped, chunks_by_set)


# --- Evidence and review ---------------------------------------------------------------


def load_review(path: Path = REVIEW) -> dict[tuple[str, str, int], dict]:
    if not path.exists():
        return {}
    rows = {}
    with path.open(newline="", encoding="utf-8") as file:
        for line, row in enumerate(csv.DictReader(file), start=2):
            try:
                key = (row["question_id"], row["kind"], int(row["number"]))
            except (KeyError, TypeError, ValueError):
                raise old_format.QuestionFileError(f"{path.name} line {line}: needs question_id, kind and a whole number")
            if key in rows:
                raise old_format.QuestionFileError(f"{path.name} line {line}: a second row for {key}")
            rows[key] = {name: value or "" for name, value in row.items() if name}
    return rows


def uncleared_documents(path: Path = SOURCES) -> set[str]:
    with path.open(encoding="utf-8", newline="") as file:
        return {row["doc_id"] for row in csv.DictReader(file) if not row["publish"].startswith("checked")}


def review_items(questions: list[dict], old_points: list[dict]) -> list[tuple[str, str, int, str]]:
    """Everything the user reviews: each new question, and each point, new or old."""
    items = [(q["id"], "question", 1, q["question"]) for q in questions]
    return items + [(r["id"], kind, n, p["text"]) for r in questions + old_points for kind, n, p in points(r)]


def check_evidence(
    records: list[dict], chunks_by_set: dict[int, list[dict]], review: dict, uncleared: set[str]
) -> dict:
    """R4: the quoted policy sentence is in the paragraph that each point names."""
    lookup, failures = paragraph_lookup(chunks_by_set), []
    for record in records:
        for kind, number, point in points(record):
            quoted = tokens(review.get((record["id"], kind, number), {}).get("evidence", ""))
            text = tokens(lookup.get(section_key(point), {}).get(point["paragraph"], ""))
            if len(quoted) < MIN_EVIDENCE_WORDS:
                reason = f"no policy sentence of at least {MIN_EVIDENCE_WORDS} words in the review record"
            elif point["doc_id"] in uncleared and len(quoted) > MAX_UNCLEARED_WORDS:
                reason = f"quotes over {MAX_UNCLEARED_WORDS} words from a document not cleared for publishing"
            elif f" {' '.join(quoted)} " not in f" {' '.join(text)} ":
                reason = f"the quoted sentence isn't in paragraph {point['paragraph']}"
            else:
                continue
            failures.append({"id": record["id"], "point": f"{kind} {number}", "reason": reason})
    return {"failures": failures}


def check_review(questions: list[dict], old_points: list[dict], review: dict) -> dict:
    """R4: the user reviewed every question and point, as it is worded now."""
    failures, items = [], review_items(questions, old_points)
    for id, kind, number, text in items:
        row = review.get((id, kind, number), {})
        if row.get("reviewed_by") != "user" or not row.get("date"):
            reason = "not reviewed by the user"
        elif row.get("text") != text:
            reason = "changed since the user reviewed it"
        else:
            continue
        failures.append({"id": id, "item": f"{kind} {number}", "reason": reason})
    return {"reviewed": len(items) - len(failures), "items": len(items), "failures": failures}


def check_gaps(questions: list[dict], chunks_by_set: dict[int, list[dict]], review: dict) -> dict:
    """R4: a search for each unanswerable question's terms finds nothing that wasn't cleared by hand."""
    rows = {q["id"]: review.get((q["id"], "question", 1), {}) for q in questions}
    return check_not_covered([{**q, "gap_id": ""} for q in questions], chunks_by_set, {}, rows)


# --- Everything together -----------------------------------------------------------------


def files_sha256(*paths: Path) -> str:
    """One checksum for both question files, so a change to either counts as a change."""
    return hashlib.sha256("".join(hashlib.sha256(p.read_bytes()).hexdigest() for p in paths).encode()).hexdigest()


def run_checks(
    questions: list[dict],
    old_points: list[dict],
    old_questions: list[dict],
    chunks_by_set: dict[int, list[dict]],
    review: dict,
    uncleared: set[str],
    part: str | None = None,
) -> dict[str, dict]:
    """Every check except freezing. The rest are skipped until the format is right."""
    checks = {"format": check_format(questions, old_points, old_questions)}
    if not checks["format"]["failures"]:
        records = questions + old_points
        if part:
            questions = [q for q in questions if q["part"] == part]
            records = questions + old_points
        checks |= {
            "R1_R2_counts": check_counts(questions, part),
            "R1_repeats": check_repeats(questions, old_questions),
            "R3_paragraphs": check_paragraphs(records, chunks_by_set),
            "copied_wording": check_copied(questions, chunks_by_set),
            "R4_evidence": check_evidence(records, chunks_by_set, review, uncleared),
            "R4_not_covered": check_gaps(questions, chunks_by_set, review),
            "R4_reviewed": check_review(questions, old_points, review),
        }
    return {name: {"passed": not result["failures"], **result} for name, result in checks.items()}


def main(
    part: str | None = None,
    questions_file: Path = QUESTIONS,
    old_points_file: Path = OLD_POINTS,
    review_file: Path = REVIEW,
    changelog: Path = CHANGELOG,
    report_file: Path = REPORT,
    chunk_files: dict[int, Path] = CHUNK_FILES,
    old_questions_file: Path = old_format.QUESTIONS,
    sources: Path = SOURCES,
) -> int:
    if not all(path.exists() for path in chunk_files.values()):
        print("Stopped: run `uv run python -m policylens.ingestion` first", file=sys.stderr)
        return 1
    try:
        questions, old_points = old_format.load(questions_file), old_format.load(old_points_file)
        review = load_review(review_file)
        previous = json.loads(report_file.read_text(encoding="utf-8"))["frozen"] if report_file.exists() else None
    # An unreadable report stops the check, because it holds the record of what was frozen.
    except (OSError, KeyError, json.JSONDecodeError, old_format.QuestionFileError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1

    chunks_by_set = {number: load_chunks(path) for number, path in chunk_files.items()}
    old_questions = old_format.load(old_questions_file)
    checks = run_checks(questions, old_points, old_questions, chunks_by_set, review, uncleared_documents(sources), part)
    checksum = files_sha256(questions_file, old_points_file)
    freeze, record = check_frozen(questions + old_points, checksum, previous, changelog_versions(changelog))
    checks["R4_frozen"] = freeze
    passed = all(result["passed"] for result in checks.values())
    # Only a full check that passes can freeze a version. Anything else keeps the old record.
    record = record if passed and part is None else previous
    report = {
        "run_date": date.today().isoformat(),
        **git_state(),
        "part": part or "all",
        "passed": passed,
        "checks": checks,
        "frozen": record,
        "files": {
            "questions_and_points_sha256": checksum,
            **{f"chunks_set{n}_sha256": hashlib.sha256(p.read_bytes()).hexdigest() for n, p in chunk_files.items()},
        },
    }
    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Questions: {len(questions)}, old tuning questions with points: {len(old_points)}")
    for name, result in checks.items():
        print(f"  {name}: {'passed' if result['passed'] else 'FAILED'}")
        for failure in result["failures"]:
            print(f"    {describe(failure)}")
        for flag in result.get("flagged", []):
            print(f"    flagged: {describe(flag)}")
    print(f"Frozen version: {record['version'] if record else 'none yet'}")
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check the 009 questions")
    parser.add_argument("--part", choices=["tuning"], help="check only the tuning questions, without freezing")
    sys.exit(main(parser.parse_args().part))
