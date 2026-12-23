"""004 T6: every score in the decision record matches the saved result files."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "eval/results"
DECISION = (ROOT / "docs/decisions/004-search-for-answers.md").read_text(encoding="utf-8")
COMPARISON = json.loads(
    (RESULTS / "004-hybrid/comparison-baseline-to-2026-12-23-150232-595cd98-hybrid.json").read_text(encoding="utf-8")
)
NAMES = {"Set 1 final": "set1_final", "Set 1 tuning": "set1_tuning", "Set 2": "set2"}


def rows(name):
    """The cells of each table row that starts with this set and part."""
    return [[cell.strip() for cell in row.split("|")[2:-1]] for row in re.findall(rf"^\| {name} \|.*$", DECISION, re.M)]


@pytest.mark.parametrize("name", NAMES)
def test_scores_match_the_comparison_file(name):
    group = COMPARISON["groups"][NAMES[name]]
    scores, found, older = group["scores"], group["all_sections_found"], group["older_version_above"]

    def change(values, ending=""):
        return f"{values['before']} → {values['after']}{ending}"

    assert rows(name) == [
        [
            str(scores["questions"]["after"]),
            change(scores["recall_at_5"]),
            change(scores["mrr"]),
            str(group["up"]),
            str(group["down"]),
            str(group["sign_test"]),
            group["verdict"],
        ],
        [change(found, f" of {found['questions']}"), change(older, f" of {older['questions']}")],
    ]


def test_vector_search_alone_has_the_before_scores():
    before = json.loads((RESULTS / "003-baseline/2026-12-23-142442-72085e8.json").read_text(encoding="utf-8"))
    control = json.loads((RESULTS / "004-hybrid/2026-12-23-150231-595cd98-qdrant-vector.json").read_text(encoding="utf-8"))
    assert control["scores"] == before["scores"]


def test_ten_questions_got_worse():
    assert "In all 10 questions that got worse" in DECISION
    assert sum(group["down"] for group in COMPARISON["groups"].values()) == 10


def test_every_file_named_exists():
    files = re.findall(r"`((?:003-baseline|004-hybrid)/[^`]+)`", DECISION)
    assert len(files) == 4
    assert all((RESULTS / file).exists() for file in files)


def test_it_gives_the_options_the_decision_and_who_made_it():
    for part in ("**Decided by the user:**", "## Decision", "## Options", "(chosen)", "## Evidence", "## Reason"):
        assert part in DECISION
