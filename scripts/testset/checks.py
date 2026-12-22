"""Checks that compare the questions with the chunks.

T1 adds R6. Later tasks add R7-R12 here.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHUNK_FILES = {1: ROOT / "data/chunks/set1.jsonl", 2: ROOT / "data/chunks/set2.jsonl"}
UNKNOWN = "unknown"


def load_chunks(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def known_sections(chunks: list[dict]) -> set[tuple[str, str, str]]:
    """Every (document, chapter, section) that a chunk belongs to, without "unknown"."""
    return {
        (chunk["doc_id"], chunk["chapter"], chunk["section"])
        for chunk in chunks
        if chunk["section"] != UNKNOWN
    }


def check_sections(questions: list[dict], chunks_by_set: dict[int, list[dict]]) -> dict:
    """R6: every correct section matches at least one chunk in the question's set.

    The chapter must match too, so "section 3.1" in one GSA chapter never stands
    in for "section 3.1" in another. A section named "unknown" never passes.
    """
    known = {number: known_sections(chunks) for number, chunks in chunks_by_set.items()}
    failures = []
    answerable = [q for q in questions if q["answerable"]]
    for question in answerable:
        for section in question["sections"]:
            key = (section["doc_id"], section["chapter"], section["section"])
            if section["section"] == UNKNOWN:
                reason = "section is unknown"
            elif key not in known.get(question["set"], set()):
                reason = "no chunk has this document, chapter and section"
            else:
                continue
            failures.append({"id": question["id"], "section": section, "reason": reason})
    found = len({q["id"] for q in answerable} - {f["id"] for f in failures})
    return {"questions": len(answerable), "all_sections_found": found, "failures": failures}
