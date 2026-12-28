"""007 T9: the report's numbers, worked out again from the saved run."""

import json

from policylens.search.embeddings import ROOT
from scripts.ui.visit import problems

RESULTS = ROOT / "eval/results/007-react-ui"
NAME = "2026-12-28-222045-f1c6992-visits"
RECORD = json.loads((RESULTS / f"{NAME}.json").read_text(encoding="utf-8"))
ENTRIES, TESTS = RECORD["entries"], RECORD["page_tests"]
REPORT = (RESULTS / "report.md").read_text(encoding="utf-8")


def test_the_run_is_complete_traceable_and_a_laptop_result():
    assert problems(RECORD) == [] and len(ENTRIES) == 10
    assert RECORD["complete"] is True and RECORD["run"]["uncommitted_changes"] is False
    assert RECORD["run"]["git_commit"].startswith("f1c6992") and NAME in REPORT
    assert RECORD["what"].startswith("LAPTOP RESULT") and "laptop results" in REPORT
    assert "sk-" not in json.dumps(RECORD)
    assert len(list((RESULTS / NAME).glob("*-answer.png"))) == 10


def test_every_metric_is_next_to_its_target():
    whole = [one for one in ENTRIES if "error" not in one and not one["differences"] and one["citations_opened"] == one["citations"]]
    slowest = max(one["milliseconds_added"] for one in ENTRIES)
    rows = [
        (f"{len(whole)} of 10", "10 of 10", len(whole) == 10),
        (f"{TESTS['accessibility_failures']} in {TESTS['accessibility_checks']} checks", "0", TESTS["accessibility_failures"] == 0),
        (f"{slowest} ms", "100 ms or less", slowest <= 100),
        (f"{TESTS['slowest_reaction_ms']} ms", "100 ms or less", TESTS["slowest_reaction_ms"] <= 100),
        (f"{TESTS['first_view_bytes'] / 1000:.1f} KB", "300 KB or less", TESTS["first_view_bytes"] <= 300_000),
    ]
    for result, target, met in rows:
        assert met and f"| {result} | {target} | Yes |" in REPORT
    assert f"slowest of {TESTS['reactions_measured']} in" in REPORT


def test_the_visits_cost_and_patterns_in_the_report():
    for one in ENTRIES:
        opened = f"{one['citations_opened']} of {one['citations']}" if one["citations"] else "none to open"
        assert f"| {one['number']} | {one['question']} | {one['outcome']} | {opened} | {one['seconds']} |" in REPORT
        assert one["earlier_error"] is None and one["attempts"] == 1
    assert [one["number"] for one in ENTRIES if one["cites_a_table"]] == [5, 6]
    assert [one["number"] for one in ENTRIES if one["cites_an_old_policy"]] == [7]
    seconds = [one["seconds"] for one in ENTRIES]
    assert f"took {min(seconds)} to {max(seconds)} seconds" in REPORT and seconds.index(max(seconds)) == 0
    first_run = json.loads((RESULTS / "spending.json").read_text())["runs"][0]
    assert round(sum(one["cost_usd"] for one in ENTRIES), 6) == round(first_run["cost_usd"], 6)
    assert f"${first_run['cost_usd']:.4f}, of the $0.25 limit" in REPORT
