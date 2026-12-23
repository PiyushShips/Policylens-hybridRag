"""The README results table comes only from saved files, and /update-results states its rules."""

import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest

from scripts.eval.readme import END, START, TABLES, main, percent

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "eval/results"
README = (ROOT / "README.md").read_text(encoding="utf-8")
SKILL = (ROOT / ".claude/skills/update-results/SKILL.md").read_text(encoding="utf-8")
BASELINE = "003-baseline/2026-12-23-162958-a6bb0ce-baseline.json"
HYBRID = "004-hybrid/2026-12-23-162959-a6bb0ce-hybrid.json"
REPEAT = "004-hybrid/2026-12-23-162959-a6bb0ce-hybrid-2.json"  # made by the tests
COMPARISON = "004-hybrid/comparison-baseline-to-2026-12-23-162959-a6bb0ce-hybrid.json"


# The README as it is now


def test_every_row_matches_the_file_it_links_to():
    section = README[README.index(START) : README.index(END)]
    tables = section.split("\n**")[1:]
    assert len(tables) == len(TABLES)
    for (name, title), table in zip(TABLES, tables, strict=True):
        assert table.startswith(title)
        rows = re.findall(r"^\| \[.+?\]\((.+?)\) \| (\S+)% \((\d+) of (\d+)\) \| (\S+) \|", table, re.M)
        assert len(rows) == 3
        for link, recall, hits, count, mrr in rows:
            scores = json.loads((ROOT / link).read_text(encoding="utf-8"))["scores"][name]
            assert (int(hits), int(count), float(mrr)) == (scores["hits_at_5"], scores["questions"], scores["mrr"])
            assert 0 <= 100 * int(hits) / int(count) - float(recall) < 0.1


def test_links_in_the_readme_exist():
    links = [link for link in re.findall(r"\]\(([^)]+)\)", README) if not link.startswith("https://")]
    assert links
    assert [link for link in links if not (ROOT / link).exists()] == []


def test_the_readme_has_the_labels_the_constitution_asks_for():
    assert "Synthetic policies for a fictional company. Not real HR, legal or security advice." in README
    assert "GSA does not endorse it" in README
    assert README.count("The project target is") == 2


# The command, on copies of the real files


@pytest.fixture
def copy(tmp_path):
    for folder in ("003-baseline", "004-hybrid"):
        shutil.copytree(RESULTS / folder, tmp_path / "results" / folder)
    (tmp_path / "README.md").write_text(f"before\n{START}\nold\n{END}\nafter\n", encoding="utf-8")
    return tmp_path


def run(copy):
    return main(copy / "README.md", copy / "results")


def change(copy, file, edit, save_as=None):
    record = json.loads((copy / "results" / file).read_text(encoding="utf-8"))
    edit(record)
    (copy / "results" / (save_as or file)).write_text(json.dumps(record), encoding="utf-8")


def refused(copy, capsys, message):
    before = (copy / "README.md").read_text(encoding="utf-8")
    assert run(copy) == 1
    assert message in capsys.readouterr().err
    assert (copy / "README.md").read_text(encoding="utf-8") == before


def test_only_the_part_between_the_markers_changes(copy, capsys):
    assert run(copy) == 0
    text = (copy / "README.md").read_text(encoding="utf-8")
    assert text.startswith(f"before\n{START}\n") and text.endswith(f"{END}\nafter\n")
    assert "old" not in text
    capsys.readouterr()
    assert run(copy) == 0
    assert capsys.readouterr().out == "No change\n"


def test_a_newer_run_is_used_even_if_it_is_worse(copy, capsys):
    def newer(record):
        record["run"].update(date="2027-01-05T10:00:00+05:30", git_commit="f" * 40)
        record["scores"]["set2"]["mrr"] = 0.5

    change(copy, HYBRID, newer, "004-hybrid/2027-01-05-100000-fffffff-hybrid.json")
    refused(copy, capsys, "2027-01-05-100000-fffffff-hybrid.json hasn't been compared")


def test_a_run_on_uncommitted_code_is_ignored(copy):
    def experiment(record):
        record["run"].update(date="2027-01-05T10:00:00+05:30", uncommitted_changes=True)

    change(copy, HYBRID, experiment, "004-hybrid/2027-01-05-100000-595cd98-hybrid.json")
    assert run(copy) == 0
    assert "2027-01-05" not in (copy / "README.md").read_text(encoding="utf-8")


def test_repeats_with_different_scores_are_refused(copy, capsys):
    change(copy, HYBRID, lambda record: None, REPEAT)
    assert run(copy) == 0  # a repeat with the same scores is fine
    change(copy, REPEAT, lambda record: record["scores"]["set2"].update(mrr=0.5))
    refused(copy, capsys, "repeated runs of hybrid have different scores")


def test_a_search_with_no_run_is_refused(copy, capsys):
    for path in (copy / "results/003-baseline").glob("*.json"):
        path.unlink()
    refused(copy, capsys, "no saved run of baseline")


def test_a_missing_comparison_is_refused(copy, capsys):
    (copy / "results" / COMPARISON).unlink()
    refused(copy, capsys, "run scripts.eval.compare first")


def test_a_comparison_that_does_not_match_is_refused(copy, capsys):
    change(copy, COMPARISON, lambda record: record["groups"]["set2"]["scores"]["mrr"].update(after=0.99))
    refused(copy, capsys, "doesn't match the scores")


def test_different_inputs_are_refused(copy, capsys):
    change(copy, HYBRID, lambda record: record["inputs"].update(questions_sha256="different"))
    refused(copy, capsys, "hybrid used different inputs")


@pytest.mark.parametrize("text", ["no markers", f"{END}\n{START}", f"{START}\n{START}\n{END}"])
def test_wrong_markers_are_refused(copy, capsys, text):
    (copy / "README.md").write_text(text, encoding="utf-8")
    refused(copy, capsys, "one start marker and one end marker")


@pytest.mark.parametrize("share, shown", [(1.0, "100.0%"), (0.9861, "98.6%"), (0.96, "96.0%"), (0.9999, "99.9%")])
def test_percent_rounds_down(share, shown):
    assert percent(share) == shown


# The skill


@pytest.mark.parametrize(
    "rule",
    [
        "Use only numbers from saved files",
        "Never drop a row because it looks bad",
        "Never pick the best run",
        "Report Set 1 and Set 2 separately",
        'Never call "no clear difference" an improvement',
        "Headline numbers come from the live version",
        "Then **stop**",
    ],
)
def test_skill_states_the_rule(rule):
    assert rule in SKILL


def test_the_command_in_the_skill_exists():
    modules = re.findall(r"python -m ([\w.]+)", SKILL)
    assert modules == ["scripts.eval.readme"]
    assert importlib.util.find_spec(modules[0])
