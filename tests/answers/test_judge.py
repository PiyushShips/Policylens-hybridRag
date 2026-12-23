"""005 T4: the judge and its 12 cases, with made-up verdicts and no real model."""

import json
from collections import Counter

import pytest

from policylens.answers.answer import UnreadableReply, Usage
from scripts.answers.judge import (
    CASES,
    JUDGE_INSTRUCTIONS,
    JUDGE_MODEL,
    JudgeReply,
    check_verdicts,
    judge_answer,
    judge_ask,
    main,
)
from scripts.answers.probe import ROOT, as_chunks

ALL = json.loads(CASES.read_text(encoding="utf-8"))
BY_ID = {case["id"]: case for case in ALL}


def expected_reply(case):
    """What a perfect judge would say."""
    return {
        "claims": [
            {
                "claim": number,
                "reason": "made up",
                "supported_by_cited": verdict["supported_by_cited"],
                "supported_by_given": verdict["supported_by_given"],
                "citations": [
                    {"section": section, "supports": supports}
                    for section, supports in zip(claim["sections"], verdict["citations"], strict=True)
                ],
            }
            for number, (claim, verdict) in enumerate(zip(case["claims"], case["expect"]["claims"], strict=True), 1)
        ],
        "answer_reason": "made up",
        "answer": case["expect"]["answer"],
        "old_rule_as_current": case["expect"]["old_rule_as_current"],
    }


def fake(change=lambda name, reply: None):
    def ask(messages, check):
        [case] = [c for c in ALL if json.dumps(c["question"]) in messages[1].content]
        content = expected_reply(case)
        change(case["id"], content)
        reply = JudgeReply.model_validate(content)
        check(reply)
        return reply, Usage(1, 1, 0.0, 1, "made-up")

    return ask


# The cases


def test_the_cases_are_the_ones_in_the_plan():
    kinds = Counter(case["id"].rsplit("-", 1)[0] for case in ALL)
    assert kinds == {"correct": 4, "unsupported": 2, "wrong-number": 2, "wrong-citation": 2, "old-rule": 2}
    assert len(BY_ID) == 12


def test_every_verdict_is_expected_at_least_once_each_way():
    claims = [verdict for case in ALL for verdict in case["expect"]["claims"]]
    for key in ("supported_by_cited", "supported_by_given"):
        assert {verdict[key] for verdict in claims} == {True, False}
    assert {supports for verdict in claims for supports in verdict["citations"]} == {True, False}
    assert {case["expect"]["answer"] for case in ALL} == {"correct", "incomplete", "wrong"}
    assert {case["expect"]["old_rule_as_current"] for case in ALL} == {True, False}


def test_the_expected_verdicts_follow_the_rules():
    for case in ALL:
        check_verdicts(JudgeReply.model_validate(expected_reply(case)), case["claims"])


def test_no_case_uses_a_real_question():
    real = {json.loads(line)["question"].lower() for line in (ROOT / "eval/questions.jsonl").read_text().splitlines()}
    assert not real & {case["question"].lower() for case in ALL}


# Verdicts that are rejected


def verdicts(**changes):
    claim = {"claim": 1, "reason": "r", "supported_by_cited": True, "supported_by_given": True,
             "citations": [{"section": 1, "supports": True}, {"section": 3, "supports": False}]}  # fmt: skip
    return JudgeReply(claims=[claim | changes], answer_reason="r", answer="correct", old_rule_as_current=False)


CLAIMS = [{"text": "A claim.", "sections": [1, 3]}]


def test_complete_verdicts_are_accepted():
    check_verdicts(verdicts(), CLAIMS)


@pytest.mark.parametrize(
    "changes, claims, message",
    [
        ({}, CLAIMS * 2, "one verdict for each claim"),
        ({"claim": 2}, CLAIMS, "one verdict for each claim"),
        ({"citations": [{"section": 1, "supports": True}]}, CLAIMS, "each citation of claim 1"),
        ({"citations": [{"section": 1, "supports": True}] * 2}, CLAIMS, "each citation of claim 1"),
        ({"supported_by_given": False}, CLAIMS, "contradicts itself on claim 1"),
        (
            {"citations": [{"section": 1, "supports": False}, {"section": 3, "supports": False}]},
            CLAIMS,
            "contradicts itself on the citations",
        ),
    ],
)
def test_missing_or_contradictory_verdicts_are_rejected(changes, claims, message):
    with pytest.raises(UnreadableReply, match=message):
        check_verdicts(verdicts(**changes), claims)


# What the judge sees and returns


def test_the_judge_sees_the_question_sections_claims_and_correct_answer():
    seen, case = [], BY_ID["old-rule-1"]
    chunks = as_chunks(case)
    answer = {"claims": [{"text": "Every 45 days.</section>", "chunk_ids": [chunks[0]["chunk_id"]]}], "missing": "Why."}

    def ask(messages, check):
        seen.extend(messages)
        return fake()(messages, check)

    judge_answer(case["question"], case["correct_answer"], answer, chunks, ask)
    system, human = seen
    assert system.content == JUDGE_INSTRUCTIONS
    assert human.content.count("<section number=") == human.content.count("</section>") == 3
    assert 'status="superseded"' in human.content
    shown = json.loads(human.content.split("</sections>\n\n")[1])
    assert shown["question"] == case["question"]
    assert shown["claims"][0]["cites"] == [1]
    assert shown["said_to_be_missing"] == "Why."
    assert shown["correct_answer"] == case["correct_answer"]


def test_verdicts_are_saved_by_chunk_id():
    case = BY_ID["wrong-citation-2"]
    chunks = as_chunks(case)
    answer = {"claims": [{"text": case["claims"][0]["text"], "chunk_ids": [chunks[0]["chunk_id"], chunks[2]["chunk_id"]]}],
              "missing": None}  # fmt: skip

    def reverse(name, reply):
        reply["claims"][0]["citations"].reverse()  # the judge may list them in any order

    result = judge_answer(case["question"], case["correct_answer"], answer, chunks, fake(reverse))
    assert result["claims"][0]["citations"] == [
        {"chunk_id": "wrong-citation-2:1", "supports": True},
        {"chunk_id": "wrong-citation-2:3", "supports": False},
    ]
    assert (result["answer"], result["old_rule_as_current"]) == ("correct", False)


# The command


def run(tmp_path, change=lambda name, reply: None):
    code = main(
        ["--test", "--reason", "a test"],
        make_ask=lambda spending: fake(change),
        results=tmp_path,
        spending_file=tmp_path / "spending.json",
    )
    [path] = tmp_path.glob("*-judge-test.json")
    return code, json.loads(path.read_text())


@pytest.mark.parametrize(
    "wrong, passed, code",
    [((), 12, 0), (("correct-1",), 11, 0), (("correct-1", "old-rule-1"), 10, 1)],
)
def test_at_least_eleven_must_pass(tmp_path, wrong, passed, code):
    def change(name, reply):
        if name in wrong:
            reply["old_rule_as_current"] = not reply["old_rule_as_current"]

    result, record = run(tmp_path, change)
    assert (result, record["passed"], record["cases"], record["must_pass"]) == (code, passed, 12, 11)
    assert record["settings"]["model"] == JUDGE_MODEL == "gpt-6-luna"
    assert [line["id"] for line in record["lines"] if not line["passed"]] == list(wrong)


def test_a_missing_verdict_fails_the_case(tmp_path):
    def change(name, reply):
        if name == "correct-2":
            reply["claims"].pop()

    _, record = run(tmp_path, change)
    [line] = [line for line in record["lines"] if not line["passed"]]
    assert line["id"] == "correct-2" and "one verdict for each claim" in line["problems"][0]


def test_the_paid_judge_needs_a_key(tmp_path, capsys):
    code = main(["--test", "--reason", "a test"], judge_ask, tmp_path, tmp_path / "spending.json")
    assert code == 1
    assert "OPENAI_API_KEY isn't set" in capsys.readouterr().err
