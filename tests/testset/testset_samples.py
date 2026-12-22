"""Small sample questions and chunks for the test set checks."""

import copy

GSA_CHAPTER = "Chapter 6: Annual Leave"


def section(doc_id, number, chapter="none"):
    return {"doc_id": doc_id, "chapter": chapter, "section": number}


def question(id, type, set=1, sections=None, **changes):
    answerable = type != "unanswerable"
    base = {
        "id": id,
        "set": set,
        "part": "unsplit",
        "type": type,
        "question": f"Sample question {id}?",
        "answerable": answerable,
        "answer": "a sample answer" if answerable else "not covered",
        "sections": sections if sections is not None else ([section("HR-01", "3")] if answerable else []),
        "paragraphs": [],
        "also_acceptable": [],
        "rule_ids": [],
        "gap_id": "" if answerable else "G03",
        "written_by": "claude",
        "style": "normal",
        "version": "draft",
    }
    base.update(changes)
    return base


def one_of_each_type():
    """One valid question of each of the seven types."""
    return [
        question("S1-001", "fact", paragraphs=["3.1"], rule_ids=["HR-01-R01"], answer="25 days a year"),
        question(
            "S1-002",
            "exception",
            paragraphs=["3.2"],
            rule_ids=["HR-01-R02"],
            question="How much leave do staff in India get?",
            answer="21 days a year",
        ),
        question("S1-003", "current-version"),
        question("S1-004", "old-version", sections=[section("HR-01-OLD", "3")]),
        question("S1-005", "two-sections", sections=[section("HR-01", "3"), section("HR-01", "5")]),
        question("S1-006", "process", style="casual", written_by="user"),
        question("S1-007", "unanswerable"),
        question("S2-001", "fact", set=2, sections=[section("gsa-time-and-leave", "3.1", GSA_CHAPTER)]),
        question("S2-002", "unanswerable", set=2, gap_id="near miss"),
    ]


def chunk(doc_id, number, chapter="none", part=1):
    return {
        "chunk_id": f"{doc_id}:{number}:{part}",
        "doc_id": doc_id,
        "chapter": chapter,
        "section": number,
        "status": "superseded" if doc_id.endswith("-OLD") or doc_id.endswith("-2019") else "current",
        "text": "sample text",
    }


CHUNKS = {
    1: [
        chunk("HR-01", "3"),
        chunk("HR-01", "5"),
        chunk("HR-01-OLD", "3"),
    ],
    2: [
        chunk("gsa-time-and-leave", "3.1", GSA_CHAPTER),
        chunk("gsa-time-and-leave", "3.1", GSA_CHAPTER, part=2),
        chunk("gsa-time-and-leave", "unknown", GSA_CHAPTER),
        chunk("gsa-time-and-leave", "3.1", "Chapter 12: Excused Absence/Administrative Leave"),
    ],
}


def chunks():
    return copy.deepcopy(CHUNKS)
