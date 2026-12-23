"""005 T5: the answer scores, checked against an example worked out by hand."""

import pytest

from scripts.answers.score import pick_winner, score, share


def q(number, kind="fact", part="final", in_set=1):
    return {"id": f"S{in_set}-{number:03}", "set": in_set, "part": part, "type": kind, "answerable": kind != "unanswerable"}


QUESTIONS = [
    q(1), q(2), q(3), q(4, "current-version"), q(5, "current-version"), q(6, "unanswerable"), q(7, "unanswerable"),
    q(8, part="tuning"), q(1, in_set=2),
]  # fmt: skip
OUTCOMES = ["answered", "partly answered", "not covered", "answered", "answered", "not covered", "answered", "answered", "answered"]
LINES = [
    {"id": question["id"], "outcome": outcome, "usage": {"cost_usd": 0.0002 + n / 100_000, "seconds": 1.0 + n}}
    for n, (question, outcome) in enumerate(zip(QUESTIONS, OUTCOMES, strict=True))
]


def verdict(name, answer, *claims, old=False):
    """Each claim is (supported by cited, supported by given, [each citation])."""
    return {
        "id": name, "answer": answer, "old_rule_as_current": old,
        "claims": [{"supported_by_cited": c, "supported_by_given": g, "citations": [{"supports": s} for s in own]}
                   for c, g, own in claims],
    }  # fmt: skip


YES = (True, True, [True])
VERDICTS = [
    verdict("S1-001", "correct", YES, (True, True, [True, False])),
    verdict("S1-002", "incomplete", (False, True, [False])),
    verdict("S1-004", "correct", YES),
    verdict("S1-005", "wrong", (False, False, [False]), old=True),
    verdict("S1-007", "wrong", (False, False, [False])),
    verdict("S1-008", "correct", YES),
    verdict("S2-001", "correct", YES),
]


@pytest.fixture
def final():
    return score(QUESTIONS, LINES, VERDICTS)["set1_final"]


def counts(metric):
    return metric["count"], metric["of"], metric["percent"], metric["met"]


def test_scores_worked_out_by_hand(final):
    # Set 1 final has 7 questions: 5 answerable and 2 not. S1-003 and S1-006 were refused.
    assert final["questions"] == 7
    assert counts(final["correct_refusals"]) == (1, 2, 50.0, False)  # S1-006, but not S1-007
    assert counts(final["wrong_refusals"]) == (1, 5, 20.0, False)  # S1-003
    assert counts(final["faithfulness"]) == (4, 6, 66.6, False)  # 2 + 1 + 1 + 0 + 0 of 6 claims
    assert final["supported_by_cited"]["count"] == 3
    assert counts(final["citation_accuracy"]) == (3, 7, 42.8, False)
    assert counts(final["correct_answers"]) == (2, 5, 40.0, False)  # a wrong refusal isn't correct either
    assert final["partial_answers"] == 1
    assert final["not_correct"] == ["S1-002", "S1-003", "S1-005"]
    assert final["answered_but_not_covered"] == ["S1-007"]


def test_old_rules_are_counted_for_current_version_questions(final):
    assert final["old_rule_as_current"] == {
        "current_version_questions": 2, "count": 1, "target": "0", "met": False, "ids": ["S1-005"],
    }  # fmt: skip


def test_cost_and_time(final):
    # Costs are $0.00020 to $0.00026, so the average is $0.00023, or $0.23 for 1,000.
    assert final["cost_per_1000_usd"] == 0.23
    assert final["seconds"] == {"median": 4.0, "p95": 7.0, "longest": 7.0}


def test_groups_stay_separate():
    scores = score(QUESTIONS, LINES, VERDICTS)
    assert {name: group["questions"] for name, group in scores.items()} == {"set1_final": 7, "set1_tuning": 1, "set2": 1}
    assert counts(scores["set2"]["correct_answers"]) == (1, 1, 100.0, True)
    assert scores["set2"]["correct_refusals"]["percent"] is None


@pytest.mark.parametrize(
    "name, count, of, percent, met",
    [
        ("faithfulness", 899, 1000, 89.9, False),
        ("faithfulness", 8999, 10000, 89.9, False),  # never rounded up to 90
        ("faithfulness", 9, 10, 90.0, True),
        ("correct_refusals", 11, 13, 84.6, False),
        ("correct_refusals", 12, 13, 92.3, True),
        ("correct_refusals", 4, 5, 80.0, False),
        ("wrong_refusals", 3, 72, 4.2, True),  # rounded up
        ("wrong_refusals", 4, 72, 5.6, False),
        ("wrong_refusals", 0, 72, 0.0, True),
    ],
)
def test_percentages_are_rounded_against_us(name, count, of, percent, met):
    assert counts(share(count, of, name)) == (count, of, percent, met)


@pytest.mark.parametrize("change", [VERDICTS[:-1], [*VERDICTS, verdict("S1-003", "correct", YES)], [*VERDICTS, VERDICTS[0]]])
def test_verdicts_must_match_the_answers(change):
    with pytest.raises(ValueError):
        score(QUESTIONS, LINES, change)


# The tuning rule


def tuned(name, cost=0.2, correct=25, refusals=4, old=0, faithful=95, cited=95):
    return {
        "name": name, "cost_per_1000_usd": cost, "correct_answers": {"count": correct}, "correct_refusals": {"count": refusals},
        "old_rule_as_current": {"ids": ["x"] * old}, "faithfulness": {"count": faithful, "of": 100},
        "citation_accuracy": {"count": cited, "of": 100},
    }  # fmt: skip


@pytest.mark.parametrize(
    "other, winner",
    [
        ({"cost": 0.3, "correct": 26}, "first"),  # costs more, and only 1 question better
        ({"cost": 0.3, "correct": 26, "refusals": 5}, "other"),  # costs more, 2 better
        ({"cost": 0.3, "faithful": 100}, "first"),
        ({"cost": 0.3, "correct": 30, "old": 1}, "first"),  # an old rule as current loses, whatever else
        ({"cost": 0.21, "correct": 26}, "other"),  # about the same cost, so 1 question is enough
        ({"cost": 0.21, "faithful": 96}, "other"),
        ({"cost": 0.21, "cited": 96}, "other"),
        ({"cost": 0.21}, "first"),
        ({"cost": 0.1, "correct": 24}, "other"),  # cheaper, and only 1 question worse
        ({"cost": 0.1, "correct": 23}, "first"),
    ],
)
def test_the_winner_follows_the_plan(other, winner):
    runs = [tuned("first"), tuned("other", **other)]
    assert pick_winner(runs)["name"] == pick_winner(runs[::-1])["name"] == winner


def test_fewer_old_rules_wins_even_if_it_costs_more():
    assert pick_winner([tuned("first", old=1), tuned("other", cost=0.5, correct=20)])["name"] == "other"
