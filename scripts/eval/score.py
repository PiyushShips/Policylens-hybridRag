"""Score ranked search results against the test set.

Nothing here knows which search produced the results, so every version is scored
in the same way. A result is a (chunk ID, score) pair, best first. The rules are
R7-R11 in `specs/003-baseline/spec.md`.
"""

from collections import defaultdict
from collections.abc import Iterable
from fractions import Fraction

from policylens.ingestion.report import share
from scripts.testset.checks import UNKNOWN, section_key

RECALL_TOP = 5
MRR_TOP = 10
GROUPS = {"set1_final": (1, "final"), "set1_tuning": (1, "tuning"), "set2": (2, "final")}

Results = list[tuple[str, float]]


def score_question(question: dict, results: Results, chunks: dict[str, dict]) -> dict:
    """One line for the result file. `chunks` finds a chunk's details by its ID."""
    results = results[:MRR_TOP]
    line = {"id": question["id"], "scored": question["answerable"], "results": [list(result) for result in results]}
    if not question["answerable"]:
        return {**line, "first_hit": None, "hit_at_5": None, "all_found_at_5": None}

    correct = {section_key(section) for section in question["sections"]}
    accepted = correct | {section_key(section) for section in question["also_acceptable"]}
    found = [section_key(chunks[chunk_id]) for chunk_id, _ in results]
    first_hit = next(
        (rank for rank, key in enumerate(found, start=1) if key in accepted and key[2] != UNKNOWN), None
    )
    return {
        **line,
        "first_hit": first_hit,
        "hit_at_5": first_hit is not None and first_hit <= RECALL_TOP,
        # Also-acceptable sections don't count here (R8).
        "all_found_at_5": correct <= set(found[:RECALL_TOP]),
    }


def older_version_above(question: dict, line: dict, chunks: dict[str, dict]) -> bool:
    """Is a superseded version of the right document above the first hit, or in the list with no hit?

    An older version's ID is the current one's plus an ending: HR-01-OLD for HR-01.
    """
    endings = tuple(f"{section['doc_id']}-" for section in question["sections"])
    above = line["results"][: line["first_hit"] - 1] if line["first_hit"] else line["results"]
    return any(
        chunks[chunk_id]["status"] == "superseded" and chunks[chunk_id]["doc_id"].startswith(endings)
        for chunk_id, _ in above
    )


def averages(lines: Iterable[dict]) -> dict:
    """Recall@5 and MRR, worked out only from the saved lines. Both are rounded down to 4 decimals."""
    lines = list(lines)
    hits = sum(line["hit_at_5"] for line in lines)
    reciprocal = sum((Fraction(1, line["first_hit"]) for line in lines if line["first_hit"]), Fraction(0))
    return {
        "questions": len(lines),
        "hits_at_5": hits,
        # With no questions there is nothing to measure.
        "recall_at_5": share(hits, len(lines)) if lines else None,
        "mrr": share(reciprocal.numerator, reciprocal.denominator * len(lines)) if lines else None,
    }


def group_scores(pairs: list[tuple[dict, dict]], chunks: dict[str, dict]) -> dict:
    """Every score for one set and part. `pairs` holds each scored question with its line."""

    def breakdown(field: str) -> dict:
        grouped = defaultdict(list)
        for question, line in pairs:
            grouped[question[field]].append(line)
        return {value: averages(grouped[value]) for value in sorted(grouped)}

    several = [line for question, line in pairs if len(question["sections"]) > 1]
    all_found = sum(line["all_found_at_5"] for line in several)
    current = [(question, line) for question, line in pairs if question["type"] == "current-version"]
    outranked = [question["id"] for question, line in current if older_version_above(question, line, chunks)]
    return {
        **averages(line for _, line in pairs),
        "all_sections_found": {
            "questions": len(several),
            "all_found": all_found,
            "share": share(all_found, len(several)) if several else None,
        },
        "by_type": breakdown("type"),
        "by_style": breakdown("style"),
        "older_version_above": {"questions": len(current), "count": len(outranked), "ids": outranked},
    }


def score(questions: list[dict], lines: list[dict], chunks: dict[str, dict]) -> dict:
    """Scores for each set and part. There is no number that mixes the two sets (R10)."""
    pairs = [(q, line) for q, line in zip(questions, lines, strict=True) if line["scored"]]
    return {
        name: group_scores([(q, line) for q, line in pairs if (q["set"], q["part"]) == group], chunks)
        for name, group in GROUPS.items()
    }
