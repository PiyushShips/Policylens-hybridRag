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


# --- Answer key and versions (T4) ------------------------------------------------

FACTS = ROOT / "data/synthetic/reference/facts.csv"
CURRENT, SUPERSEDED = "current", "superseded"


def load_rules(path: Path = FACTS) -> dict[str, dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return {row["rule_id"]: row for row in csv.DictReader(f)}


def exception_cases(path: Path = PLANTED_CASES) -> list[dict]:
    """Each planted exception: the general rule first, then the exception to it."""
    with path.open(newline="", encoding="utf-8") as f:
        return [row for row in csv.DictReader(f) if row["type"] == "exception"]


def contains(text: str, value: str) -> bool:
    """Whole-value match, any case, so "5 days" isn't found inside "25 days"."""
    flat = " ".join(text.split())
    return re.search(rf"(?<![\w.]){re.escape(value)}(?!\w)", flat, re.I) is not None


def check_answer_key(questions: list[dict], rules: dict[str, dict]) -> dict:
    """R7: each rule's section is a correct section, and the answer states its value.

    A rule's section is a paragraph such as 3.2. Set 1 chunks are whole sections,
    so 3.2 belongs to section 3, as in `scripts/ingestion/check_rules.py`.
    """
    failures = []
    checked = [q for q in questions if q["set"] == 1 and q["rule_ids"]]
    for question in checked:
        cited = {(s["doc_id"], s["section"]) for s in question["sections"] if s["chapter"] == "none"}
        for rule_id in question["rule_ids"]:
            rule = rules.get(rule_id)
            if rule is None:
                failures.append({"id": question["id"], "rule": rule_id, "reason": "rule is not in facts.csv"})
                continue
            section = rule["section"].split(".")[0]
            if (rule["policy_id"], section) not in cited:
                failures.append({"id": question["id"], "rule": rule_id,
                                 "reason": f"sections don't include {rule['policy_id']} section {section}"})
            if not contains(question["answer"], rule["value"]):
                failures.append({"id": question["id"], "rule": rule_id,
                                 "reason": f"answer doesn't state the value {rule['value']!r}"})
    passed = len({q["id"] for q in checked} - {f["id"] for f in failures})
    return {"questions": len(checked), "agree": passed, "failures": failures}


def document_status(chunks_by_set: dict[int, list[dict]]) -> dict[tuple[int, str], str]:
    return {(number, c["doc_id"]): c["status"] for number, chunks in chunks_by_set.items() for c in chunks}


def names_group(text: str, group: str) -> bool:
    """The group as whole words, any case, singular or plural: "new starters" names "new starter"."""
    words = r"\s+".join(re.escape(word) for word in group.split())
    return re.search(rf"(?<!\w){words}s?(?!\w)", text, re.I) is not None


def check_versions_and_exceptions(
    questions: list[dict],
    chunks_by_set: dict[int, list[dict]],
    rules: dict[str, dict],
    cases: list[dict],
) -> dict:
    """R8: exception questions use the exception rule; version questions cite the right version.

    Current-version questions cite only current documents and old-version
    questions only superseded ones, in both sets. Exceptions are checked in Set 1,
    where the answer key lists them.
    """
    status = document_status(chunks_by_set)
    exception_rules = {case["second_rule"] for case in cases}
    general_rules = {case["first_rule"] for case in cases}
    failures = []
    for question in questions:
        kind, qid = question["type"], question["id"]
        if kind in ("current-version", "old-version"):
            wanted = CURRENT if kind == "current-version" else SUPERSEDED
            wrong = [s["doc_id"] for s in question["sections"] if status.get((question["set"], s["doc_id"])) != wanted]
            if wrong:
                failures.append({"id": qid, "reason": f"{kind} question cites a document that isn't {wanted}", "documents": wrong})
        if kind == "exception" and question["set"] == 1:
            used = [rules[r] for r in question["rule_ids"] if r in exception_rules and r in rules]
            if not used:
                reason = ("uses only the general rule" if set(question["rule_ids"]) & general_rules
                          else "names no exception rule from planted-cases.csv")
                failures.append({"id": qid, "reason": reason})
                continue
            groups = sorted({rule["applies_to"] for rule in used})
            if all(group == "all" for group in groups):
                failures.append({"id": qid, "reason": "the answer key gives no group for this exception"})
            elif not any(names_group(question["question"], group) for group in groups if group != "all"):
                failures.append({"id": qid, "reason": f"question doesn't name who the exception is for: {', '.join(groups)}"})
    return {"failures": failures}


# --- Also-acceptable sections (T8a, R18) -------------------------------------------

CONFIRMED = "R18 confirmed"  # written into the hand-review note when the user confirms


def section_key(section: dict) -> tuple[str, str, str]:
    return (section["doc_id"], section["chapter"], section["section"])


def section_ref(key: tuple[str, str, str]) -> str:
    """How a section is written in `rejected_alternatives`: "HR-13 | none | Appendix A"."""
    return " | ".join(key)


def parse_refs(value: str) -> set[tuple[str, str, str]]:
    refs = set()
    for item in split_terms(value):
        parts = tuple(part.strip() for part in item.split("|"))
        if len(parts) == 3:
            refs.add(parts)
    return refs


def section_texts_by_key(chunks: list[dict]) -> dict[tuple[str, str, str], str]:
    """All the text of each known section, with the parts of a split section joined."""
    texts = {}
    for chunk in chunks:
        if chunk["section"] != UNKNOWN:
            key = (chunk["doc_id"], chunk["chapter"], chunk["section"])
            texts[key] = texts.get(key, "") + "\n" + chunk["text"]
    return texts


def alternative_candidates(question: dict, texts: dict, rules: dict[str, dict]) -> list[tuple[str, str, str]]:
    """Other sections of the same policies that state every one of the question's rule values."""
    question_rules = [rules[r] for r in question["rule_ids"] if r in rules]
    if not question_rules:
        return []
    policies = {rule["policy_id"] for rule in question_rules}
    own = {section_key(s) for s in question["sections"]}
    return sorted(
        key
        for key, text in texts.items()
        if key[0] in policies and key not in own and all(contains(text, rule["value"]) for rule in question_rules)
    )


def check_also_acceptable(
    questions: list[dict],
    chunks_by_set: dict[int, list[dict]],
    rules: dict[str, dict],
    review: dict[str, dict],
) -> dict:
    """R18: also-acceptable sections exist and aren't correct sections; every candidate is settled.

    Candidates are found for Set 1 questions with rule IDs. Each must be in the
    question's `also_acceptable` list or in `rejected_alternatives` in the hand review.
    Questions with either list need the user's confirmation in the hand-review note.
    """
    texts = {n: section_texts_by_key(chunks) for n, chunks in chunks_by_set.items()}
    failures, candidates, unconfirmed = [], [], []
    for question in questions:
        qid, row = question["id"], review.get(question["id"], {})
        accepted = {section_key(s) for s in question["also_acceptable"]}
        rejected = parse_refs(row.get("rejected_alternatives", ""))
        known = texts.get(question["set"], {})
        for key in sorted(accepted):
            if key[2] == UNKNOWN:
                failures.append({"id": qid, "section": section_ref(key), "reason": "also-acceptable section is unknown"})
            elif key not in known:
                failures.append({"id": qid, "section": section_ref(key), "reason": "no chunk has this also-acceptable section"})
            if key in {section_key(s) for s in question["sections"]}:
                failures.append({"id": qid, "section": section_ref(key), "reason": "also-acceptable section is already a correct section"})
        found = alternative_candidates(question, known, rules) if question["set"] == 1 else []
        for key in found:
            settled = "accepted" if key in accepted else "rejected" if key in rejected else "unsettled"
            candidates.append({"id": qid, "section": section_ref(key), "settled": settled})
            if settled == "unsettled":
                failures.append({"id": qid, "section": section_ref(key), "reason": "candidate not settled in also_acceptable or rejected_alternatives"})
        if (accepted or rejected) and CONFIRMED not in row.get("note", ""):
            unconfirmed.append(qid)
    for qid in unconfirmed:
        failures.append({"id": qid, "reason": "also-acceptable or rejected sections not yet confirmed by the user"})
    settled = sum(c["settled"] != "unsettled" for c in candidates)
    return {
        "candidates": candidates,
        "settled": settled,
        "accepted": sum(len(q["also_acceptable"]) for q in questions),
        "failures": failures,
    }
