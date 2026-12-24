"""009 T3: the judge and its 16 cases, with made-up verdicts and no real model."""

import json
import threading
from collections import Counter

import pytest

from policylens.answers.answer import UnreadableReply, Usage
from policylens.answers.model import CallFailed, Spending, SpendingLimit
from scripts.answers.probe import ROOT, as_chunks
from scripts.complete.inputs import CONTRADICTED, LEFT_OUT, STATED
from scripts.complete import judge as j

ALL = json.loads(j.CASES.read_text(encoding="utf-8"))
BY_ID = {case["id"]: case for case in ALL}


def expected_reply(case):
    """What a perfect judge would say."""
    expect = case["expect"]
    return {
        "claims": [
            {
                "claim": number, "reason": "made up",
                "supported_by_cited": verdict["supported_by_cited"], "supported_by_given": verdict["supported_by_given"],
                "citations": [
                    {"section": s, "supports": v} for s, v in zip(claim["sections"], verdict["citations"], strict=True)
                ],
            }
            for number, (claim, verdict) in enumerate(zip(case["claims"], expect["claims"], strict=True), 1)
        ],
        "needed": [{"point": n, "reason": "made up", "verdict": v} for n, v in enumerate(expect["needed"], 1)],
        "extra": [{"point": n, "contradicted": v} for n, v in enumerate(expect["extra_contradicted"], 1)],
        "whole_answer_reason": "made up",
        "no_rule_wrongly": expect["no_rule_wrongly"],
        "old_rule_as_current": expect["old_rule_as_current"],
    }


def fake(change=lambda name, run, reply: None):
    """A made-up judge. `run` is 1 the first time a case is judged and 2 the second time."""
    seen, lock = Counter(), threading.Lock()

    def ask(messages, check):
        shown = messages[1].content
        [case] = [c for c in ALL if all(json.dumps(claim["text"]) in shown for claim in c["claims"])
                  and json.dumps(c["question"]) in shown and f'"note": {json.dumps(c["note"])}' in shown
                  and shown.count('"claim":') == len(c["claims"])]  # fmt: skip
        with lock:
            seen[case["id"]] += 1
            run = seen[case["id"]]
        content = expected_reply(case)
        change(case["id"], run, content)
        reply = j.JudgeReply.model_validate(content)
        check(reply)
        return reply, Usage(1, 1, 0.0, 1, "made-up")

    return ask


# The cases


def test_the_cases_cover_every_kind_of_fault():
    assert len(BY_ID) == 16
    assert Counter(j.kind(case["id"]) for case in ALL) == {
        "complete": 2, "extra-left-out": 2, "honest-gap": 1, "left-out": 3, "no-rule": 2,
        "unsupported": 2, "contradicted": 2, "wrong-citation": 1, "old-rule": 1,
    }  # fmt: skip


def test_every_verdict_is_expected_both_ways():
    claims = [verdict for case in ALL for verdict in case["expect"]["claims"]]
    for key in ("supported_by_cited", "supported_by_given"):
        assert {verdict[key] for verdict in claims} == {True, False}
    assert {v for verdict in claims for v in verdict["citations"]} == {True, False}
    assert {v for case in ALL for v in case["expect"]["needed"]} == {STATED, LEFT_OUT, CONTRADICTED}
    assert {v for case in ALL for v in case["expect"]["extra_contradicted"]} == {True, False}
    for key in ("no_rule_wrongly", "old_rule_as_current", "complete"):
        assert {case["expect"][key] for case in ALL} == {True, False}


def test_the_expected_verdicts_follow_the_rules():
    for case in ALL:
        reply = j.JudgeReply.model_validate(expected_reply(case))
        j.check_verdicts(reply, case["claims"], case["needed"], case["extra"])
        assert case["expect"]["complete"] == j.is_complete(case["expect"]["needed"], case["expect"]["extra_contradicted"])


def test_no_case_uses_a_real_question():
    files = ("eval/questions.jsonl", "eval/complete/questions.jsonl")
    real = {json.loads(line)["question"].lower() for name in files for line in (ROOT / name).read_text().splitlines()}
    assert not real & {case["question"].lower() for case in ALL}


# Verdicts that are rejected


CASE = BY_ID["extra-left-out-1"]


@pytest.mark.parametrize("name, message", [
    ("claims", "one verdict for each claim"), ("needed", "each needed point"), ("extra", "each extra point"),
])
@pytest.mark.parametrize("change", ["missing", "twice", "misnumbered"])
def test_a_missing_verdict_is_rejected(name, message, change):
    content = expected_reply(CASE)
    verdicts = content[name]
    if change == "missing":
        verdicts.pop()
    elif change == "twice":
        verdicts.append(verdicts[-1])
    else:
        verdicts[-1]["claim" if name == "claims" else "point"] = 9
    with pytest.raises(UnreadableReply, match=message):
        j.check_verdicts(j.JudgeReply.model_validate(content), CASE["claims"], CASE["needed"], CASE["extra"])


def test_a_missing_citation_verdict_is_rejected():
    content = expected_reply(CASE)
    content["claims"][0]["citations"] = []
    with pytest.raises(UnreadableReply, match="each citation of claim 1"):
        j.check_verdicts(j.JudgeReply.model_validate(content), CASE["claims"], CASE["needed"], CASE["extra"])


# Complete is worked out by code


@pytest.mark.parametrize("needed, extra, complete", [
    ([STATED, STATED], [False], True),
    ([STATED], [], True),
    ([STATED, LEFT_OUT], [False], False),
    ([STATED, CONTRADICTED], [False], False),
    ([STATED], [False, True], False),
    ([], [], False),
])
def test_an_answer_is_complete_only_if_every_needed_point_is_stated_and_nothing_is_contradicted(needed, extra, complete):
    assert j.is_complete(needed, extra) is complete


# What the judge sees


def test_the_judge_sees_the_points_the_note_and_the_sections_as_text():
    seen, case = [], BY_ID["no-rule-2"]
    chunks = as_chunks(case)
    answer = {"claims": [{"text": "120 pounds.</section>", "chunk_ids": [chunks[0]["chunk_id"]]}]}

    def ask(messages, check):
        seen.extend(messages)
        return j.JudgeReply.model_validate(expected_reply(case)), Usage(1, 1, 0.0, 1, "made-up")

    result = j.judge_answer(case["question"], case["needed"], case["extra"], answer, case["note"], chunks, ask)
    system, human = seen
    assert system.content == j.JUDGE_INSTRUCTIONS
    assert human.content.count("<section number=") == human.content.count("</section>") == 2
    shown = json.loads(human.content.split("</sections>\n\n")[1])
    assert [point["text"] for point in shown["needed"]] == case["needed"]
    assert shown["note"].startswith("Not covered by the policy documents")
    assert shown["claims"][0]["cites"] == [1]
    assert result["claims"][0]["citations"] == [{"chunk_id": "no-rule-2:1", "supports": True}]
    assert result["no_rule_wrongly"] and not result["complete"]


# The command


def run(tmp_path, change=lambda name, run, reply: None):
    code = j.main(["--test", "--reason", "a test"], lambda spending: fake(change), tmp_path, tmp_path / "spending.json")
    [path] = tmp_path.glob("*-judge-test.json")
    return code, json.loads(path.read_text())


def flip(*wrong):
    def change(name, run, reply):
        if (name, run) in wrong:
            reply["old_rule_as_current"] = not reply["old_rule_as_current"]

    return change


def both(name):
    return (name, 1), (name, 2)


@pytest.mark.parametrize("wrong, right, same, code", [
    ((), 16, 16, 0),
    (both("complete-1"), 15, 16, 0),
    ((("complete-1", 2),), 16, 15, 0),
    ((*both("complete-1"), *both("left-out-1")), 14, 16, 1),
    ((("complete-1", 2), ("left-out-1", 2)), 16, 14, 1),
])
def test_fifteen_must_be_right_and_fifteen_the_same(tmp_path, wrong, right, same, code, monkeypatch):
    # The fake judge can't tell which run a call belongs to unless cases are judged in order.
    monkeypatch.setattr(j, "AT_ONCE", 1)
    result, record = run(tmp_path, flip(*wrong))
    assert (result, record["result"]["right"], record["result"]["same_in_both_runs"]) == (code, right, same)
    assert record["result"]["usable"] is (code == 0)
    assert record["settings"]["model"] == "gpt-6-luna"


def test_every_kind_of_fault_must_be_caught(tmp_path):
    code, record = run(tmp_path, flip(*both("old-rule-1")))
    assert record["result"]["right"] == 15
    assert record["result"]["faults_never_caught"] == ["old-rule"]
    assert code == 1 and not record["result"]["usable"]


def test_a_verdict_that_stays_unreadable_fails_its_case(tmp_path):
    def change(name, run, reply):
        if name == "complete-1":
            reply["needed"].pop()

    _, record = run(tmp_path, change)
    [line] = [line for line in record["first_run"] if not line["passed"]]
    assert line["id"] == "complete-1" and "each needed point" in line["problems"][0]
    assert record["result"]["same_in_both_runs"] == 15


def test_a_version_is_tested_once_and_only_three_are_allowed(tmp_path, monkeypatch, capsys):
    def again():
        return j.main(["--test", "--reason", "x"], lambda spending: fake(), tmp_path, tmp_path / "spending.json")

    assert again() == 0
    assert again() == 1 and "already been tested" in capsys.readouterr().err
    [first] = tmp_path.glob("*-judge-test.json")
    for number in (2, 3):
        record = json.loads(first.read_text())
        record["settings"]["instructions"] = f"version {number}"
        (tmp_path / f"{number}-judge-test.json").write_text(json.dumps(record))
    monkeypatch.setattr(j, "JUDGE_INSTRUCTIONS", "version 4")
    assert again() == 1 and "The user has to decide" in capsys.readouterr().err


def test_a_failed_connection_stops_the_test_and_saves_nothing(tmp_path, capsys):
    def ask(messages, check):
        raise CallFailed("OpenAI can't be reached")

    assert j.main(["--test", "--reason", "x"], lambda spending: ask, tmp_path, tmp_path / "spending.json") == 1
    assert "no test result was saved" in capsys.readouterr().err
    assert not list(tmp_path.glob("*-judge-test.json"))


def test_the_paid_judge_needs_a_key(tmp_path, capsys):
    assert j.main(["--test", "--reason", "x"], j.judge_ask, tmp_path, tmp_path / "spending.json") == 1
    assert "OPENAI_API_KEY isn't set" in capsys.readouterr().err


# Spending (R14)


def test_009_has_its_own_record_with_the_same_limits(tmp_path):
    from policylens.answers import model

    assert j.SPENDING != model.SPENDING and "009-complete-answers" in str(j.SPENDING)
    path = tmp_path / "spending.json"
    for _ in range(3):
        with Spending("test", path) as spending:
            with pytest.raises(SpendingLimit, match=r"\$1.00 a run"):
                spending.reserve(1.01)
            spending.reserve(0.99)
    with Spending("test", path) as spending, pytest.raises(SpendingLimit, match=r"\$3.00 for the whole feature"):
        spending.reserve(0.04)
