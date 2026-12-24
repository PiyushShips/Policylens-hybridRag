"""009 T7: the scores against an example worked out by hand, and the winner rule from the plan."""

import copy

import pytest

from policylens.answers.answer import ANSWERED, NOT_COVERED, PARTLY_ANSWERED
from scripts.complete.score import compare_group, pick_winner, score, why_out

CHUNKS = {name: {"doc_id": "D", "chapter": "none", "section": name[0]} for name in ("1a", "1b", "2a", "3a")}


def point(text, section):
    return {"text": text, "doc_id": "D", "chapter": "none", "section": section, "paragraph": section}


def question(number, needed, extra=(), answerable=True):
    return {"id": f"Q{number}", "set": 2, "part": "final", "answerable": answerable, "question": f"q{number}",
            "needed": needed, "extra": list(extra)}  # fmt: skip


QUESTIONS = [
    question(1, [point("a", "1"), point("b", "2")]),  # complete, with both sections
    question(2, [point("c", "1"), point("d", "3")], [point("e", "2")]),  # d is left out: section 3 wasn't given
    question(3, [point("f", "1")], [point("g", "2")]),  # f is stated, but the extra point is contradicted
    question(4, [point("h", "2")]),  # wrongly refused
    question(5, [], answerable=False),  # refused, as it should be
    question(6, [], answerable=False),  # answered anyway
]


def line(number, outcome, sections, cost=0.001):
    return {"id": f"Q{number}", "outcome": outcome, "sections_used": sections, "usage": {"cost_usd": cost, "seconds": number}}


LINES = [
    line(1, ANSWERED, ["1b", "2a"]),
    line(2, PARTLY_ANSWERED, ["1a", "2a"]),
    line(3, ANSWERED, ["1a"]),
    line(4, NOT_COVERED, ["1a", "2a"]),
    line(5, NOT_COVERED, ["1a"]),
    line(6, ANSWERED, ["3a"]),
]


def claim(given, cited, *citations):
    return {"supported_by_given": given, "supported_by_cited": cited, "reason": "r",
            "citations": [{"chunk_id": "1a", "supports": c} for c in citations]}  # fmt: skip


def verdict(number, claims, needed=(), extra=(), complete=False, no_rule=False, old=False):
    return {"id": f"Q{number}", "claims": claims, "needed": [{"verdict": v, "reason": "r"} for v in needed],
            "extra_contradicted": list(extra), "complete": complete, "no_rule_wrongly": no_rule, "old_rule_as_current": old}  # fmt: skip


VERDICTS = [
    verdict(1, [claim(True, True, True, True), claim(True, False, False)], ["stated", "stated"], complete=True),
    verdict(2, [claim(True, True, True)], ["stated", "left out"], [False], no_rule=True),
    verdict(3, [claim(True, True, True)], ["stated"], [True]),
    verdict(6, [claim(False, False, False)], old=True),
]


def scored(version="009"):
    return score(QUESTIONS, LINES, VERDICTS, CHUNKS, version)["set2"]


def counts(metric):
    return metric["count"], metric["of"], metric["percent"], metric["met"]


def test_the_scores_match_the_example_worked_out_by_hand():
    scores = scored()
    assert counts(scores["complete_answers"]) == (1, 4, 25.0, False)
    assert counts(scores["all_needed_sections_given"]) == (3, 4, 75.0, False)  # chunk 1b counts as section 1
    assert counts(scores["faithfulness"]) == (4, 5, 80.0, False)
    assert counts(scores["citation_accuracy"]) == (4, 6, 66.6, False)  # rounded down
    assert scores["supported_by_cited"] == {"count": 3, "of": 5, "percent": 60.0}
    assert counts(scores["correct_refusals"]) == (1, 2, 50.0, False)
    assert counts(scores["wrong_refusals"]) == (1, 4, 25.0, False)
    assert scores["no_rule_wrongly"] == {"count": 1, "target": "0", "met": False, "ids": ["Q2"], "in_wrong_refusals": 0}
    assert scores["old_rule_as_current"] == {"count": 1, "target": "0", "met": False, "ids": ["Q6"]}
    assert scores["answered_but_not_covered"] == ["Q6"]
    assert scores["cost_per_1000_usd"] == 1.0 and scores["seconds"]["median"] == 3.5


def test_every_incomplete_answer_is_listed_with_what_was_wrong():
    scores = scored()
    assert scores["incomplete"] == [
        {"id": "Q2", "refused": False, "extra_contradicted": [],
         "points": [{"point": "d", "verdict": "left out", "section_given": False}]},
        {"id": "Q3", "refused": False, "points": [], "extra_contradicted": ["g"]},
        {"id": "Q4", "refused": True, "points": [], "extra_contradicted": []},
    ]  # fmt: skip
    assert scores["sections_missing"] == [{"id": "Q2", "sections": [["D", "none", "3"]]}]


def test_a_wrong_refusal_in_the_005_wording_says_there_is_no_rule():
    assert scored("005")["no_rule_wrongly"]["ids"] == ["Q2", "Q4"]
    assert scored("005")["no_rule_wrongly"]["in_wrong_refusals"] == 1


def test_a_target_is_met_exactly_at_its_limit():
    lines = [line(n, ANSWERED, ["1a"]) for n in range(1, 21)]
    questions = [question(n, [point("a", "1")]) for n in range(1, 21)]

    def met(right):
        verdicts = [verdict(n, [claim(True, True, True)], ["stated"], complete=n <= right) for n in range(1, 21)]
        return score(questions, lines, verdicts, CHUNKS, "009")["set2"]["complete_answers"]["met"]

    assert met(17) and not met(16)


@pytest.mark.parametrize("verdicts", [VERDICTS[:-1], VERDICTS + VERDICTS[:1], VERDICTS + [verdict(4, [])]])
def test_missing_repeated_or_unwanted_verdicts_are_refused(verdicts):
    with pytest.raises(ValueError, match="don't match the answers"):
        score(QUESTIONS, LINES, verdicts, CHUNKS, "009")


# The winner rule


def a_round(name, cost=1.0, denials=0, complete=30, refusals=8, faithful=95, cited=95, old=0):
    of_100 = lambda count: {"count": count, "of": 100}  # noqa: E731
    return {
        "name": name, "cost_per_1000_usd": cost, "no_rule_wrongly": {"count": denials}, "complete_answers": {"count": complete},
        "correct_refusals": {"count": refusals}, "faithfulness": of_100(faithful), "citation_accuracy": of_100(cited),
        "old_rule_as_current": {"count": old},
    }  # fmt: skip


@pytest.mark.parametrize(
    "rounds, winner",
    [
        # 1. Out, however good the rest is
        ([a_round("a"), a_round("b", complete=40, faithful=89)], "a"),
        ([a_round("a"), a_round("b", complete=40, cited=89)], "a"),
        ([a_round("a"), a_round("b", complete=40, old=1)], "a"),
        ([a_round("a", faithful=89), a_round("b", complete=10, faithful=90, cited=90)], "b"),
        # 2. Fewest denials come before more questions handled
        ([a_round("a", denials=1, complete=40), a_round("b")], "b"),
        # 3. Handled is complete answers and correct refusals together
        ([a_round("a", complete=31, refusals=5), a_round("b", complete=30, refusals=8)], "b"),
        # 4. Over 10% more expensive has to win by 2, or have fewer denials
        ([a_round("a"), a_round("b", cost=1.11, complete=31)], "a"),
        ([a_round("a"), a_round("b", cost=1.11, complete=32)], "b"),
        ([a_round("a"), a_round("b", cost=1.10, complete=31)], "b"),
        ([a_round("a", denials=1), a_round("b", cost=5.0, complete=20)], "b"),
        ([a_round("a"), a_round("b", cost=5.0, complete=40, denials=1)], "a"),
        # 5. Then faithfulness, then cost
        ([a_round("a"), a_round("b", cost=1.05, faithful=96)], "b"),
        ([a_round("a", cost=1.05), a_round("b")], "b"),
    ],
)
def test_the_winner_follows_the_rule_in_any_order(rounds, winner):
    assert pick_winner(rounds)["name"] == winner
    assert pick_winner(rounds[::-1])["name"] == winner


def test_no_round_wins_if_all_are_out():
    rounds = [a_round("a", old=1), a_round("b", faithful=80, cited=80)]
    assert pick_winner(rounds) is None
    assert [why_out(run) for run in rounds] == [["old_rule_as_current"], ["faithfulness", "citation_accuracy"]]


# Before against after


def test_a_group_shows_gains_losses_and_a_careful_verdict():
    before, after = scored(), copy.deepcopy(scored())
    after["complete_answers"] |= {"count": 6}
    before["faithfulness"] |= {"met": True}
    group = compare_group(before, after, {"Q1", "Q2"}, {"Q2", "Q3", "Q4", "Q5", "Q6", "Q7"}, {f"Q{n}" for n in range(1, 7)})
    assert (group["newly_complete"], group["no_longer_complete"]) == (["Q3", "Q4", "Q5", "Q6"], ["Q1"])  # Q7 isn't in this set
    assert group["sign_test"] == 0.375 and group["verdict"] == "no clear difference"
    assert group["more_complete_answers"] and group["targets_met_before_but_not_after"] == ["faithfulness"]
