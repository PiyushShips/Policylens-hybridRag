"""Work out the answer scores. Set 1 tuning, Set 1 final and Set 2 are never combined.

Percentages are rounded against us: down when higher is better, up when lower is.
Every one comes with its counts. Targets are checked with the counts, not the
rounded percentage.
"""

from math import ceil
from statistics import median

from policylens.answers.answer import NOT_COVERED, PARTLY_ANSWERED
from scripts.eval.score import GROUPS

HIGH = {"faithfulness": 90, "citation_accuracy": 90, "correct_refusals": 85, "correct_answers": 85}  # at least
LOW = {"wrong_refusals": 5}  # at most
COSTS_MORE = 1.10  # over 10% more per answer


def share(count: int, of: int, name: str = "") -> dict:
    """A count, its total, the percentage and, for metrics with one, whether the target is met."""
    if name in LOW:
        percent, met = (-(-1000 * count // of) / 10, 100 * count <= LOW[name] * of) if of else (None, None)
        return {"count": count, "of": of, "percent": percent, "target": f"{LOW[name]}% or less", "met": met}
    percent = 1000 * count // of / 10 if of else None
    if name in HIGH:
        met = 100 * count >= HIGH[name] * of if of else None
        return {"count": count, "of": of, "percent": percent, "target": f"{HIGH[name]}% or more", "met": met}
    return {"count": count, "of": of, "percent": percent}


def groups_in(questions: list[dict], lines: list[dict]) -> dict[str, list[tuple[dict, dict]]]:
    """Each group's questions with their saved lines. Groups that weren't asked are left out."""
    by_id = {line["id"]: line for line in lines}
    pairs = {
        name: [(q, by_id[q["id"]]) for q in questions if (q["set"], q["part"]) == group and q["id"] in by_id]
        for name, group in GROUPS.items()
    }
    return {name: own for name, own in pairs.items() if own}


def count_outcomes(questions: list[dict], lines: list[dict]) -> dict:
    """What code can count alone, before any judging: refusals, cost and time (R11)."""
    counted = {}
    for name, own in groups_in(questions, lines).items():
        answerable = [line for question, line in own if question["answerable"]]
        unanswerable = [line for question, line in own if not question["answerable"]]
        costs = [line["usage"]["cost_usd"] for _, line in own]
        seconds = sorted(line["usage"]["seconds"] for _, line in own)
        counted[name] = {
            "questions": len(own),
            "correct_refusals": share(
                sum(line["outcome"] == NOT_COVERED for line in unanswerable), len(unanswerable), "correct_refusals"
            ),
            "wrong_refusals": share(
                sum(line["outcome"] == NOT_COVERED for line in answerable), len(answerable), "wrong_refusals"
            ),
            "partial_answers": sum(line["outcome"] == PARTLY_ANSWERED for _, line in own),
            "cost_per_1000_usd": ceil(round(sum(costs) / len(own) * 1000 * 10_000, 6)) / 10_000,
            "seconds": {
                "median": round(median(seconds), 2),
                "p95": seconds[ceil(0.95 * len(seconds)) - 1],
                "longest": seconds[-1],
            },
        }
    return counted


def score(questions: list[dict], lines: list[dict], verdicts: list[dict]) -> dict:
    """All the scores. `verdicts` has one line for each question that wasn't refused."""
    judged = {verdict["id"]: verdict for verdict in verdicts}
    expected = {line["id"] for line in lines if line["outcome"] != NOT_COVERED}
    if set(judged) != expected or len(judged) != len(verdicts):
        raise ValueError("the verdicts don't match the answers")
    scores = count_outcomes(questions, lines)
    for name, own in groups_in(questions, lines).items():
        own_verdicts = [judged[line["id"]] for _, line in own if line["id"] in judged]
        claims = [claim for verdict in own_verdicts for claim in verdict["claims"]]
        citations = [citation for claim in claims for citation in claim["citations"]]

        def correct(question: dict) -> bool:
            return question["id"] in judged and judged[question["id"]]["answer"] == "correct"

        answerable = [question for question, _ in own if question["answerable"]]
        current = [q["id"] for q in answerable if q["type"] == "current-version"]
        old_rule = [verdict["id"] for verdict in own_verdicts if verdict["old_rule_as_current"]]
        scores[name] |= {
            "faithfulness": share(sum(c["supported_by_given"] for c in claims), len(claims), "faithfulness"),
            "supported_by_cited": share(sum(c["supported_by_cited"] for c in claims), len(claims)),
            "citation_accuracy": share(sum(c["supports"] for c in citations), len(citations), "citation_accuracy"),
            "correct_answers": share(sum(map(correct, answerable)), len(answerable), "correct_answers"),
            "old_rule_as_current": {
                "current_version_questions": len(current),
                "count": len(set(old_rule) & set(current)),
                "target": "0",
                "met": not set(old_rule) & set(current),
                "ids": old_rule,  # in any type of question
            },
            "correct_by_type": {
                kind: share(sum(correct(q) for q in answerable if q["type"] == kind), sum(q["type"] == kind for q in answerable))
                for kind in sorted({q["type"] for q in answerable})
            },
            "not_correct": [q["id"] for q in answerable if not correct(q)],
            "answered_but_not_covered": [q["id"] for q, line in own if not q["answerable"] and line["outcome"] != NOT_COVERED],
        }
    return scores


def pick_winner(runs: list[dict]) -> dict:
    """The tuning rule in the plan, fixed before any score. `runs` are scores of the tuning questions.

    Runs are taken from cheapest to most expensive. One that costs over 10% more than the
    best so far must give an old rule as current less often, or handle 2 more questions.
    """

    def rank(run: dict) -> tuple:
        handled = run["correct_answers"]["count"] + run["correct_refusals"]["count"]
        shares = [run[k]["count"] / run[k]["of"] if run[k]["of"] else 0 for k in ("faithfulness", "citation_accuracy")]
        return (-len(run["old_rule_as_current"]["ids"]), handled, *shares)

    best, *others = sorted(runs, key=lambda run: run["cost_per_1000_usd"])
    for run in others:
        if run["cost_per_1000_usd"] > COSTS_MORE * best["cost_per_1000_usd"]:
            fewer_old_rules = rank(run)[0] > rank(best)[0]
            better = fewer_old_rules or (rank(run)[0] == rank(best)[0] and rank(run)[1] >= rank(best)[1] + 2)
        else:
            better = rank(run) > rank(best)
        if better:
            best = run
    return best
