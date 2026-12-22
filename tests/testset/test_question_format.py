"""T1: the questions file format, and that bad questions are rejected by name."""

import json

import pytest

from testset_samples import one_of_each_type, question, section
from scripts.testset.questions import TYPES, QuestionFileError, load, validate


def errors_for(changed):
    return validate([changed])


def test_one_of_each_type_is_valid():
    questions = one_of_each_type()
    assert {q["type"] for q in questions} == set(TYPES)
    assert validate(questions) == []


def test_sample_file_loads(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_text("\n".join(json.dumps(q) for q in one_of_each_type()) + "\n")
    loaded = load(path)
    assert loaded == one_of_each_type()
    assert validate(loaded) == []


def test_bad_json_names_the_line(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_text(json.dumps(question("S1-001", "fact")) + "\n{not json\n")
    with pytest.raises(QuestionFileError, match="line 2"):
        load(path)


def test_missing_field_is_rejected():
    bad = question("S1-001", "fact")
    del bad["answer"]
    assert errors_for(bad) == ["S1-001: missing field(s) answer"]


def test_unknown_field_is_rejected():
    errors = errors_for(question("S1-001", "fact", anwser="typo"))
    assert errors == ["S1-001: unknown field(s) anwser"]


def test_wrong_type_name_is_rejected():
    errors = errors_for(question("S1-001", "lookup"))
    assert any(e.startswith("S1-001: type 'lookup' is not one of") for e in errors)


def test_reused_id_is_rejected():
    errors = validate([question("S1-001", "fact"), question("S1-001", "process")])
    assert "S1-001: id is used more than once" in errors


def test_id_of_removed_question_is_rejected():
    errors = validate([question("S1-004", "fact")], removed_ids={"S1-004"})
    assert errors == ["S1-004: id belonged to a removed question and can't be reused"]


def test_unanswerable_with_sections_is_rejected():
    bad = question("S1-007", "unanswerable", sections=[section("HR-01", "3")])
    errors = errors_for(bad)
    assert "S1-007: an unanswerable question can't have sections, paragraphs, rule IDs or also-acceptable sections" in errors


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"set": True}, "set must be int, not bool"),
        ({"answerable": "yes"}, "answerable must be bool, not str"),
        ({"part": "test"}, "part must be one of"),
        ({"written_by": "model"}, "written_by must be one of"),
        ({"style": "formal"}, "style must be one of"),
        ({"question": "  "}, "question is empty"),
        ({"answerable": False}, "answerable must be false for type unanswerable"),
        ({"gap_id": "G03"}, "only unanswerable questions have a gap_id"),
        ({"gap_id": "gap 3"}, "gap_id must be empty"),
        ({"sections": []}, "an answerable question needs at least one section"),
        ({"sections": [{"doc_id": "HR-01", "section": "3"}]}, "each entry in sections needs exactly"),
        ({"also_acceptable": [{"doc_id": "HR-01"}]}, "each entry in also_acceptable needs exactly"),
        ({"rule_ids": [""]}, "rule_ids must be a list of non-empty text"),
    ],
)
def test_other_bad_values_are_rejected(changes, message):
    errors = errors_for(question("S1-001", "fact", **changes))
    assert errors and all(e.startswith("S1-001: ") for e in errors)
    assert any(message in e for e in errors)


def test_id_must_match_its_set():
    errors = errors_for(question("S2-001", "fact", set=1))
    assert errors == ["S2-001: id must look like S1-001 for a Set 1 question"]


def test_unanswerable_answer_must_be_not_covered():
    errors = errors_for(question("S1-007", "unanswerable", answer="no"))
    assert errors == ["S1-007: an unanswerable question's answer must be 'not covered'"]


def test_set2_has_no_rule_ids_or_paragraphs():
    bad = question("S2-001", "fact", set=2, rule_ids=["HR-01-R01"], paragraphs=["3.1"])
    errors = errors_for(bad)
    assert "S2-001: rule_ids is for Set 1 only" in errors
    assert "S2-001: paragraphs is for Set 1 only" in errors


def test_lines_must_be_in_id_order():
    errors = validate([question("S1-002", "fact"), question("S1-001", "fact")])
    assert errors == ["questions file: lines must be in question ID order"]


def test_question_without_id_is_still_reported():
    bad = question("S1-001", "fact")
    del bad["id"]
    assert errors_for(bad) == ["(no id): missing field(s) id"]
