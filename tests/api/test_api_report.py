"""006 T8: the report's numbers, worked out again from the saved entries in a different way."""

import json

from policylens.answers.model import PRICES
from policylens.api.vectors import PRICE as VECTOR_PRICE
from policylens.search.embeddings import ROOT
from scripts.api.measure import problems
from scripts.testset.questions import load

RESULTS = ROOT / "eval/results/006-api"
RECORD = json.loads((RESULTS / "2026-12-27-144246-58d3c0b-laptop.json").read_text(encoding="utf-8"))
ENTRIES = RECORD["entries"]
REPORT = (RESULTS / "report.md").read_text(encoding="utf-8")


def middle(values):
    ordered = sorted(values)
    return round((ordered[(len(ordered) - 1) // 2] + ordered[len(ordered) // 2]) / 2, 2)


def smallest_that_covers_95(values):
    return next(one for one in sorted(values) if sum(other <= one for other in values) * 100 >= 95 * len(values))


def test_the_run_is_complete_traceable_and_a_laptop_result():
    ids = [question["id"] for question in load() if question["set"] == 1]
    assert len(ids) == len(ENTRIES) == 120
    assert problems(RECORD, ids) == []
    assert RECORD["complete"] is True and RECORD["run"]["uncommitted_changes"] is False
    assert RECORD["what"].startswith("LAPTOP RESULT") and "laptop results" in REPORT
    assert not {"correct", "answer", "score", "claims_text", "question"} & {name for entry in ENTRIES for name in entry}


def test_speed_in_the_report():
    finish = [entry["seconds_to_finish"] for entry in ENTRIES]
    first = [entry["seconds_to_first_claim"] for entry in ENTRIES if entry["claims"]]
    assert f"95th percentile | {middle(finish)}, {smallest_that_covers_95(finish)} |" in REPORT
    assert f"95th percentile | {middle(first)}, {smallest_that_covers_95(first)} |" in REPORT
    assert [entry["id"] for entry in ENTRIES if entry["seconds_to_finish"] >= 4] == ["S1-001"]


def test_cost_failures_and_memory_in_the_report():
    failed = sum("error" in entry for entry in ENTRIES)
    assert f"| {failed} of 120 | At most 1 of 120 | Yes |" in REPORT
    total = sum(entry["cost_usd"] for entry in ENTRIES)
    assert f"${1000 * total / 120:.4f} | About $1 | Yes |" in REPORT
    price = PRICES["gpt-6-luna"]
    answers = sum(entry["input_tokens"] * price.input + entry["output_tokens"] * price.output for entry in ENTRIES) / 1e6
    assert 0 < total - answers < 120 * 200 * VECTOR_PRICE / 1e6  # what is left is the questions' vectors
    assert f"| {RECORD['peak_mb']} MB | 450 MB or less | Yes |" in REPORT and RECORD["peak_mb"] <= 450
    spending = json.loads((RESULTS / "spending.json").read_text())["runs"][:2]
    assert f"${sum(run['cost_usd'] for run in spending):.4f} of the $1 limit" in REPORT


def test_the_patterns_in_the_report():
    outcomes = [entry["outcome"] for entry in ENTRIES]
    counts = [outcomes.count(name) for name in ("answered", "partly answered", "not covered")]
    assert "{} answered, {} partly answered and {} not covered".format(*counts) in REPORT
    gap = lambda many: [  # noqa: E731
        entry["seconds_to_finish"] - entry["seconds_to_first_claim"] for entry in ENTRIES if entry["claims"] and (entry["claims"] > 1) == many
    ]
    assert f"the {len(gap(False))} answers with one claim, it appeared a median of {middle(gap(False))} seconds" in REPORT
    assert f"the {len(gap(True))} with more, the median was {middle(gap(True))} seconds and the most was {max(gap(True)):.2f}" in REPORT
    slow = sorted(ENTRIES, key=lambda entry: -entry["seconds_to_finish"])[1:6]
    tokens = [entry["output_tokens"] for entry in slow]
    assert f"{min(tokens)} to {max(tokens)} output tokens" in REPORT
    assert all(entry["attempts"] == 1 for entry in ENTRIES)
