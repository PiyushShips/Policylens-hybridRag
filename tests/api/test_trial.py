"""006 T3: live question vectors, and the script that tries the real OpenAI. All replies here are made up."""

import json
import traceback

import httpx
import numpy as np
import pytest

from policylens.answers.model import CallFailed, RawReply
from policylens.api.vectors import PRICE, question_vectors
from policylens.search.embeddings import DIMENSIONS
from scripts.api import trial
from scripts.api.trial import main, one_of_each_type
from tests_api_samples import made_folder, vector_of

KEY = "sk-made-up-1234567890"
TYPES = ("fact", "fact", "current-version", "process", "unanswerable", "exception", "two-sections")
QUESTIONS = [
    {"id": f"S1-{n:03}", "set": 1, "part": "tuning", "type": TYPES[n % len(TYPES)], "question": f"What is rule {n}?"}
    for n in range(35)
]


class Budget:
    def __init__(self):
        self.reserved, self.settled = [], []

    def reserve(self, highest):
        self.reserved.append(highest)

    def settle(self, reserved, actual):
        self.settled.append(actual)


@pytest.fixture
def vectors():
    """`vectors(reply, ...)` gives a `vector_of` that gets these replies in turn. The last one repeats."""

    def make(*replies, **options):
        requests, waits, budget = [], [], Budget()

        def handle(request):
            one = replies[min(len(requests), len(replies) - 1)]
            requests.append(json.loads(request.content))
            if isinstance(one, Exception):
                raise one
            return one

        client = httpx.Client(transport=httpx.MockTransport(handle))
        make.requests, make.waits, make.budget = requests, waits, budget
        return question_vectors(KEY, budget, client, wait=waits.append, **options)

    return make


def good(vector=None, tokens=7):
    data = [{"object": "embedding", "index": 0, "embedding": [0.5] * DIMENSIONS if vector is None else vector}]
    usage = {"prompt_tokens": tokens, "total_tokens": tokens}
    return httpx.Response(200, json={"object": "list", "model": "m", "data": data, "usage": usage})


def test_a_live_vector_is_asked_for_as_written_and_its_real_cost_is_counted(vectors):
    vector = vectors(good())("How many days?")
    assert (vector.shape, vector.dtype) == ((DIMENSIONS,), np.float32)
    [request] = vectors.requests
    assert (request["model"], request["input"]) == ("text-embedding-3-small", "How many days?")
    assert vectors.budget.settled == [pytest.approx(7 * PRICE / 1_000_000)]
    assert vectors.budget.reserved[0] >= vectors.budget.settled[0]


@pytest.mark.parametrize(
    "bad",
    [
        httpx.Response(500, json={"error": {"message": "boom"}}),
        httpx.ReadTimeout("slow"),
        good([0.5] * 10),
        good([0.0] * DIMENSIONS),
    ],
    ids=["server error", "timeout", "too short", "all zeros"],
)
def test_a_failed_vector_is_tried_3_times_then_is_an_error(vectors, bad):
    with pytest.raises(CallFailed):
        vectors(bad)("How many days?")
    assert len(vectors.requests) == 3 and vectors.waits == [1, 4]
    assert vectors.budget.settled == [None] * 3
    assert vectors(bad, good())("How many days?").any()


def test_a_wrong_key_is_not_tried_again_and_never_shown(vectors):
    refused = httpx.Response(401, json={"error": {"message": f"Incorrect API key provided: {KEY}"}})
    with pytest.raises(CallFailed) as caught:
        vectors(refused)("How many days?")
    assert len(vectors.requests) == 1
    assert KEY not in "".join(traceback.format_exception(caught.value))


def test_no_retry_starts_with_too_little_time_left(vectors):
    with pytest.raises(CallFailed):
        vectors(httpx.ReadTimeout("slow"), time_left=lambda: 5.5)("How many days?")
    assert len(vectors.requests) == 1


def test_no_key_is_an_error():
    with pytest.raises(CallFailed, match="isn't set"):
        question_vectors("", Budget())


# The script


def reply(claims, missing=None, size=5):
    text = json.dumps({"claims": claims, "missing": missing})

    def call(messages):
        for start in range(0, len(text), size):
            yield text[start : start + size]
        yield RawReply(json.loads(text), None, 1000, 200, 0, 0, "gpt-6-luna-2026")

    return call


TWO = reply([{"text": "First.", "sections": [1]}, {"text": "Second.", "sections": [2, 3]}])


def broken(messages):
    raise CallFailed("OpenAI call failed", retry=False)
    yield


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.setattr(trial, "git_state", lambda *_: {"git_commit": "abc1234def", "uncommitted_changes": False})
    folder = made_folder(tmp_path)
    file = tmp_path / "questions.jsonl"
    file.write_text("".join(json.dumps(question) + "\n" for question in QUESTIONS))
    results = tmp_path / "results"

    def go(call=TWO, live=vector_of, cost=0.0000001, **options):
        def make_live(key, spending):
            assert key == KEY

            def paid(text):
                spending.reserve(cost)
                spending.settle(cost, cost)
                go.vectors.append(text)
                return live(text)

            return paid

        go.vectors = []
        return main(
            ["--reason", "a test"], make_live=make_live, make_call=lambda reasoning: call, questions_file=file,
            data_folder=folder, saved=vector_of, results=results, **options,
        )  # fmt: skip

    go.saved = lambda: [json.loads(path.read_text()) for path in sorted(results.glob("*-trial.json"))]
    go.spending = lambda: json.loads((results / "spending.json").read_text())
    go.results = results
    return go


def test_a_good_run_passes_and_can_be_traced(run):
    assert run() == 0
    [record] = run.saved()
    assert record["passed"] is True
    assert record["sections"]["same_sections_in_the_same_order"] == record["sections"]["questions"] == 35
    assert len(record["answers"]) == 5
    for answer in record["answers"]:
        assert answer["claims_sent_equal_the_answer"] is True
        assert 0 <= answer["seconds_to_first_claim"] <= answer["seconds_to_finish"]
        assert len(answer["answer"]["sections_used"]) == 8
    assert record["run"]["git_commit"] == "abc1234def" and record["run"]["reason"] == "a test"
    assert record["prices_per_million_usd"]["text-embedding-3-small"] == 0.02
    assert record["settings"]["instructions"] and record["app_files_sha256"]
    assert not [key for key, value in record.items() if value in ("", None, {}, []) and key != "stopped"]


def test_the_cost_is_in_the_spending_record_and_adds_up(run):
    run()
    run()
    spending = run.spending()
    assert [one["name"] for one in spending["runs"]] == ["006 trial"] * 2
    assert spending["total_usd"] == pytest.approx(sum(one["cost_usd"] for one in run.saved()), abs=1e-7)
    assert spending["total_usd"] == pytest.approx(2 * (5 * 0.0002 + 40 * 0.0000001))


def test_no_file_holds_the_key(run):
    def leaks(messages):
        raise CallFailed(f"boom {KEY}", retry=False)
        yield

    run()
    assert run(leaks) == 1
    assert run.results.exists()
    assert not [path for path in run.results.iterdir() if KEY in path.read_text()]


def test_other_sections_stop_it_before_any_answer_and_are_saved(run, capsys):
    odd = "What is rule 4?"
    assert run(broken, live=lambda text: vector_of("something else" if text == odd else text)) == 1
    [record] = run.saved()
    assert record["passed"] is False
    [different] = record["sections"]["different"]
    assert different["id"] == "S1-004"
    assert different["saved"] != different["live"]
    assert record["answers"] == []
    assert "different: S1-004" in capsys.readouterr().out


def test_a_failed_answer_fails_the_run_but_is_saved(run):
    assert run(broken) == 1
    [record] = run.saved()
    assert [answer["error"] for answer in record["answers"]] == ["OpenAI call failed"] * 5
    assert record["cost_usd"] > 0


def test_nothing_found_has_no_first_claim_and_still_passes(run):
    assert run(reply([], missing="Whether pets are allowed.")) == 0
    answer = run.saved()[0]["answers"][0]
    assert answer["seconds_to_first_claim"] is None
    assert answer["message"].startswith("I don't know. I didn't find")


def test_the_spending_limit_stops_it_before_the_next_call(run):
    calls = []

    def counted(messages):
        calls.append(1)
        yield from TWO(messages)

    assert run(counted, spending_limit=0.003) == 1
    [record] = run.saved()
    assert "would pass the limit" in record["stopped"]
    assert 0 < len(calls) < 5
    assert run.spending()["total_usd"] <= 0.003
    before = len(calls)
    assert run(counted, spending_limit=0.002) == 1
    assert len(calls) == before


def test_the_limit_stops_vectors_too(run):
    assert run(cost=0.3) == 1
    assert len(run.vectors) == 3
    assert run.saved()[0]["answers"] == []


def test_uncommitted_code_is_refused_before_any_call(run, monkeypatch, capsys):
    monkeypatch.setattr(trial, "git_state", lambda *_: {"git_commit": "abc", "uncommitted_changes": True})
    assert run() == 1
    assert run.vectors == [] and not run.results.exists()
    assert "Commit them first" in capsys.readouterr().err


def test_the_five_answers_are_of_different_types():
    picked = one_of_each_type(QUESTIONS)
    assert [question["type"] for question in picked] == ["fact", "current-version", "process", "unanswerable", "exception"]
