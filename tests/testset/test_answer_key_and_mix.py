"""T4: R7 answer key agreement, R8 exceptions and versions, and the R1-R5 mix counts."""

import pytest

from testset_samples import GSA_CHAPTER, chunks, question, section
from scripts.testset.checks import (
    check_answer_key,
    check_versions_and_exceptions,
    exception_cases,
    load_rules,
)
from scripts.testset.mix import TYPE_TARGETS, current_policies, mix_report

RULES = {
    "HR-01-R01": {"rule_id": "HR-01-R01", "policy_id": "HR-01", "section": "3.1", "value": "25 days", "applies_to": "UK"},
    "HR-01-R02": {"rule_id": "HR-01-R02", "policy_id": "HR-01", "section": "3.2", "value": "21 days", "applies_to": "India"},
    "HR-01-OLD-R01": {"rule_id": "HR-01-OLD-R01", "policy_id": "HR-01-OLD", "section": "3.1", "value": "22 days", "applies_to": "UK"},
}
CASES = [{"case_id": "E01", "type": "exception", "first_rule": "HR-01-R01", "second_rule": "HR-01-R02"}]


def leave_question(type="fact", rule="HR-01-R01", answer="You get 25 days a year.", **changes):
    changes.setdefault("sections", [section("HR-01", "3")])
    return question("S1-001", type, rule_ids=[rule], answer=answer, **changes)


# --- R7: answer key ------------------------------------------------------------------


def test_matching_rule_passes():
    result = check_answer_key([leave_question()], RULES)
    assert result == {"questions": 1, "agree": 1, "failures": []}


def test_missing_value_fails():
    result = check_answer_key([leave_question(answer="You get 20 days.")], RULES)
    assert result["failures"] == [
        {"id": "S1-001", "rule": "HR-01-R01", "reason": "answer doesn't state the value '25 days'"}
    ]
    assert result["agree"] == 0


def test_value_inside_a_bigger_number_does_not_count():
    rules = {"R": {**RULES["HR-01-R01"], "value": "5 days"}}
    result = check_answer_key([leave_question(rule="R", answer="You get 25 days.")], rules)
    assert [f["reason"] for f in result["failures"]] == ["answer doesn't state the value '5 days'"]


def test_paragraph_3_2_matches_section_3():
    rule = "HR-01-R02"
    result = check_answer_key([leave_question(rule=rule, answer="21 days in India.")], RULES)
    assert result["failures"] == []


def test_wrong_section_fails():
    result = check_answer_key([leave_question(sections=[section("HR-01", "5")])], RULES)
    assert result["failures"] == [
        {"id": "S1-001", "rule": "HR-01-R01", "reason": "sections don't include HR-01 section 3"}
    ]


def test_wrong_policy_fails():
    result = check_answer_key([leave_question(sections=[section("HR-01-OLD", "3")])], RULES)
    assert result["failures"][0]["reason"] == "sections don't include HR-01 section 3"


def test_unknown_rule_fails():
    result = check_answer_key([leave_question(rule="HR-99-R01")], RULES)
    assert result["failures"] == [{"id": "S1-001", "rule": "HR-99-R01", "reason": "rule is not in facts.csv"}]


def test_questions_without_rules_and_set2_are_not_checked():
    no_rules = question("S1-002", "process")
    set2 = question("S2-001", "fact", set=2, sections=[section("gsa-time-and-leave", "3.1", GSA_CHAPTER)])
    assert check_answer_key([no_rules, set2], RULES) == {"questions": 0, "agree": 0, "failures": []}


# --- R8: exceptions and versions -------------------------------------------------------


def r8(questions):
    return check_versions_and_exceptions(questions, chunks(), RULES, CASES)["failures"]


def test_exception_using_the_exception_rule_passes():
    q = leave_question("exception", rule="HR-01-R02", answer="21 days.", question="How much leave do staff in India get?")
    assert r8([q]) == []


def test_exception_using_the_general_rule_fails():
    q = leave_question("exception", question="How much leave do staff in India get?")
    assert r8([q]) == [{"id": "S1-001", "reason": "uses only the general rule"}]


def test_exception_that_does_not_name_the_group_fails():
    q = leave_question("exception", rule="HR-01-R02", answer="21 days.", question="How much leave do I get?")
    assert r8([q]) == [{"id": "S1-001", "reason": "question doesn't name who the exception is for: India"}]


def test_group_must_be_whole_words_and_plural_is_fine():
    rules = {**RULES, "HR-02-R02": {"rule_id": "HR-02-R02", "policy_id": "HR-02", "section": "3.2", "value": "x", "applies_to": "shift worker"}}
    cases = CASES + [{"case_id": "E03", "type": "exception", "first_rule": "HR-01-R01", "second_rule": "HR-02-R02"}]
    plural = leave_question("exception", rule="HR-02-R02", question="When do shift workers call in sick?")
    inside = leave_question("exception", rule="HR-02-R02", question="When do nightshift workers call in sick?")
    assert check_versions_and_exceptions([plural], chunks(), rules, cases)["failures"] == []
    assert len(check_versions_and_exceptions([inside], chunks(), rules, cases)["failures"]) == 1


def test_exception_whose_group_is_all_fails():
    rules = {**RULES, "IT-08-R05": {"rule_id": "IT-08-R05", "policy_id": "IT-08", "section": "4.2", "value": "x", "applies_to": "all"}}
    cases = CASES + [{"case_id": "E25", "type": "exception", "first_rule": "HR-01-R01", "second_rule": "IT-08-R05"}]
    q = leave_question("exception", rule="IT-08-R05", question="Are all of Legal allowed to print contracts?")
    assert check_versions_and_exceptions([q], chunks(), rules, cases)["failures"] == [
        {"id": "S1-001", "reason": "the answer key gives no group for this exception"}
    ]


def test_exception_with_no_listed_rule_fails():
    q = leave_question("exception", rule="HR-01-OLD-R01", answer="22 days.", question="Leave in India?")
    assert r8([q]) == [{"id": "S1-001", "reason": "names no exception rule from planted-cases.csv"}]


def test_current_version_citing_an_old_document_fails():
    q = question("S1-003", "current-version", sections=[section("HR-01-OLD", "3")])
    assert r8([q]) == [
        {"id": "S1-003", "reason": "current-version question cites a document that isn't current", "documents": ["HR-01-OLD"]}
    ]


def test_old_version_citing_a_current_document_fails():
    q = question("S1-004", "old-version", sections=[section("HR-01", "3")])
    assert r8([q]) == [
        {"id": "S1-004", "reason": "old-version question cites a document that isn't superseded", "documents": ["HR-01"]}
    ]


def test_version_questions_citing_the_right_document_pass():
    current = question("S1-003", "current-version")
    old = question("S1-004", "old-version", sections=[section("HR-01-OLD", "3")])
    assert r8([current, old]) == []


def test_answer_key_files_load():
    rules, cases = load_rules(), exception_cases()
    assert len(rules) == 323 and len(cases) == 31
    assert all(case["second_rule"] in rules and case["first_rule"] in rules for case in cases)
    assert len(current_policies()) == 35


# --- R1-R5: mix counts ------------------------------------------------------------------

POLICIES = ["HR-01", "HR-02"]
SET2_DOCS = ["gsa-time-and-leave"]


def flags(questions, policies=POLICIES, set2_documents=SET2_DOCS):
    return mix_report(questions, policies, set2_documents)["flags"]


def test_counts_match_the_sample():
    qs = [
        question("S1-001", "fact"),
        question("S1-002", "exception", sections=[section("HR-02", "4")]),
        question("S1-003", "unanswerable", gap_id="G03"),
        question("S2-001", "fact", set=2, sections=[section("gsa-time-and-leave", "3.1", GSA_CHAPTER)]),
    ]
    counts = mix_report(qs, POLICIES, SET2_DOCS)["counts"]
    assert counts["R1_by_set"] == {
        "set1": {"total": 3, "answerable": 2, "unanswerable": 1},
        "set2": {"total": 1, "answerable": 1, "unanswerable": 0},
    }
    assert counts["by_type"]["set1"] == {"fact": 1, "exception": 1, "unanswerable": 1}
    assert counts["R2_set1_by_policy"] == {"HR-01": 1, "HR-02": 1}
    assert counts["R3_set2_by_document"] == {"gsa-time-and-leave": 1}
    assert counts["R3_time_and_leave_chapters"] == [GSA_CHAPTER]
    assert counts["R5_from_gaps"] == 1
    assert counts["by_part"] == {"set1": {"unsplit": 3}, "set2": {"unsplit": 1}}


def test_a_policy_with_9_questions_is_flagged():
    qs = [question(f"S1-{n:03d}", "fact") for n in range(1, 10)]
    assert "R2: HR-01 has 9 questions, more than 8" in flags(qs)
    assert not any("HR-01 has" in f for f in flags(qs[:8]))


def test_a_type_outside_its_range_is_flagged():
    target = TYPE_TARGETS["old-version"]
    inside = [question(f"S1-{n:03d}", "old-version", sections=[section("HR-01-OLD", "3")]) for n in range(1, target + 4)]
    assert not any("old-version" in f for f in flags(inside))
    outside = inside + [question("S1-099", "old-version", sections=[section("HR-01-OLD", "3")])]
    assert f"R4: Set 1 has {target + 4} old-version questions, target {target} ±3" in flags(outside)


def test_set2_document_with_one_question_is_flagged():
    one = [question("S2-001", "fact", set=2, sections=[section("gsa-time-and-leave", "3.1", GSA_CHAPTER)])]
    assert "R3: gsa-time-and-leave has 1 answerable questions, target at least 2" in flags(one)
    assert "R3: Time and Leave questions come from 1 chapters, target at least 3" in flags(one)


def test_unlabelled_set1_unanswerable_is_flagged():
    assert "R5: S1-007 names no gap ID and isn't marked near miss" in flags([question("S1-007", "unanswerable", gap_id="")])


def test_unanswerable_total_outside_20_to_30_is_flagged():
    assert "R1: 0 unanswerable in total, target 20-30" in flags([])
