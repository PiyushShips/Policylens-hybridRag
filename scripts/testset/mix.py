"""R1-R5: count the questions by set, type, policy and document, against the spec's targets.

These are progress counts while batches are still being written, so a target
that isn't met yet is flagged, not failed. All numbers below are from the spec,
and those marked "proposed" there can change only in the spec first.
"""

import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POLICIES = ROOT / "data/synthetic/reference/policies.csv"

SET_TOTALS = {1: 120, 2: 30}  # R1, from the plan ("about")
ANSWERABLE = {1: 100, 2: 25}  # R1, proposed
UNANSWERABLE = {1: 20, 2: 5}  # R1, proposed
TOTAL_MARGIN = 5
UNANSWERABLE_RANGE = (20, 30)  # R1, from the plan
MIN_POLICIES_COVERED = 30  # R2, proposed, of the 35 current Set 1 policies
MAX_PER_POLICY = 8  # R2, proposed
SET2_MIN_PER_DOCUMENT = 2  # R3, proposed
TIME_AND_LEAVE = "gsa-time-and-leave"
TIME_AND_LEAVE_MIN_CHAPTERS = 3  # R3, proposed
TYPE_TARGETS = {  # R4, proposed
    "fact": 50,
    "exception": 20,
    "current-version": 8,
    "old-version": 4,
    "two-sections": 10,
    "process": 8,
}
TYPE_MARGIN = 3
MIN_FROM_GAPS = 15  # R5


def current_policies(path: Path = POLICIES) -> list[str]:
    with path.open(newline="", encoding="utf-8") as f:
        return [row["policy_id"] for row in csv.DictReader(f) if row["status"] == "current"]


def within(value: int, target: int, margin: int) -> bool:
    return abs(value - target) <= margin


def per_document(questions: list[dict]) -> Counter:
    """Answerable questions per document. A two-document question counts for both."""
    counts = Counter()
    for question in questions:
        if question["answerable"]:
            counts.update({s["doc_id"] for s in question["sections"]})
    return counts


def mix_report(questions: list[dict], policies: list[str], set2_documents: list[str]) -> dict:
    by_set = {n: [q for q in questions if q["set"] == n] for n in (1, 2)}
    flags = []

    # R1
    r1 = {}
    for n, items in by_set.items():
        answerable = sum(q["answerable"] for q in items)
        r1[f"set{n}"] = {"total": len(items), "answerable": answerable, "unanswerable": len(items) - answerable}
        for key, target in (("total", SET_TOTALS[n]), ("answerable", ANSWERABLE[n]), ("unanswerable", UNANSWERABLE[n])):
            if not within(r1[f"set{n}"][key], target, TOTAL_MARGIN):
                flags.append(f"R1: Set {n} {key} is {r1[f'set{n}'][key]}, target {target} ±{TOTAL_MARGIN}")
    low, high = UNANSWERABLE_RANGE
    unanswerable_total = r1["set1"]["unanswerable"] + r1["set2"]["unanswerable"]
    if not low <= unanswerable_total <= high:
        flags.append(f"R1: {unanswerable_total} unanswerable in total, target {low}-{high}")

    # R2
    set1_counts = per_document(by_set[1])
    covered = [p for p in policies if set1_counts[p]]
    if len(covered) < MIN_POLICIES_COVERED:
        flags.append(f"R2: {len(covered)} of {len(policies)} current policies have a question, target at least {MIN_POLICIES_COVERED}")
    for doc, count in sorted(set1_counts.items()):
        if count > MAX_PER_POLICY:
            flags.append(f"R2: {doc} has {count} questions, more than {MAX_PER_POLICY}")

    # R3
    set2_counts = per_document(by_set[2])
    for doc in set2_documents:
        if set2_counts[doc] < SET2_MIN_PER_DOCUMENT:
            flags.append(f"R3: {doc} has {set2_counts[doc]} answerable questions, target at least {SET2_MIN_PER_DOCUMENT}")
    chapters = {
        s["chapter"]
        for q in by_set[2]
        if q["answerable"]
        for s in q["sections"]
        if s["doc_id"] == TIME_AND_LEAVE
    }
    if len(chapters) < TIME_AND_LEAVE_MIN_CHAPTERS:
        flags.append(f"R3: Time and Leave questions come from {len(chapters)} chapters, target at least {TIME_AND_LEAVE_MIN_CHAPTERS}")

    # R4
    set1_types = Counter(q["type"] for q in by_set[1])
    for kind, target in TYPE_TARGETS.items():
        if not within(set1_types[kind], target, TYPE_MARGIN):
            flags.append(f"R4: Set 1 has {set1_types[kind]} {kind} questions, target {target} ±{TYPE_MARGIN}")

    # R5
    set1_unanswerable = [q for q in by_set[1] if not q["answerable"]]
    from_gaps = sum(q["gap_id"].startswith("G") for q in set1_unanswerable)
    unlabelled = [q["id"] for q in set1_unanswerable if not q["gap_id"]]
    if from_gaps < MIN_FROM_GAPS:
        flags.append(f"R5: {from_gaps} Set 1 unanswerable questions come from planted gaps, target at least {MIN_FROM_GAPS}")
    for qid in unlabelled:
        flags.append(f"R5: {qid} names no gap ID and isn't marked near miss")

    return {
        "counts": {
            "R1_by_set": r1,
            "by_part": {f"set{n}": dict(Counter(q["part"] for q in items)) for n, items in by_set.items()},
            "by_type": {f"set{n}": dict(Counter(q["type"] for q in items)) for n, items in by_set.items()},
            "R2_set1_by_policy": {p: set1_counts[p] for p in policies},
            "R3_set2_by_document": {d: set2_counts[d] for d in set2_documents},
            "R3_time_and_leave_chapters": sorted(chapters),
            "R5_from_gaps": from_gaps,
            "by_writer": dict(Counter(q["written_by"] for q in questions)),
            "by_style": dict(Counter(q["style"] for q in questions)),
        },
        "targets_met": not flags,
        "flags": flags,
    }
