"""Checks that compare the questions with the chunks.

T1 added R6 and T2 added R9, R11 and R12. T4 adds R7 and R8.
"""

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHUNK_FILES = {1: ROOT / "data/chunks/set1.jsonl", 2: ROOT / "data/chunks/set2.jsonl"}
UNKNOWN = "unknown"
NEAR_MISS = "near miss"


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


# --- Wording, duplicates and gap search (T2) -------------------------------------

COPY_RUN = 6  # R11, proposed: this many words in a row shared with a section is a copy
PLANTED_CASES = ROOT / "data/synthetic/reference/planted-cases.csv"


def tokens(text: str) -> list[str]:
    """Lowercase words, ignoring punctuation and Markdown, so "Leave," equals "leave"."""
    return re.findall(r"[^\W_]+", text.lower())


def section_texts(question: dict, chunks: list[dict]) -> list[str]:
    wanted = {(s["doc_id"], s["chapter"], s["section"]) for s in question["sections"]}
    return [c["text"] for c in chunks if (c["doc_id"], c["chapter"], c["section"]) in wanted]


def shared_runs(question_text: str, source_texts: list[str], n: int = COPY_RUN) -> list[str]:
    """Runs of at least n words in a row that the question shares with any source text.

    Overlapping matches are joined, so a copied run of 8 words is listed once.
    """
    words = tokens(question_text)
    grams = set()
    for text in source_texts:
        source = tokens(text)
        grams.update(tuple(source[i : i + n]) for i in range(len(source) - n + 1))
    starts = [i for i in range(len(words) - n + 1) if tuple(words[i : i + n]) in grams]
    runs, current = [], None
    for start in starts:
        if current and start <= current[1]:
            current[1] = start + n
        else:
            current = [start, start + n]
            runs.append(current)
    return [" ".join(words[a:b]) for a, b in runs]


def check_wording(questions: list[dict], chunks_by_set: dict[int, list[dict]]) -> dict:
    """R11: no question shares COPY_RUN or more words in a row with its own sections."""
    failures = []
    for question in questions:
        if not question["answerable"]:
            continue
        texts = section_texts(question, chunks_by_set.get(question["set"], []))
        for run in shared_runs(question["question"], texts):
            failures.append({"id": question["id"], "words": run})
    return {"run_length": COPY_RUN, "failures": failures}


def check_duplicates(questions: list[dict]) -> dict:
    """R12: the same text twice fails. The same sections and answer twice is flagged."""
    failures, flagged = [], []
    by_text, by_target = {}, {}
    for question in questions:
        text_key = (question["set"], " ".join(tokens(question["question"])))
        if text_key in by_text:
            failures.append({"ids": [by_text[text_key], question["id"]], "reason": "same question text"})
        else:
            by_text[text_key] = question["id"]
        # Every unanswerable question has "not covered" and no sections, so only
        # answerable ones can be near-duplicates in this sense.
        if question["answerable"]:
            sections = tuple(sorted((s["doc_id"], s["chapter"], s["section"]) for s in question["sections"]))
            target = (question["set"], sections, " ".join(tokens(question["answer"])))
            by_target.setdefault(target, []).append(question["id"])
    for ids in by_target.values():
        if len(ids) > 1:
            flagged.append({"ids": ids, "reason": "same sections and answer; keep or rewrite in review"})
    return {"failures": failures, "flagged": flagged}


def split_terms(value: str) -> list[str]:
    return [term.strip() for term in value.split(";") if term.strip()]


def gap_terms(path: Path = PLANTED_CASES) -> dict[str, list[str]]:
    """Search words for each planted gap, from the answer key."""
    with path.open(newline="", encoding="utf-8") as f:
        return {row["case_id"]: split_terms(row["search_terms"]) for row in csv.DictReader(f) if row["type"] == "gap"}


def term_pattern(term: str) -> re.Pattern:
    """A whole word or phrase, any case. A trailing * matches any word ending."""
    words = []
    for word in term.split():
        star = word.endswith("*")
        words.append(re.escape(word.rstrip("*")) + (r"\w*" if star else ""))
    return re.compile(r"(?<!\w)" + r"\s+".join(words) + r"(?!\w)", re.I)


def check_not_covered(
    questions: list[dict],
    chunks_by_set: dict[int, list[dict]],
    gaps: dict[str, list[str]],
    review: dict[str, dict],
) -> dict:
    """R9: search every chunk in the set for each unanswerable question's terms.

    Terms come from the planted gap and from the question's hand-review row.
    It passes when every matching chunk has been cleared in the hand review.
    """
    results, failures = [], []
    for question in questions:
        if question["answerable"]:
            continue
        row = review.get(question["id"], {})
        terms = gaps.get(question["gap_id"], []) + split_terms(row.get("search_terms", ""))
        cleared = set(split_terms(row.get("cleared_chunks", "")))
        matches = {}
        for chunk in chunks_by_set.get(question["set"], []):
            found = [t for t in terms if term_pattern(t).search(chunk["text"])]
            if found:
                matches[chunk["chunk_id"]] = found
        uncleared = sorted(set(matches) - cleared)
        results.append({"id": question["id"], "terms": terms, "matches": matches, "cleared": sorted(cleared)})
        if question["gap_id"] and question["gap_id"] not in (NEAR_MISS, "") and question["gap_id"] not in gaps:
            failures.append({"id": question["id"], "reason": f"gap {question['gap_id']} is not in the answer key"})
        elif not terms:
            failures.append({"id": question["id"], "reason": "no search terms"})
        elif uncleared:
            failures.append({"id": question["id"], "reason": "matches not cleared in hand review", "chunks": uncleared})
    return {"searches": results, "failures": failures}
