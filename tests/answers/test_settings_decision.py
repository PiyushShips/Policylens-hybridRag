"""005 T6: the chosen settings follow the plan's rule, worked out here without `pick_winner`."""

import json

from policylens.answers.settings import AnswerSettings
from scripts.answers.files import RESULTS, answer_files, read
from scripts.answers.run import full_settings
from scripts.answers.score import pick_winner
from scripts.testset.questions import load

ROUNDS = [(read(path), read(path.with_name(f"{path.stem}-judged-1.1.json"))) for path in answer_files("tuning")]


def summary(answers, verdicts):
    """Recounted from the single verdicts, not read from the saved scores."""
    judged = {line["id"]: line for line in verdicts["lines"]}
    questions = [q for q in load() if q["set"] == 1 and q["part"] == "tuning"]
    lines = {line["id"]: line for line in answers["lines"]}
    correct = sum(q["answerable"] and judged.get(q["id"], {}).get("answer") == "correct" for q in questions)
    refused = sum(not q["answerable"] and lines[q["id"]]["outcome"] == "not covered" for q in questions)
    cost = sum(line["usage"]["cost_usd"] for line in answers["lines"]) / len(answers["lines"])
    return {"old": sum(v["old_rule_as_current"] for v in judged.values()), "correct": correct, "refused": refused, "cost": cost}


def test_round_3_wins_by_the_rule():
    one, two, three = (summary(*pair) for pair in ROUNDS)
    assert [(r["old"], r["correct"], r["refused"]) for r in (one, two, three)] == [(0, 23, 4), (0, 24, 5), (0, 26, 5)]
    # Each costs over 10% more than the one before, so each needs 2 more questions to win.
    assert two["cost"] > 1.1 * one["cost"] and three["cost"] > 1.1 * two["cost"]
    assert (two["correct"] + two["refused"]) - (one["correct"] + one["refused"]) >= 2
    assert (three["correct"] + three["refused"]) - (two["correct"] + two["refused"]) >= 2
    scores = [verdicts["scores"]["set1_tuning"] for _, verdicts in ROUNDS]
    assert pick_winner(scores) is scores[2]


def test_the_winner_meets_every_target():
    scores = ROUNDS[2][1]["scores"]["set1_tuning"]
    for name in ("correct_answers", "correct_refusals", "wrong_refusals", "faithfulness", "citation_accuracy", "old_rule_as_current"):
        assert scores[name]["met"], name


def test_the_code_uses_the_winning_settings():
    assert full_settings(AnswerSettings()) == ROUNDS[2][0]["settings"]


def test_all_probes_pass_with_the_winning_settings():
    runs = [json.loads(path.read_text()) for path in RESULTS.glob("*-probes.json")]
    chosen = AnswerSettings()
    own = [r for r in runs if (r["settings"]["sections"], r["settings"]["reasoning"], r["settings"]["instructions"])
           == (chosen.sections, chosen.reasoning, chosen.instructions)]  # fmt: skip
    assert own and all(run["passed"] == run["cases"] == 12 for run in own)
