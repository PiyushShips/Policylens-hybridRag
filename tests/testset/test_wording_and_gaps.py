"""T2: R11 copied wording, R12 duplicates and R9 the not-covered search."""

import pytest

from testset_samples import chunk, question, section
from scripts.testset.checks import (
    check_duplicates,
    check_not_covered,
    check_wording,
    gap_terms,
    load_chunks,
    shared_runs,
    term_pattern,
    CHUNK_FILES,
)

POLICY = (
    "3. Annual leave\n\n3.1 Employees in the UK receive **25 days** of annual leave each year, "
    "plus public holidays. 3.2 Employees in India receive 21 days."
)


def chunks_with(text, doc_id="HR-01", number="3", chunk_id=None):
    item = chunk(doc_id, number)
    item["text"] = text
    if chunk_id:
        item["chunk_id"] = chunk_id
    return {1: [item], 2: []}


def ask(text, **changes):
    return question("S1-001", "fact", question=text, sections=[section("HR-01", "3")], **changes)


# --- R11: copied wording ---------------------------------------------------------


def test_six_words_in_a_row_fail_and_are_listed():
    copied = check_wording([ask("How much annual leave each year, plus public holidays?")], chunks_with(POLICY))
    assert copied["failures"] == [{"id": "S1-001", "words": "annual leave each year plus public holidays"}]


def test_five_words_in_a_row_pass():
    # "employees in the uk receive" is shared, but it is only 5 words.
    result = check_wording([ask("Do employees in the UK receive extra days?")], chunks_with(POLICY))
    assert shared_runs("Do employees in the UK receive extra days?", [POLICY]) == []
    assert result["failures"] == []


def test_punctuation_capitals_and_markdown_do_not_matter():
    # "**25 days** of annual leave each year" in the policy, plain and shouting here.
    text = "Is it 25 DAYS, of annual leave each year?"
    assert shared_runs(text, [POLICY]) == ["25 days of annual leave each year"]


def test_overlapping_matches_are_joined_into_one_run():
    text = "receive 25 days of annual leave each year plus public holidays"
    assert shared_runs(text, [POLICY]) == [text]


def test_only_the_questions_own_sections_are_compared():
    other = chunks_with(POLICY, number="5")
    result = check_wording([ask("How much annual leave each year, plus public holidays?")], other)
    assert result["failures"] == []


def test_unanswerable_questions_are_not_compared():
    result = check_wording([question("S1-007", "unanswerable")], chunks_with(POLICY))
    assert result["failures"] == []


# --- R12: duplicates ---------------------------------------------------------------


def test_same_text_fails():
    result = check_duplicates([ask("How much leave?"), question("S1-002", "process", question="how much LEAVE")])
    assert result["failures"] == [{"ids": ["S1-001", "S1-002"], "reason": "same question text"}]


def test_same_text_in_different_sets_is_allowed():
    result = check_duplicates([ask("How much leave?"), question("S2-001", "fact", set=2, question="How much leave?")])
    assert result["failures"] == []


def test_same_sections_and_answer_are_flagged_but_do_not_fail():
    first = ask("How much leave do I get?", answer="25 days")
    second = question("S1-002", "fact", question="What's my holiday allowance?", answer="25 days")
    result = check_duplicates([first, second])
    assert result["failures"] == []
    assert [flag["ids"] for flag in result["flagged"]] == [["S1-001", "S1-002"]]


def test_unanswerable_questions_are_not_flagged_as_near_duplicates():
    result = check_duplicates([question("S1-007", "unanswerable"), question("S1-008", "unanswerable", question="Other?")])
    assert result == {"failures": [], "flagged": []}


# --- R9: not-covered search --------------------------------------------------------


def test_star_matches_any_word_ending():
    assert term_pattern("bereave*").search("Bereavement leave is three days")
    assert not term_pattern("bereave").search("Bereavement leave is three days")


def test_terms_match_whole_words_and_phrases():
    assert not term_pattern("jury").search("injury at work")
    assert term_pattern("career break").search("a Career\nbreak of a year")
    assert not term_pattern("career break").search("career; break")


def gap_question(gap_id="G01", id="S1-007"):
    return question(id, "unanswerable", gap_id=gap_id)


def test_gap_with_no_matching_chunk_passes():
    result = check_not_covered([gap_question()], chunks_with(POLICY), {"G01": ["bereave*"]}, {})
    assert result["failures"] == []
    assert result["searches"] == [{"id": "S1-007", "terms": ["bereave*"], "matches": {}, "cleared": []}]


def test_gap_with_a_match_lists_the_chunk():
    found = chunks_with("Bereavement leave is three days.", chunk_id="HR-02:7:1")
    result = check_not_covered([gap_question()], found, {"G01": ["bereave*"]}, {})
    assert result["failures"] == [
        {"id": "S1-007", "reason": "matches not cleared in hand review", "chunks": ["HR-02:7:1"]}
    ]
    assert result["searches"][0]["matches"] == {"HR-02:7:1": ["bereave*"]}


def test_a_match_cleared_in_hand_review_passes():
    found = chunks_with("Bereavement leave is three days.", chunk_id="HR-02:7:1")
    review = {"S1-007": {"search_terms": "", "cleared_chunks": "HR-02:7:1"}}
    result = check_not_covered([gap_question()], found, {"G01": ["bereave*"]}, review)
    assert result["failures"] == []


def test_review_search_terms_are_added_to_the_gaps():
    found = chunks_with("Funerals abroad need two weeks' notice.", chunk_id="HR-05:3:1")
    review = {"S1-007": {"search_terms": "funeral*", "cleared_chunks": ""}}
    result = check_not_covered([gap_question()], found, {"G01": ["bereave*"]}, review)
    assert result["searches"][0]["terms"] == ["bereave*", "funeral*"]
    assert result["failures"][0]["chunks"] == ["HR-05:3:1"]


def test_question_with_no_search_terms_fails():
    result = check_not_covered([gap_question("near miss")], chunks_with(POLICY), {}, {})
    assert result["failures"] == [{"id": "S1-007", "reason": "no search terms"}]


def test_unknown_gap_id_fails():
    result = check_not_covered([gap_question("G99")], chunks_with(POLICY), {"G01": ["x"]}, {})
    assert result["failures"] == [{"id": "S1-007", "reason": "gap G99 is not in the answer key"}]


def test_search_stays_within_the_questions_set():
    chunks_by_set = {1: [], 2: chunks_with("Bereavement leave.", chunk_id="gsa:1:1")[1]}
    result = check_not_covered([gap_question()], chunks_by_set, {"G01": ["bereave*"]}, {})
    assert result["failures"] == []


def test_answer_key_has_terms_for_all_17_gaps():
    gaps = gap_terms()
    assert len(gaps) == 17
    assert all(gaps.values())


@pytest.mark.skipif(
    not CHUNK_FILES[1].exists(), reason="chunk files not built; run `uv run python -m policylens.ingestion`"
)
def test_no_planted_gap_is_found_in_the_real_set1_chunks():
    """000 R11 said no policy answers a gap. The search should agree."""
    chunks_by_set = {1: load_chunks(CHUNK_FILES[1])}
    questions = [gap_question(gap_id, id=f"S1-{n:03d}") for n, gap_id in enumerate(gap_terms(), start=1)]
    result = check_not_covered(questions, chunks_by_set, gap_terms(), {})
    assert result["failures"] == []
