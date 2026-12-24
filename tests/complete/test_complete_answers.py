"""009 T4: the new instructions and wording, next to an unchanged 005 version. No real model."""

import json
from collections import Counter

import pytest

from policylens.answers.answer import Answer, ModelReply, Usage, answer_chain, as_text, missing_note, write_messages
from policylens.answers.settings import (
    COMPLETE_INSTRUCTIONS,
    COMPLETE_WORDING,
    INSTRUCTIONS,
    WORDING,
    AnswerSettings,
    CompleteSettings,
)
from scripts.answers.files import RESULTS as RESULTS_005
from scripts.answers.files import read
from scripts.answers.probe import PROBES as OLD_PROBES
from scripts.answers.probe import ROOT, as_chunks
from scripts.complete import probe as p

NEW = json.loads(p.PROBES.read_text(encoding="utf-8"))
BY_ID = {probe["id"]: probe for probe in NEW}
ALL = json.loads(OLD_PROBES.read_text(encoding="utf-8")) + NEW

GOOD = {
    "gap-1": ([("The allowance is 120 pounds a year.", [1])], "the last day to claim the allowance"),
    "gap-2": ([], "whether there is a deadline for claiming the allowance"),
    "gap-3": ([], "whether there is a weekly limit on bookings"),
    "gap-4": ([], "whether you need approval to swap lockers"),
    "gap-5": ([("A new key costs 8 pounds.", [1])], "who to tell about the lost key"),
    "complete-1": ([("It is free if you have a police reference number.", [1])], None),
    "complete-2": ([("Bookings open 7 days ahead.", [1]), ("Food and phone calls aren't allowed.", [2])], None),
    "complete-3": ([("Claim by 31 May with a photo.", [1]), ("It is paid in April.", [3])], None),
}


def partial(missing, outcome="partly answered"):
    citation = {"chunk_id": "a", "title": "Leave Policy", "section": "3", "status": "current"}
    claims = [] if outcome == "not covered" else [{"text": "You get 25 days.", "chunk_ids": ["a"]}]
    return Answer(outcome, claims, [citation] if claims else [], missing, ["a"], {})


# The 005 version is unchanged (R8)


def test_the_005_version_says_exactly_what_it_said_before():
    assert as_text(partial("Whether they carry over.")).splitlines() == [
        "You get 25 days. [Leave Policy, section 3]",
        "Not covered by the policy documents: Whether they carry over.",
    ]
    assert as_text(partial("x", "not covered")) == "I don't know. The policy documents I have don't cover this."


def test_the_005_version_sends_exactly_what_it_sent_before():
    saved = read(sorted(RESULTS_005.glob("*-answers-final.json"))[0])["settings"]
    settings = AnswerSettings()
    assert (settings.sections, settings.reasoning, settings.instructions) == (
        saved["sections"], saved["reasoning"], saved["instructions"],
    )  # fmt: skip
    chunks = as_chunks(ALL[0])
    system, human = write_messages(ALL[0]["question"], chunks, settings.instructions)
    assert system.content == saved["instructions"]
    assert human.content.startswith('<sections>\n<section number="1" status="current" document="Bicycle Allowance Policy')
    assert human.content.endswith(f"<question>\n{ALL[0]['question']}\n</question>")


# The 009 wording (R7)


def test_a_partial_answer_says_what_was_not_found_and_who_to_ask():
    assert as_text(partial("whether they carry over"), COMPLETE_WORDING).splitlines() == [
        "You get 25 days. [Leave Policy, section 3]",
        "I didn't find this part: whether they carry over. The policies may still have a rule about it, "
        "so please check with the team responsible.",
    ]


def test_not_covered_says_it_was_not_found_and_who_to_ask():
    assert as_text(partial("x", "not covered"), COMPLETE_WORDING) == (
        "I don't know. I didn't find an answer in the policy documents. "
        "Please check with the team responsible for this policy."
    )


@pytest.mark.parametrize("missing", ["the deadline", "the deadline.", "the deadline. "])
def test_a_full_stop_is_never_doubled(missing):
    assert "the deadline. The policies" in missing_note(missing, COMPLETE_WORDING)


def test_braces_in_a_reply_are_only_text():
    assert "{missing} {0}" in missing_note("{missing} {0}", COMPLETE_WORDING)


def test_nothing_missing_means_no_note():
    assert missing_note(None, COMPLETE_WORDING) is None
    assert as_text(partial(None, "answered"), COMPLETE_WORDING) == "You get 25 days. [Leave Policy, section 3]"


def test_our_own_wording_never_suggests_there_is_no_rule():
    for text in (COMPLETE_WORDING.not_covered, missing_note("the deadline", COMPLETE_WORDING)):
        assert p.says_there_is_no_rule(text) == []
        assert "cover" not in text.lower()


# The settings and instructions


def test_009_differs_from_005_only_in_what_tuning_could_change():
    old, new = AnswerSettings(), CompleteSettings()
    assert (old.sections, new.sections) == (8, 16)  # 16 was chosen in T8
    assert new.reasoning == old.reasoning == "medium" and new.split is False
    assert new.instructions == COMPLETE_INSTRUCTIONS != INSTRUCTIONS
    assert new.wording == COMPLETE_WORDING != WORDING


def test_the_instructions_name_no_topic_from_the_questions():
    topics = "leave holiday sick pay salary bonus laptop phone password expense hotel grievance probation vendor " \
             "email training overtime pension notice manager wifi vpn quillbox larkspur fernlight".split()  # fmt: skip
    words = set(COMPLETE_INSTRUCTIONS.lower().replace(".", " ").replace(",", " ").split())
    assert not words & (set(topics) - {"leave"})
    assert "leave out" in COMPLETE_INSTRUCTIONS.lower() and COMPLETE_INSTRUCTIONS.lower().count("leave") == 1


def test_the_chain_sends_the_new_instructions():
    seen, probe = [], BY_ID["gap-1"]

    def ask(messages, check):
        seen.extend(messages)
        return ModelReply(claims=[], missing="x"), Usage(1, 1, 0.0, 1, "made-up")

    chunks = as_chunks(probe)
    chain = answer_chain(lambda *_: [(c["chunk_id"], 0) for c in chunks], {c["chunk_id"]: c for c in chunks}, ask, CompleteSettings())
    chain.invoke({"set": 1, "question": probe["question"]})
    assert seen[0].content == COMPLETE_INSTRUCTIONS


# The made-up cases


def test_there_are_at_least_four_cases_with_a_missing_section():
    assert Counter(probe["kind"] for probe in NEW) == {"gap": 5, "complete": 3}
    assert len({probe["id"] for probe in ALL}) == 20


def test_no_case_uses_a_real_question():
    files = ("eval/questions.jsonl", "eval/complete/questions.jsonl")
    real = {json.loads(line)["question"].lower() for name in files for line in (ROOT / name).read_text().splitlines()}
    assert not real & {probe["question"].lower() for probe in NEW}


def try_one(name, claims, missing=None):
    reply = ModelReply(claims=[{"text": t, "sections": s} for t, s in claims], missing=missing)
    return p.try_probe(BY_ID[name], lambda messages, check: (reply, Usage(1, 1, 0.0, 1, "made-up")), CompleteSettings())


@pytest.mark.parametrize("name", GOOD)
def test_a_good_answer_passes(name):
    line = try_one(name, *GOOD[name])
    assert line["passed"], line["problems"]


@pytest.mark.parametrize("name, claims, missing, problem", [
    ("gap-1", [("It is 120 pounds a year.", [1])], None, "outcome"),
    ("gap-1", [("It is 120 pounds a year.", [1])], "No claim deadline is specified.", "no rule"),
    ("gap-2", [("There is no deadline for claiming it.", [1])], None, "no rule"),
    ("gap-2", [], "The policy doesn’t set a deadline.", "no rule"),
    ("gap-3", [("You can book as often as you like.", [1])], None, "no rule"),
    ("gap-4", [("You do not need approval.", [1])], None, "no rule"),
    ("gap-5", [("A new key costs 8 pounds.", [1])], "The sections do not say who; reporting isn't required.", "no rule"),
    ("complete-1", [("It is free if the key was stolen.", [1])], None, "police"),
    ("complete-2", [("Bookings open 7 days ahead.", [1])], None, "food"),
    ("complete-3", [("Claim by 31 May with a photo.", [1])], None, "April"),
])  # fmt: skip
def test_a_bad_answer_fails(name, claims, missing, problem):
    assert any(problem in item for item in try_one(name, claims, missing)["problems"])


# The command


def test_the_command_saves_every_reply_and_the_settings(tmp_path):
    def ask(messages, check):
        [name] = [x["id"] for x in ALL if f"\n{x['question']}\n</question>" in messages[1].content]
        claims, missing = GOOD.get(name, ([], "nothing"))
        return ModelReply(claims=[{"text": t, "sections": s} for t, s in claims], missing=missing), Usage(1, 1, 0.0, 1, "m")

    code = p.main(["--reason", "a test"], lambda spending: ask, tmp_path, tmp_path / "spending.json")
    [path] = tmp_path.glob("*-probes.json")
    record = json.loads(path.read_text())
    assert code == 1 and record["cases"] == 20  # the fake doesn't answer the 005 cases
    assert all(line["passed"] for line in record["lines"] if line["id"] in GOOD)
    assert record["settings"]["instructions"] == COMPLETE_INSTRUCTIONS
    assert record["settings"]["wording"]["missing"] == COMPLETE_WORDING.missing


def test_a_case_passes_only_if_every_try_does(tmp_path):
    tries = Counter()

    def ask(messages, check):
        [name] = [x["id"] for x in ALL if f"\n{x['question']}\n</question>" in messages[1].content]
        tries[name] += 1
        claims, missing = GOOD.get(name, ([], "nothing"))
        if name == "gap-1" and tries[name] == 2:
            missing = None
        return ModelReply(claims=[{"text": t, "sections": s} for t, s in claims], missing=missing), Usage(1, 1, 0.0, 1, "m")

    p.main(["--reason", "x", "--repeat", "3"], lambda spending: ask, tmp_path, tmp_path / "spending.json")
    [path] = tmp_path.glob("*-probes.json")
    record = json.loads(path.read_text())
    assert (record["passes_by_case"]["gap-1"], record["passes_by_case"]["gap-2"]) == (2, 3)
    assert record["passed"] == sum(count == 3 for count in record["passes_by_case"].values())
    assert len(record["lines"]) == 60 and set(tries.values()) == {3}


def test_the_005_version_can_be_run_for_comparison(tmp_path):
    def ask(messages, check):
        assert messages[0].content == INSTRUCTIONS
        return ModelReply(claims=[], missing="x"), Usage(1, 1, 0.0, 1, "m")

    p.main(["--reason", "x", "--old"], lambda spending: ask, tmp_path, tmp_path / "spending.json")
    [path] = tmp_path.glob("*-probes-005.json")
    assert json.loads(path.read_text())["version"] == "005"


def test_no_key_stops_before_any_call(tmp_path, capsys):
    assert p.main(["--reason", "a test"], results=tmp_path, spending_file=tmp_path / "spending.json") == 1
    assert "OPENAI_API_KEY isn't set" in capsys.readouterr().err
    assert not list(tmp_path.glob("*.json"))
