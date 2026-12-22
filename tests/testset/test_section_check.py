"""T1: R6, every correct section matches a chunk, chapter included."""

from testset_samples import GSA_CHAPTER, chunks, one_of_each_type, question, section
from scripts.testset.checks import check_sections


def failures(questions):
    return check_sections(questions, chunks())["failures"]


def test_valid_samples_pass():
    result = check_sections(one_of_each_type(), chunks())
    assert result["failures"] == []
    assert result["questions"] == result["all_sections_found"] == 7


def test_section_with_no_chunk_fails():
    result = failures([question("S1-001", "fact", sections=[section("HR-01", "9")])])
    assert result == [
        {
            "id": "S1-001",
            "section": section("HR-01", "9"),
            "reason": "no chunk has this document, chapter and section",
        }
    ]


def test_unknown_section_fails_even_though_a_chunk_has_it():
    unknown = section("gsa-time-and-leave", "unknown", GSA_CHAPTER)
    result = failures([question("S2-001", "fact", set=2, sections=[unknown])])
    assert result == [{"id": "S2-001", "section": unknown, "reason": "section is unknown"}]


def test_gsa_section_needs_the_right_chapter():
    wrong_chapter = section("gsa-time-and-leave", "3.1", "Chapter 2: Hours of Duty/Work Schedules")
    no_chapter = section("gsa-time-and-leave", "3.1")
    result = failures(
        [
            question("S2-001", "fact", set=2, sections=[wrong_chapter]),
            question("S2-002", "fact", set=2, sections=[no_chapter]),
        ]
    )
    assert [f["id"] for f in result] == ["S2-001", "S2-002"]
    assert failures([question("S2-003", "fact", set=2, sections=[section("gsa-time-and-leave", "3.1", GSA_CHAPTER)])]) == []


def test_section_from_the_other_set_fails():
    result = failures([question("S2-001", "fact", set=2, sections=[section("HR-01", "3")])])
    assert [f["id"] for f in result] == ["S2-001"]


def test_one_bad_section_of_two_fails_the_question():
    two = [section("HR-01", "3"), section("HR-01", "8")]
    result = check_sections([question("S1-005", "two-sections", sections=two)], chunks())
    assert [f["section"]["section"] for f in result["failures"]] == ["8"]
    assert result["all_sections_found"] == 0


def test_unanswerable_questions_are_not_counted():
    result = check_sections([question("S1-007", "unanswerable")], chunks())
    assert result == {"questions": 0, "all_sections_found": 0, "failures": []}
