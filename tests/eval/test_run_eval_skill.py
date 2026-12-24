"""003 T6: the /run-eval skill states its rules, and its commands are real."""

import importlib.util
import re
from pathlib import Path

import pytest

from scripts.complete.run import main as complete_main
from scripts.eval.run import SEARCHES, main

ROOT = Path(__file__).resolve().parents[2]
SKILL = (ROOT / ".claude/skills/run-eval/SKILL.md").read_text(encoding="utf-8")
COMPLETE = SKILL.split("## Complete answer runs (009)")[1].split("## Finish")[0]
DECISION = (ROOT / "docs/decisions/002-baseline-search.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "rule",
    [
        "Use the same questions every time",
        "Never edit, drop or reword a question to raise a score",
        "Save every run and keep it",
        "Compare it with earlier runs",
        "Never tune on Set 2 or Set 1 final",
        "Never call \"no clear difference\" an improvement",
        "List the questions that got worse as well as those that got better",
        "The first final run is the reported one",
        "before the grades are saved",
        "before any final answer is judged",
        "Say which version the spec's rule picks, even if it is 005",
        "Then **stop**",
    ],
)
def test_skill_states_the_rule(rule):
    assert rule in SKILL


def test_modules_and_files_in_the_skill_exist():
    modules = re.findall(r"python -m ([\w.]+)", SKILL)
    assert modules == [
        "scripts.eval.run",
        "scripts.eval.compare",
        "scripts.answers.run",
        "scripts.answers.judge",
        "scripts.answers.grade",
        "scripts.answers.grade",
        "scripts.complete.run",
        "scripts.complete.judge",
        "scripts.complete.score",
        "scripts.complete.run",
        "scripts.complete.grade",
        "scripts.complete.grade",
        "scripts.complete.grade",
        "scripts.complete.score",
        "scripts.complete.score",
    ]
    assert all(importlib.util.find_spec(module) for module in modules)
    assert (ROOT / "eval/results").is_dir()


def test_options_in_the_skill_are_accepted_by_the_command(capsys):
    with pytest.raises(SystemExit) as stopped:
        main(["--help"])
    assert stopped.value.code == 0
    shown = capsys.readouterr().out
    options = set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", SKILL.replace(COMPLETE, ""))) - {"--env-file", "--short"}  # uv's and git's
    assert options == {"--reason", "--allow-uncommitted"}
    assert all(option in shown for option in options)


def test_options_for_009_are_accepted_by_its_command(capsys):
    with pytest.raises(SystemExit) as stopped:
        complete_main(["--help"])
    assert stopped.value.code == 0
    shown = capsys.readouterr().out
    options = set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", COMPLETE)) - {"--env-file"}
    assert options == {"--version", "--sections", "--split", "--reason"}
    assert all(option in shown for option in options)


def test_example_search_exists():
    example = re.search(r"argument-hint: <.*for example (\w+)", SKILL)[1]
    assert example in SEARCHES


def test_each_decision_gives_options_evidence_and_reason():
    sections = re.split(r"^## (?=\d\.)", DECISION, flags=re.M)[1:]
    assert [section.splitlines()[0] for section in sections] == [
        "1. What text is embedded",
        "2. How widely Chroma searches",
        "3. What \"top 5\" counts",
    ]
    for section in sections:
        for part in ("**Decision:**", "| Option |", "(chosen)", "**Evidence:**", "**Reason:**"):
            assert part in section
