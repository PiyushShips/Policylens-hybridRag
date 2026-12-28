"""007 T1: the page tests' made-up replies must look exactly like the real API's."""

import json
import re

import pytest

from policylens.api.settings import Limits
from policylens.search.embeddings import ROOT
from test_app import ONE, QUESTION, TWO, ask, folder, refuse_search, start, until  # noqa: F401 (two are fixtures)
from test_app import Paused
from test_stream import Reply, reply
from tests_api_samples import made_folder

SAMPLES = json.loads((ROOT / "frontend/tests/samples.json").read_text(encoding="utf-8"))
REPLIES = {
    "answered": TWO,
    "partly answered": reply(("First rule.", [1]), missing="Who approves it."),
    "not covered": reply(missing="Whether giraffes are allowed."),
}


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


@pytest.fixture
def another(start, tmp_path):  # noqa: F811
    """`another()` starts a backend with its own folder, because only one can use an index at a time."""

    def go(**changes):
        place = tmp_path / str(len(list(tmp_path.iterdir())))
        place.mkdir()
        return start(**{"data": made_folder(place), **changes})

    return go


def shape(value):
    """The fields and types, without the values. A list is compared by its kinds of entry."""
    if isinstance(value, dict):
        return {name: shape(one) for name, one in value.items()}
    if isinstance(value, list):
        return sorted({json.dumps(shape(one), sort_keys=True) for one in value})
    return "number" if isinstance(value, (int, float)) else type(value).__name__


def wording(message):
    """The message without its numbers, which differ from one moment to the next."""
    return re.sub(r"\d+( (hour|minute|second)s?\b)?", "#", message)


@pytest.mark.parametrize("outcome", REPLIES)
def test_answers_have_the_real_fields_and_texts(start, outcome):  # noqa: F811
    client = start()
    client.openai.replies = [Reply(REPLIES[outcome])]
    events = ask(client)
    real, sample = events[-1][1], SAMPLES["answers"][outcome]
    assert real["outcome"] == sample["outcome"] == outcome
    assert shape(real) == shape(sample)
    assert len(real["sections"]) == len(sample["sections"])
    assert [real[field] for field in ("message", "label", "warning")] == [sample[field] for field in ("message", "label", "warning")]
    for name, claim in events[:-1]:
        assert name == "claim" and shape(claim) == shape(SAMPLES["claims"][0])


def test_the_sample_answers_agree_with_themselves():
    claims = SAMPLES["claims"]
    answer = SAMPLES["answers"]["answered"]
    assert answer["claims"] == [{"text": claim["text"], "chunk_ids": claim["chunk_ids"]} for claim in claims]
    assert answer["citations"] == [citation for claim in claims for citation in claim["citations"]]


def test_stream_errors_are_the_real_ones(another):
    found = {}
    client = another()
    refuse_search(client)
    found["failed"] = ask(client)[-1][1]

    client = another(seconds=0.5)
    slow = Paused(ONE, 1)
    client.openai.replies = [slow]
    found["too_slow"] = ask(client)[-1][1]
    slow.go.set()

    # Enough for the first try, but not for a second one.
    client = another(limits=Limits(cost_per_day_usd=0.0035))
    client.app.state.service._usage._aside = 0.003
    client.openai.replies = [Reply(TWO, stop_after=75)]
    found["cost_per_day"] = ask(client)[-1][1]

    samples = SAMPLES["stream_errors"]
    assert set(found) == set(samples)
    for code, real in found.items():
        assert shape(real) == shape(samples[code])
        assert (real["code"], wording(real["message"])) == (code, wording(samples[code]["message"]))


def test_refusals_are_the_real_ones(another, tmp_path):
    send = lambda client, question=QUESTION, **more: client.post("/api/ask", json={"question": question}, **more)  # noqa: E731
    client = another()
    found = {
        "question_length": send(client, "x" * 540),
        "bad_request": client.post("/api/ask", json={}),
        "not_allowed": send(client, headers={"Origin": "https://example.com"}),
        "not_found": client.get("/api/sources/nothing"),
        "cost_per_day": send(another(limits=Limits(cost_per_day_usd=0.0001))),
        "not_ready": send(another(data=tmp_path / "nothing")),
    }
    for code, limits in {
        "visitor_per_minute": Limits(per_minute=1),
        "visitor_per_day": Limits(per_day=1),
        "everyone_per_day": Limits(everyone_per_day=1),
    }.items():
        client = another(limits=limits)
        ask(client)
        found[code] = send(client)

    client = another(limits=Limits(at_once=1))
    slow = Paused(ONE, 1)
    client.openai.replies = [slow]
    with client.stream("POST", "/api/ask", json={"question": QUESTION}):
        until(slow.reached.is_set)
        found["at_once"] = send(client)
        slow.go.set()

    samples = SAMPLES["refusals"]
    assert set(found) == set(samples)
    for code, response in found.items():
        real, sample = response.json(), samples[code]
        assert response.status_code == sample["status"], code
        assert real["code"] == sample["body"]["code"] == code
        assert wording(real["message"]) == wording(sample["body"]["message"])
        assert shape(real) == shape(sample["body"]), code


def test_health_and_sources_are_the_real_ones(start, tmp_path):  # noqa: F811
    good, bad = start(), start(data=tmp_path / "nothing")
    for client, name in ((good, "ready"), (bad, "not ready")):
        real, sample = client.get("/api/health"), SAMPLES["health"][name]
        assert (real.status_code, real.json()) == (sample["status"], sample["body"])
    assert shape(good.get("/api/sources/HR-90:1:1").json()) == shape(SAMPLES["source"])


LENGTHS = json.loads((ROOT / "frontend/tests/lengths.json").read_text(encoding="utf-8"))


def test_question_lengths_are_counted_as_the_api_does(start):  # noqa: F811
    client = start(limits=Limits(per_minute=1000))
    for one in LENGTHS:
        response = client.post("/api/ask", json={"question": one["text"] * one["times"]})
        count = one["characters"]
        assert response.status_code == (200 if 1 <= count <= 500 else 422), one["about"]
        if count > 500:
            assert f"is {count} characters" in response.json()["message"], one["about"]
