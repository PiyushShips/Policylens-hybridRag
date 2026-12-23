"""003 T4: scoring, on made-up results worked out by hand."""

import pytest

from scripts.eval.score import averages, score, score_question


def make_chunk(doc_id, section, chapter="none", status="current"):
    return {"doc_id": doc_id, "chapter": chapter, "section": section, "status": status}


CHUNKS = {
    "HR-01:3": make_chunk("HR-01", "3"),
    "HR-01:4": make_chunk("HR-01", "4"),
    "HR-01:A": make_chunk("HR-01", "Appendix A"),
    "HR-02:3": make_chunk("HR-02", "3"),
    "HR-01-OLD:3": make_chunk("HR-01-OLD", "3", status="superseded"),
    "HR-04-OLD:3": make_chunk("HR-04-OLD", "3", status="superseded"),
    "leave:c1:3.1": make_chunk("gsa-leave", "3.1", "Chapter 1"),
    "leave:c2:3.1": make_chunk("gsa-leave", "3.1", "Chapter 2"),
    "leave:c2:3.1b": make_chunk("gsa-leave", "3.1", "Chapter 2"),
    "leave:unknown": make_chunk("gsa-leave", "unknown"),
    "rules:5": make_chunk("gsa-rules", "5"),
    "rules-2019:5": make_chunk("gsa-rules-2019", "5", status="superseded"),
    **{f"other:{n}": make_chunk("IT-09", str(n)) for n in range(1, 13)},
}


def ref(doc_id, section, chapter="none"):
    return {"doc_id": doc_id, "chapter": chapter, "section": section}


def ask(*sections, also=(), **changes):
    question = {
        "id": "S1-001",
        "set": 1,
        "part": "final",
        "type": "fact",
        "style": "normal",
        "answerable": True,
        "sections": list(sections),
        "also_acceptable": list(also),
    }
    return {**question, **changes}


def results(*chunk_ids):
    return [(chunk_id, round(0.9 - n / 100, 2)) for n, chunk_id in enumerate(chunk_ids)]


def at(position, chunk_id="HR-01:3", total=12):
    """A list with the chunk at one position and unrelated chunks everywhere else."""
    ids = [f"other:{n}" for n in range(1, total)]
    ids.insert(position - 1, chunk_id)
    return results(*ids)


def line_for(question, found):
    return score_question(question, found, CHUNKS)


HR3, HR4 = ref("HR-01", "3"), ref("HR-01", "4")


# R7: what counts as a hit


@pytest.mark.parametrize(
    "question, found, first_hit",
    [
        (ask(HR3), results("other:1", "HR-01:3"), 2),
        (ask(HR3, also=[ref("HR-01", "Appendix A")]), results("HR-01:A", "HR-01:3"), 1),
        (ask(HR3, HR4), results("other:1", "other:2", "HR-01:4"), 3),
        (ask(HR3), results("HR-02:3", "other:1"), None),
        (ask(ref("gsa-leave", "3.1", "Chapter 2")), results("leave:c1:3.1"), None),
        (ask(ref("gsa-leave", "3.1", "Chapter 2")), results("leave:c1:3.1", "leave:c2:3.1b"), 2),
        (ask(HR3), results("other:1", "other:2"), None),
        (ask(HR3), [], None),
        (ask(ref("gsa-leave", "unknown")), results("leave:unknown"), None),
    ],
    ids=[
        "correct section",
        "also-acceptable section",
        "one of several sections",
        "right number, wrong document",
        "right section, wrong chapter",
        "any part of a split section",
        "no match",
        "no results",
        "unknown section",
    ],
)
def test_first_hit(question, found, first_hit):
    line = line_for(question, found)
    assert line["first_hit"] == first_hit
    assert line["hit_at_5"] is (first_hit is not None)


def test_recall_counts_position_5_but_not_6():
    assert line_for(ask(HR3), at(5))["hit_at_5"] is True
    assert line_for(ask(HR3), at(6))["hit_at_5"] is False


# R8: all sections found


def test_one_of_two_sections_is_a_hit_but_not_all_found():
    line = line_for(ask(HR3, HR4), results("HR-01:3", "other:1"))
    assert (line["hit_at_5"], line["all_found_at_5"]) == (True, False)


def test_both_sections_in_the_top_5_is_all_found():
    assert line_for(ask(HR3, HR4), results("HR-01:4", "other:1", "HR-01:3"))["all_found_at_5"] is True


def test_a_section_at_position_6_is_not_all_found():
    found = results("HR-01:3", "other:1", "other:2", "other:3", "other:4", "HR-01:4")
    assert line_for(ask(HR3, HR4), found)["all_found_at_5"] is False


def test_also_acceptable_does_not_count_toward_all_found():
    question = ask(HR3, HR4, also=[ref("HR-01", "Appendix A")])
    line = line_for(question, results("HR-01:A", "HR-01:3"))
    assert (line["hit_at_5"], line["all_found_at_5"]) == (True, False)


# R9: MRR


@pytest.mark.parametrize("position, value", [(1, 1.0), (5, 0.2), (10, 0.1), (11, 0.0)])
def test_mrr_at_each_position(position, value):
    assert averages([line_for(ask(HR3), at(position))])["mrr"] == value


def test_only_the_first_hit_counts():
    found = results("other:1", "HR-01:3", "HR-01:4")
    assert averages([line_for(ask(HR3, HR4), found)])["mrr"] == 0.5


# R6: unanswerable questions


def test_unanswerable_questions_are_kept_but_not_scored():
    question = ask(answerable=False, type="unanswerable")
    line = line_for(question, results("HR-01:3"))
    assert line == {
        "id": "S1-001",
        "scored": False,
        "results": [["HR-01:3", 0.9]],
        "first_hit": None,
        "hit_at_5": None,
        "all_found_at_5": None,
    }
    assert score([question], [line], CHUNKS)["set1_final"]["questions"] == 0


# R10 and R11: a whole example, worked out by hand


@pytest.fixture
def example():
    """Set 1 final: first hits at 1, 4, 8 and none. Tuning: 2. Set 2: 1 and 5."""
    two = {"set": 2}
    rows = [
        (ask(HR3, type="fact"), at(1)),
        (ask(HR3, HR4, type="two-sections"), at(4)),
        (ask(HR3, type="fact", style="casual"), at(8)),
        (ask(HR3, type="current-version"), at(1, "HR-01-OLD:3")),
        (ask(answerable=False, type="unanswerable"), at(1)),
        (ask(HR3, part="tuning"), at(2)),
        (ask(ref("gsa-rules", "5"), type="current-version", **two), results("rules:5", "rules-2019:5")),
        (ask(ref("gsa-rules", "5"), **two), at(5, "rules:5")),
    ]
    questions = [{**question, "id": f"Q{n}"} for n, (question, _) in enumerate(rows)]
    lines = [line_for(question, found) for question, (_, found) in zip(questions, rows, strict=True)]
    return score(questions, lines, CHUNKS)


def pick(scores):
    return [scores[key] for key in ("questions", "hits_at_5", "recall_at_5", "mrr")]


def test_scores_for_each_set_and_part(example):
    # Final MRR: (1 + 1/4 + 1/8 + 0) / 4 = 0.34375, rounded down
    assert pick(example["set1_final"]) == [4, 2, 0.5, 0.3437]
    assert pick(example["set1_tuning"]) == [1, 1, 1.0, 0.5]
    assert pick(example["set2"]) == [2, 2, 1.0, 0.6]


def test_there_is_no_combined_number(example):
    assert set(example) == {"set1_final", "set1_tuning", "set2"}


def test_breakdowns_give_each_type_and_add_up(example):
    final = example["set1_final"]
    assert pick(final["by_type"]["fact"]) == [2, 1, 0.5, 0.5625]
    assert pick(final["by_style"]["casual"]) == [1, 0, 0.0, 0.125]
    for group in example.values():
        for breakdown in ("by_type", "by_style"):
            for count in ("questions", "hits_at_5"):
                assert sum(part[count] for part in group[breakdown].values()) == group[count]


def test_all_sections_found_counts_only_questions_with_several(example):
    assert example["set1_final"]["all_sections_found"] == {"questions": 1, "all_found": 0, "share": 0.0}
    assert example["set2"]["all_sections_found"] == {"questions": 0, "all_found": 0, "share": None}


# R11: an older version above the current one


@pytest.mark.parametrize(
    "doc_id, section, found, counted",
    [
        ("HR-01", "3", ("HR-01-OLD:3", "HR-01:3"), 1),
        ("HR-01", "3", ("HR-01:3", "HR-01-OLD:3"), 0),
        ("HR-01", "3", ("HR-04-OLD:3", "HR-01:3"), 0),
        ("HR-01", "3", ("HR-01-OLD:3", "other:1"), 1),
        ("HR-01", "3", ("other:1", "other:2"), 0),
        ("gsa-rules", "5", ("rules-2019:5", "rules:5"), 1),
    ],
    ids=["above", "below", "another policy's old version", "no hit at all", "neither found", "GSA"],
)
def test_older_version_above(doc_id, section, found, counted):
    question = ask(ref(doc_id, section), type="current-version")
    count = score([question], [line_for(question, results(*found))], CHUNKS)["set1_final"]["older_version_above"]
    assert count == {"questions": 1, "count": counted, "ids": ["S1-001"] * counted}


def test_only_current_version_questions_are_checked_for_older_versions():
    question = ask(HR3, type="fact")
    line = line_for(question, results("HR-01-OLD:3", "HR-01:3"))
    assert score([question], [line], CHUNKS)["set1_final"]["older_version_above"]["questions"] == 0
