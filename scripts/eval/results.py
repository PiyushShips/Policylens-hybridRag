"""Build, check and save the file for one eval run (R12-R14).

A result file holds chunk IDs and never chunk text, because some GSA PDFs aren't
cleared for publishing.
"""

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from scripts.eval.inputs import Inputs
from scripts.eval.score import GROUPS, MRR_TOP, averages, score, score_question


class ResultError(Exception):
    """The results don't add up, so they aren't saved."""


def run_questions(search: Callable[[int, str], list], inputs: Inputs) -> list[dict]:
    """Ask every question and score each one. Results from the wrong set stop the run."""
    chunks = inputs.chunks_by_id
    ids = {number: {chunk["chunk_id"] for chunk in own} for number, own in inputs.chunks_by_set.items()}
    lines = []
    for question in inputs.questions:
        results = search(question["set"], question["question"])[:MRR_TOP]
        found = [chunk_id for chunk_id, _ in results]
        if len(set(found)) != len(found):
            raise ResultError(f"{question['id']}: the search returned the same chunk twice")
        wrong = [chunk_id for chunk_id in found if chunk_id not in ids[question["set"]]]
        if wrong:
            raise ResultError(f"{question['id']}: {wrong[0]} isn't a chunk in Set {question['set']}")
        lines.append(score_question(question, results, chunks))
    return lines


def compare_exact(lines: list[dict], exact_lines: list[dict], inputs: Inputs) -> dict:
    """R5: does the exact calculation give the same scores and the same top 5?"""
    chunks = inputs.chunks_by_id
    ours, exact = (score(inputs.questions, found, chunks) for found in (lines, exact_lines))
    main = {name: {key: exact[name][key] for key in ("recall_at_5", "mrr")} for name in GROUPS}

    def top_5(line: dict) -> list[str]:
        return [chunk_id for chunk_id, _ in line["results"][:5]]

    return {
        "scores_match": all(ours[name][key] == main[name][key] for name in GROUPS for key in main[name]),
        "scores": main,
        "different_top_5": [a["id"] for a, b in zip(lines, exact_lines, strict=True) if top_5(a) != top_5(b)],
    }


def build_record(
    *,
    name: str,
    reason: str,
    git: dict,
    settings: dict,
    database: dict | None,
    inputs: Inputs,
    vectors_sha256: str | None,
    tokens: dict | None,
    lines: list[dict],
    exact_check: dict | None,
    now: datetime,
) -> dict:
    return {
        "run": {"date": now.isoformat(timespec="seconds"), **git, "search": name, "reason": reason},
        "settings": settings,
        "database": database,
        "inputs": {"test_set_version": inputs.version, **inputs.checksums, "vectors_sha256": vectors_sha256},
        "tokens": tokens,
        "scores": score(inputs.questions, lines, inputs.chunks_by_id),
        "exact_check": exact_check,
        "questions": lines,
    }


def check_record(record: dict, questions: list[dict]) -> None:
    """Work the main scores out again from the saved lines, and stop if anything differs."""
    lines = {line["id"]: line for line in record["questions"]}
    if list(lines) != [question["id"] for question in questions]:
        raise ResultError("the result file doesn't have one line for every question")
    for name, group in GROUPS.items():
        own = [lines[q["id"]] for q in questions if (q["set"], q["part"]) == group and q["answerable"]]
        for key, value in averages(own).items():
            if record["scores"][name][key] != value:
                raise ResultError(f"{name} {key} is {record['scores'][name][key]}, but the lines give {value}")


def save(record: dict, folder: Path, now: datetime) -> Path:
    """Write a new file. An earlier one is never overwritten."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{now:%Y-%m-%d-%H%M%S}-{record['run']['git_commit'][:7]}-{record['run']['search']}"
    content = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    number = 1
    while True:
        path = folder / (f"{name}.json" if number == 1 else f"{name}-{number}.json")
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(content)
            return path
        except FileExistsError:
            number += 1
