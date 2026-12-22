"""T8a: R18 also-acceptable sections."""

import json
from pathlib import Path

import pytest

from testset_samples import chunk, question, section
from scripts.testset.checks import (
    CONFIRMED,
    alternative_candidates,
    check_also_acceptable,
    load_rules,
    section_texts_by_key,
)
from scripts.testset.questions import validate

RULES = {
    "HR-13-R08": {"rule_id": "HR-13-R08", "policy_id": "HR-13", "section": "6.2", "value": "INR 8,000 a night"},
    "HR-13-R16": {"rule_id": "HR-13-R16", "policy_id": "HR-13", "section": "6.3", "value": "ask your manager"},
}


def with_text(doc_id, number, text, chapter="none", part=1):
    return {**chunk(doc_id, number, chapter, part), "text": text}


def expense_chunks():
    return {
        1: [
            with_text("HR-13", "6", "6.2 The hotel limit in India is INR 8,000 a night. 6.3 To go above it, ask your manager."),
            with_text("HR-13", "Appendix A", "|Hotel|GBP 140 a night|INR 8,000 a night|"),
            with_text("HR-13", "7", "7.1 Meals are paid up to GBP 35 a day."),
            with_text("HR-14", "3", "Nothing here costs INR 8,000 a night."),
            with_text("HR-13", "unknown", "INR 8,000 a night"),
        ],
        2: [],
    }


def hotel_question(rules=("HR-13-R08",), **changes):
    changes.setdefault("sections", [section("HR-13", "6")])
    return question("S1-001", "fact", rule_ids=list(rules), answer="INR 8,000 a night", **changes)


def run(q, review=None):
    return check_also_acceptable([q], expense_chunks(), RULES, review or {})


def reasons(result):
    return [failure["reason"] for failure in result["failures"]]


# --- Finding candidates ---------------------------------------------------------------


def test_appendix_with_every_rule_value_is_a_candidate():
    texts = section_texts_by_key(expense_chunks()[1])
    assert alternative_candidates(hotel_question(), texts, RULES) == [("HR-13", "none", "Appendix A")]


def test_appendix_with_only_some_rule_values_is_not_a_candidate():
    texts = section_texts_by_key(expense_chunks()[1])
    assert alternative_candidates(hotel_question(rules=("HR-13-R08", "HR-13-R16")), texts, RULES) == []


def test_other_policies_unknown_sections_and_correct_sections_are_not_candidates():
    texts = section_texts_by_key(expense_chunks()[1])
    found = alternative_candidates(hotel_question(), texts, RULES)
    assert ("HR-14", "none", "3") not in found
    assert ("HR-13", "none", "unknown") not in found
    assert ("HR-13", "none", "6") not in found


def test_question_without_rule_ids_has_no_candidates():
    assert run(hotel_question(rules=()))["candidates"] == []


def test_set2_questions_are_not_searched():
    q = question("S2-001", "fact", set=2, sections=[section("gsa-telework", "4")])
    assert check_also_acceptable([q], {1: [], 2: [with_text("gsa-telework", "5", "a sample answer")]}, {}, {})["candidates"] == []


# --- Checking the also-acceptable list -------------------------------------------------

CONFIRMED_ROW = {"S1-001": {"note": CONFIRMED}}


def test_confirmed_also_acceptable_section_passes():
    result = run(hotel_question(also_acceptable=[section("HR-13", "Appendix A")]), CONFIRMED_ROW)
    assert result["failures"] == []
    assert result["candidates"] == [{"id": "S1-001", "section": "HR-13 | none | Appendix A", "settled": "accepted"}]
    assert result["accepted"] == 1


@pytest.mark.parametrize(
    "extra, reason",
    [
        (section("HR-13", "12"), "no chunk has this also-acceptable section"),
        (section("HR-13", "unknown"), "also-acceptable section is unknown"),
        (section("HR-13", "6"), "also-acceptable section is already a correct section"),
    ],
)
def test_bad_also_acceptable_section_fails(extra, reason):
    q = hotel_question(also_acceptable=[section("HR-13", "Appendix A"), extra])
    assert reason in reasons(run(q, CONFIRMED_ROW))


def test_chapter_must_match_for_also_acceptable():
    q = hotel_question(also_acceptable=[section("HR-13", "Appendix A", chapter="Chapter 1")])
    assert "no chunk has this also-acceptable section" in reasons(run(q, CONFIRMED_ROW))


# --- Settling candidates ---------------------------------------------------------------


def test_candidate_in_neither_list_fails():
    result = run(hotel_question())
    assert reasons(result) == ["candidate not settled in also_acceptable or rejected_alternatives"]
    assert result["settled"] == 0


def test_candidate_passes_once_rejected():
    review = {"S1-001": {"rejected_alternatives": "HR-13 | none | Appendix A", "note": f"reason. {CONFIRMED}"}}
    result = run(hotel_question(), review)
    assert result["failures"] == []
    assert result["candidates"][0]["settled"] == "rejected"


def test_candidate_passes_once_accepted():
    result = run(hotel_question(also_acceptable=[section("HR-13", "Appendix A")]), CONFIRMED_ROW)
    assert result["failures"] == []


def test_settled_lists_need_the_users_confirmation():
    accepted = run(hotel_question(also_acceptable=[section("HR-13", "Appendix A")]))
    rejected = run(hotel_question(), {"S1-001": {"rejected_alternatives": "HR-13 | none | Appendix A"}})
    for result in (accepted, rejected):
        assert reasons(result) == ["also-acceptable or rejected sections not yet confirmed by the user"]


def test_question_with_no_candidates_needs_no_confirmation():
    assert run(hotel_question(sections=[section("HR-13", "7")], rules=()))["failures"] == []


# --- Format -----------------------------------------------------------------------------


def test_unanswerable_question_cannot_have_also_acceptable_sections():
    q = question("S1-007", "unanswerable", also_acceptable=[section("HR-01", "3")])
    assert any("also-acceptable" in error for error in validate([q]))


# --- The real file ------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "eval" / "questions.jsonl"
SET1 = ROOT / "data" / "chunks" / "set1.jsonl"
SET2 = ROOT / "data" / "chunks" / "set2.jsonl"


@pytest.mark.skipif(not (QUESTIONS.exists() and SET1.exists() and SET2.exists()), reason="needs the questions and chunks")
def test_every_candidate_in_the_real_file_is_settled():
    from scripts.testset.check import review_rows

    questions = [json.loads(line) for line in QUESTIONS.open(encoding="utf-8")]
    chunks = {n: [json.loads(line) for line in path.open(encoding="utf-8")] for n, path in ((1, SET1), (2, SET2))}
    review = review_rows(ROOT / "eval" / "results" / "002-test-set" / "hand-review.csv")
    result = check_also_acceptable(questions, chunks, load_rules(), review)
    assert result["candidates"]
    assert [c for c in result["candidates"] if c["settled"] == "unsettled"] == []
    assert all("unknown" not in f["reason"] and "no chunk" not in f["reason"] and "already" not in f["reason"] for f in result["failures"])
