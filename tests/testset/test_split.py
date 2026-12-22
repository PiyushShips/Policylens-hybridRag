"""T9: R13 tuning/final split of Set 1, R14 all of Set 2 is final."""

import json
from collections import Counter
from pathlib import Path

import pytest

from testset_samples import question, section
from scripts.testset.split import TUNING_RANGE, assign_parts, check_split, main, tuning_size, write

SET1_MIX = {"fact": 50, "exception": 20, "current-version": 10, "old-version": 4, "two-sections": 11, "process": 7, "unanswerable": 18}


def full_sample():
    """120 Set 1 questions in the real mix, then 30 Set 2 questions, all unsplit."""
    questions, n = [], 1
    for kind, count in SET1_MIX.items():
        for _ in range(count):
            questions.append(question(f"S1-{n:03d}", kind)); n += 1
    for n in range(1, 31):
        questions.append(question(f"S2-{n:03d}", "fact", set=2, sections=[section("gsa-telework", "4")]))
    return questions


def test_sample_split_meets_r13_and_r14():
    split = assign_parts(full_sample())
    result = check_split(split)
    assert result["passed"], result["failures"]
    low, high = TUNING_RANGE
    assert low <= result["set1_tuning"] <= high
    for kind, parts in result["by_type"].items():
        assert parts["tuning"] >= 1 and parts["final"] >= 1, kind
    assert all(q["part"] == "final" for q in split if q["set"] == 2)
    assert not any(q["part"] == "unsplit" for q in split)


def test_split_takes_30_percent_of_each_type():
    split = assign_parts(full_sample())
    tuning = Counter(q["type"] for q in split if q["part"] == "tuning")
    assert tuning == {"fact": 15, "exception": 6, "current-version": 3, "old-version": 1, "two-sections": 3, "process": 2, "unanswerable": 5}


def test_running_again_changes_nothing():
    once = assign_parts(full_sample())
    assert assign_parts(once) == once


def test_split_does_not_depend_on_file_order():
    questions = full_sample()
    forward = {q["id"]: q["part"] for q in assign_parts(questions)}
    backward = {q["id"]: q["part"] for q in assign_parts(list(reversed(questions)))}
    assert forward == backward


def test_split_changes_only_the_part_field():
    before = full_sample()
    for old, new in zip(before, assign_parts(before)):
        assert {k: v for k, v in old.items() if k != "part"} == {k: v for k, v in new.items() if k != "part"}


@pytest.mark.parametrize("size, expected", [(1, 1), (2, 1), (4, 1), (7, 2), (11, 3), (18, 5), (50, 15)])
def test_tuning_size(size, expected):
    assert tuning_size(size) == expected


# --- check_split catches every broken rule ---------------------------------------------


def test_unsplit_question_fails():
    assert any("not split" in f for f in check_split(full_sample())["failures"])


def test_set2_tuning_question_fails():
    split = assign_parts(full_sample())
    split[-1]["part"] = "tuning"
    assert any("Set 2 questions marked tuning" in f for f in check_split(split)["failures"])


def test_too_few_tuning_questions_fails():
    split = [{**q, "part": "final"} if q["type"] == "fact" else q for q in assign_parts(full_sample())]
    failures = check_split(split)["failures"]
    assert any("the target is 33-39" in f for f in failures)
    assert "type fact has no tuning question" in failures


def test_type_with_no_final_question_fails():
    split = [{**q, "part": "tuning"} if q["type"] == "old-version" else q for q in assign_parts(full_sample())]
    assert "type old-version has no final question" in check_split(split)["failures"]


def test_hand_edited_part_fails_the_repeat_check():
    split = assign_parts(full_sample())
    tuning = next(q for q in split if q["type"] == "fact" and q["part"] == "tuning")
    final = next(q for q in split if q["type"] == "fact" and q["part"] == "final")
    tuning["part"], final["part"] = "final", "tuning"
    assert "running the split again would change some parts" in check_split(split)["failures"]


# --- The command -------------------------------------------------------------------------


def test_command_writes_parts_then_reports_no_change(tmp_path, capsys):
    path = tmp_path / "questions.jsonl"
    write(full_sample(), path)
    assert main(path) == 0
    first = path.read_bytes()
    assert "Wrote the parts" in capsys.readouterr().out
    assert main(path) == 0
    assert path.read_bytes() == first
    assert "No change" in capsys.readouterr().out


def test_command_stops_on_a_format_error(tmp_path):
    path = tmp_path / "questions.jsonl"
    write([question("S1-001", "fact", type_typo=True)], path)
    before = path.read_bytes()
    assert main(path) == 1
    assert path.read_bytes() == before


# --- The real file -------------------------------------------------------------------------

QUESTIONS = Path(__file__).resolve().parents[2] / "eval" / "questions.jsonl"


@pytest.mark.skipif(not QUESTIONS.exists(), reason="needs eval/questions.jsonl")
def test_real_file_is_split():
    questions = [json.loads(line) for line in QUESTIONS.open(encoding="utf-8")]
    result = check_split(questions)
    assert result["passed"], result["failures"]
    assert assign_parts(questions) == questions
