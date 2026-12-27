"""006 T5: asking through the API, on a real local server, with a made-up OpenAI behind it."""

import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
from dataclasses import replace

import httpx
import numpy as np
import pytest
import uvicorn

from policylens.api.app import create_app, visitor_of
from policylens.api.service import LABEL, WARNING
from policylens.api.settings import Limits, Settings
from policylens.api.usage import MemoryStore
from policylens.search.embeddings import DIMENSIONS, ROOT
from scripts.api.memory import free_port
from test_stream import OLD_LINES, Reply, reply
from tests_api_samples import made_folder

KEY = "sk-made-up-1234567890"
PAGE = "http://localhost:5173"
QUESTION = "Can I bring my purple giraffe?"
VISITOR = "203.0.113.7"
FIELDS = {
    "outcome", "claims", "citations", "missing", "sections_used", "usage", "message", "sections", "label", "warning",
}  # fmt: skip
ONE = reply(("First rule.", [1]))
TWO = reply(("First rule.", [1, 2]), ("Second rule.", [3]))
SECRETS = (KEY, "Traceback", str(ROOT), ".py", "site-packages", "OpenAI", "Error")


class FakeOpenAI:
    """Good vectors, and these replies in turn. The last one repeats."""

    def __init__(self):
        self.replies, self.vector, self.vectors, self.answers = [Reply(ONE)], None, 0, 0

    def __call__(self, request):
        if request.url.path.endswith("/embeddings"):
            self.vectors += 1
            if isinstance(self.vector, Exception):
                raise self.vector
            if self.vector:
                return self.vector
            data = [{"object": "embedding", "index": 0, "embedding": np.linspace(-1, 1, DIMENSIONS).tolist()}]
            usage = {"prompt_tokens": 7, "total_tokens": 7}
            return httpx.Response(200, json={"object": "list", "model": "m", "data": data, "usage": usage})
        one = self.replies[min(self.answers, len(self.replies) - 1)]
        self.answers += 1
        if isinstance(one, Exception):
            raise one
        if isinstance(one, httpx.Response):
            return one
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=one)

    @property
    def calls(self):
        return self.vectors + self.answers


class Paused(Reply):
    """A reply that stops after some letters until `go` is set."""

    def __init__(self, text, after):
        super().__init__(text)
        self.after, self.go, self.reached = after, threading.Event(), threading.Event()

    def __iter__(self):
        for piece in super().__iter__():
            if len(self.sent) >= self.after:
                self.reached.set()
                self.go.wait(10)
            yield piece


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    return made_folder(tmp_path_factory.mktemp("app"))


@pytest.fixture
def start(folder, tmp_path):
    """`start()` runs the real server on this computer, and gives a client for it."""
    running = []

    def go(seconds=30, data=folder, key=KEY, limits=Limits(), **changes):
        openai, store = FakeOpenAI(), MemoryStore()
        settings = replace(Settings(openai_key=key, data=data, limits=limits), **changes)
        fake = httpx.Client(transport=httpx.MockTransport(openai))
        app = create_app(settings, store, fake, seconds, wait=lambda _: None)
        port = free_port()
        server = uvicorn.Server(
            uvicorn.Config(app, port=port, log_level="warning", access_log=False, proxy_headers=False, timeout_graceful_shutdown=1)
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        until(lambda: server.started)
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20, trust_env=False)
        client.openai, client.store, client.app = openai, store, app
        running.append((client, server, thread))
        return client

    yield go
    for client, server, thread in running:
        client.close()
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive()


def until(true, seconds=8):
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "it never happened"
        time.sleep(0.01)


def events_of(text):
    parts = [part.split("\n") for part in text.strip().split("\n\n")]
    assert all(len(part) == 2 and part[0].startswith("event: ") and part[1].startswith("data: ") for part in parts)
    return [(part[0][7:], json.loads(part[1][6:])) for part in parts]


def ask(client, question=QUESTION, **headers):
    response = client.post("/api/ask", json={"question": question}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return events_of(response.text)


def only_error(events, code):
    """One error, last, that leaves no claim showing and gives nothing away."""
    assert [name for name, _ in events].count("error") == 1 and events[-1][0] == "error"
    assert "answer" not in [name for name, _ in events]
    left = []
    for name, details in events:
        left = [*left, details] if name == "claim" else [] if name == "discard" else left
    assert left == []
    details = events[-1][1]
    assert details["code"] == code
    assert "again" in details["message"]
    assert "don't know" not in details["message"]
    assert not [secret for secret in SECRETS if secret in json.dumps(events)]


# Answers


@pytest.mark.parametrize(
    "text, outcome, line",
    [
        (TWO, "answered", None),
        (
            reply(("First rule.", [1]), missing="Who approves it."),
            "partly answered",
            "I didn't find this part: Who approves it. The policies may still have a rule about it.",
        ),
        (
            reply(missing="Whether giraffes are allowed."),
            "not covered",
            "I don't know. I didn't find an answer in the policy documents.",
        ),
    ],
    ids=["answered", "partly", "not covered"],
)
def test_a_good_question_ends_with_one_full_answer(start, text, outcome, line):
    client = start()
    client.openai.replies = [Reply(text)]
    events = ask(client)
    names = [name for name, _ in events]
    assert names == ["claim"] * (len(names) - 1) + ["answer"]
    answer = events[-1][1]
    assert set(answer) == FIELDS
    assert (answer["outcome"], answer["message"]) == (outcome, line)
    sent = [{"text": claim["text"], "chunk_ids": claim["chunk_ids"]} for _, claim in events[:-1]]
    assert sent == answer["claims"]
    for _, claim in events[:-1]:
        assert [citation["chunk_id"] for citation in claim["citations"]] == claim["chunk_ids"]
    assert answer["label"] == LABEL == "Synthetic policies for a fictional company. Not real HR, legal or security advice."
    assert answer["warning"] == WARNING
    assert WARNING == "This answer may leave out a rule or exception. Check the policy before you act."
    assert not [old for old in OLD_LINES if old in json.dumps(events, ensure_ascii=False)]


def test_the_answer_shows_how_it_was_found(start):
    answer = ask(start())[-1][1]
    sections = answer["sections"]
    assert [section["rank"] for section in sections] == list(range(1, 9))
    assert [section["chunk_id"] for section in sections] == answer["sections_used"]
    scores = [section["score"] for section in sections]
    assert scores == sorted(scores, reverse=True) and len(set(scores)) > 1
    for section in sections:
        assert section["title"] == "Made-up Policy" and section["section"] and section["first_page"] == 1
        assert section["status"] == "current"


def test_the_cost_includes_the_questions_vector(start):
    answer = ask(start())[-1][1]
    assert answer["usage"]["cost_usd"] == pytest.approx(0.0002 + 7 * 0.02 / 1_000_000)


def test_the_first_claim_reaches_the_visitor_before_the_reply_ends(start):
    client = start()
    slow = Paused(TWO, after=len(TWO) - 30)
    client.openai.replies = [slow]
    with client.stream("POST", "/api/ask", json={"question": QUESTION}) as response:
        lines = response.iter_lines()
        assert next(lines) == "event: claim"
        assert "First rule." in next(lines)
        assert not slow.finished
        slow.go.set()
        assert "event: answer" in list(lines)


# Failures


def refuse_search(client):
    def broken(*_):
        raise RuntimeError(f"boom in {ROOT}/search.py")

    client.app.state.service._data.search.vector_search = broken


@pytest.mark.parametrize(
    "bad",
    [
        httpx.ReadTimeout("slow"),
        httpx.Response(500, json={"error": {"message": "boom"}}),
        httpx.Response(401, json={"error": {"message": f"Incorrect API key provided: {KEY}"}}),
        Reply("not the right form"),
        Reply(TWO, stop_after=75),
        Reply(reply(("Rule.", [99]))),
    ],
    ids=["timeout", "server error", "wrong key", "unreadable", "breaks off after a claim", "made-up section"],
)
def test_a_failed_answer_ends_with_one_error(start, bad):
    client = start()
    client.openai.replies = [bad]
    only_error(ask(client), "failed")


def test_a_failed_vector_ends_with_one_error_and_no_answer_call(start):
    client = start()
    client.openai.vector = httpx.Response(500, json={"error": {"message": "boom"}})
    only_error(ask(client), "failed")
    assert (client.openai.vectors, client.openai.answers) == (3, 0)


def test_a_failed_search_ends_with_one_error(start):
    client = start()
    refuse_search(client)
    only_error(ask(client), "failed")


def test_a_missing_key_ends_with_one_error(start):
    client = start(key="")
    only_error(ask(client), "failed")
    assert client.openai.calls == 0


@pytest.mark.parametrize("after", [1, len(TWO) - 30], ids=["before a claim", "after a claim"])
def test_an_answer_that_takes_too_long_is_an_error_within_the_limit(start, after):
    client = start(seconds=1)
    stuck = Paused(TWO, after)
    client.openai.replies = [stuck]
    started = time.monotonic()
    events = ask(client)
    assert 0.9 < time.monotonic() - started < 2.5
    only_error(events, "too_slow")
    assert ("claim" in [name for name, _ in events]) == (after > 1)
    stuck.go.set()
    until(lambda: client.store._being_written == 0)
    assert sum(client.store._cost.values()) > 0.0005  # the stuck call still counts
    client.openai.replies = [Reply(ONE)]
    assert ask(client)[-1][0] == "answer"


def test_a_repeat_that_would_pass_the_cost_limit_says_so(start):
    client = start(limits=Limits(cost_per_day_usd=0.0035))
    client.openai.replies = [Reply(TWO, stop_after=75), Reply(TWO)]
    client.app.state.service._usage._aside = 0.003
    events = ask(client)
    only_error(events, "cost_per_day")
    assert client.openai.answers == 1


# Refusals


def refusal(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"code", "message", "retry_after"} and body["code"] == code and body["message"]
    assert response.headers.get("retry-after") == (None if body["retry_after"] is None else str(body["retry_after"]))
    return body


@pytest.mark.parametrize("question, code", [("x" * 501, "question_length"), ("   ", "question_length")])
def test_a_question_of_the_wrong_length_is_refused(start, question, code):
    client = start()
    refusal(client.post("/api/ask", json={"question": question}), 422, code)
    assert client.openai.calls == 0


@pytest.mark.parametrize(
    "body",
    [b"", b"hello", b"[]", b"{}", b'{"question": 5}', b'{"question": null}', b'{"question": "\\ud800"}', b"[" * 8000,
     b'{"question": "' + b"x" * 20_000 + b'"}', b"\xff\xfe"],
)  # fmt: skip
def test_a_request_in_the_wrong_form_is_refused_in_plain_words(start, body):
    client = start()
    answer = refusal(client.post("/api/ask", content=body), 422, "bad_request")
    assert "500 characters" in answer["message"]
    assert client.openai.calls == 0


def test_the_longest_question_in_the_longest_form_fits(start):
    client = start()
    question = "🙂" * 500
    body = json.dumps({"question": question}).encode()  # 12 bytes for each one
    assert client.post("/api/ask", content=body).status_code == 200


@pytest.mark.parametrize("path, method", [("/api/ask", "POST"), ("/api/ask", "OPTIONS"), ("/anything", "GET")])
@pytest.mark.parametrize("origin", ["https://evil.example", "null", PAGE + ".evil.example", "http://localhost:5174"])
def test_a_page_from_another_address_is_refused(start, origin, path, method):
    client = start()
    headers = {"Origin": origin, "Access-Control-Request-Method": "POST"}
    response = client.request(method, path, content=json.dumps({"question": QUESTION}), headers=headers)
    refusal(response, 403, "not_allowed")
    assert "access-control-allow-origin" not in response.headers
    assert client.openai.calls == 0


def test_the_approved_page_may_ask(start):
    client = start()
    headers = {"Origin": PAGE, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    before = client.options("/api/ask", headers=headers)
    assert (before.status_code, before.headers["access-control-allow-origin"]) == (200, PAGE)
    response = client.post("/api/ask", json={"question": QUESTION}, headers={"Origin": PAGE})
    assert response.headers["access-control-allow-origin"] == PAGE
    assert events_of(response.text)[-1][0] == "answer"


@pytest.mark.parametrize(
    "limits, code",
    [
        (Limits(per_minute=2), "visitor_per_minute"),
        (Limits(per_day=2), "visitor_per_day"),
        (Limits(everyone_per_day=2), "everyone_per_day"),
    ],
)
def test_a_limit_is_refused_with_no_call_and_when_to_try_again(start, limits, code):
    client = start(limits=limits)
    ask(client), ask(client)
    before = client.openai.calls
    body = refusal(client.post("/api/ask", json={"question": QUESTION}), 429, code)
    assert body["retry_after"] > 0
    assert client.openai.calls == before


def test_the_cost_limit_is_refused_with_no_call(start):
    client = start(limits=Limits(cost_per_day_usd=0.0001))
    refusal(client.post("/api/ask", json={"question": QUESTION}), 429, "cost_per_day")
    assert client.openai.calls == 0


def test_a_4th_answer_at_once_is_refused(start):
    client = start()
    slow = [Paused(ONE, 1) for _ in range(3)]
    client.openai.replies = slow
    results = []
    threads = [threading.Thread(target=lambda: results.append(ask(client))) for _ in slow]
    for thread in threads:
        thread.start()
    until(lambda: all(one.reached.is_set() for one in slow))
    before = client.openai.calls
    refusal(client.post("/api/ask", json={"question": QUESTION}), 503, "at_once")
    assert client.openai.calls == before
    for one in slow:
        one.go.set()
    for thread in threads:
        thread.join(10)
    assert [events[-1][0] for events in results] == ["answer"] * 3
    client.openai.replies = [Reply(ONE)]
    assert ask(client)[-1][0] == "answer"


def test_an_app_with_no_data_says_it_is_not_ready(start, tmp_path):
    client = start(data=tmp_path / "nothing")
    body = refusal(client.post("/api/ask", json={"question": QUESTION}), 503, "not_ready")
    assert "again" in body["message"]
    assert client.openai.calls == 0


# Visitors


def test_a_made_up_address_does_not_get_past_the_limit(start):
    client = start(limits=Limits(per_minute=2))
    for number in range(2):
        ask(client, **{"X-Forwarded-For": f"203.0.113.{number}"})
    response = client.post("/api/ask", json={"question": QUESTION}, headers={"X-Forwarded-For": "203.0.113.99"})
    refusal(response, 429, "visitor_per_minute")


def test_behind_a_hosts_server_only_the_address_it_added_counts(start):
    client = start(limits=Limits(per_minute=1), trusted_proxies=1)
    ask(client, **{"X-Forwarded-For": f"198.51.100.1, {VISITOR}"})
    response = client.post("/api/ask", json={"question": QUESTION}, headers={"X-Forwarded-For": f"198.51.100.2, {VISITOR}"})
    refusal(response, 429, "visitor_per_minute")
    ask(client, **{"X-Forwarded-For": "203.0.113.8"})


@pytest.mark.parametrize(
    "proxies, passed_on, expected",
    [
        (0, ["9.9.9.9"], "10.0.0.1"),
        (1, [], "10.0.0.1"),
        (1, ["1.1.1.1, 2.2.2.2"], "2.2.2.2"),
        (1, ["1.1.1.1", "2.2.2.2"], "2.2.2.2"),
        (2, ["1.1.1.1, 2.2.2.2, 3.3.3.3"], "2.2.2.2"),
        (2, ["3.3.3.3"], "3.3.3.3"),
        (1, ["2001:db8:1:2:aaaa::1"], "2001:db8:1:2::/64"),
        (1, ["2001:db8:1:2:bbbb::9"], "2001:db8:1:2::/64"),
        (1, ["::ffff:1.2.3.4"], "1.2.3.4"),
    ],
)
def test_which_address_is_the_visitors(proxies, passed_on, expected):
    from starlette.requests import Request

    headers = [(b"x-forwarded-for", one.encode()) for one in passed_on]
    request = Request({"type": "http", "headers": headers, "client": ("10.0.0.1", 1234)})
    assert visitor_of(request, proxies) == expected


def test_a_visitor_who_leaves_has_the_cost_counted_and_the_place_freed(start):
    client = start()
    slow = Paused(TWO, after=len(TWO) - 30)
    client.openai.replies = [slow]
    with client.stream("POST", "/api/ask", json={"question": QUESTION}) as response:
        assert next(response.iter_lines()) == "event: claim"
        assert client.store._being_written == 1
    time.sleep(0.5)  # the server has to notice by itself, with nothing new to send
    slow.go.set()
    until(lambda: client.store._being_written == 0)
    assert not slow.finished
    assert client.openai.answers == 1
    assert sum(client.store._cost.values()) > 0.002  # the highest cost, because the reply was cut off
    assert client.store._everyone == 1


# Secrets and logs


def test_nothing_private_is_logged(start, caplog, capfd):
    caplog.set_level(logging.DEBUG, "policylens")
    caplog.set_level(logging.INFO)
    client = start(trusted_proxies=1)
    echo = httpx.Response(400, json={"error": {"message": f"Bad input: {QUESTION} with {KEY}"}})
    for bad in (Reply(ONE), Reply(TWO, stop_after=75), echo, httpx.ReadTimeout(QUESTION)):
        client.openai.replies, client.openai.answers = [bad], 0
        ask(client, **{"X-Forwarded-For": VISITOR})
    refuse_search(client)
    ask(client, **{"X-Forwarded-For": VISITOR})
    client.post("/api/ask", json={"question": QUESTION}, headers={"X-Forwarded-For": VISITOR})
    out, err = capfd.readouterr()
    written = caplog.text + out + err
    assert "no answer: CallFailed, OpenAI call failed (" in written
    assert "no answer: RuntimeError, unexpected" in written
    for private in (QUESTION, "giraffe", VISITOR, KEY):
        assert private not in written


def test_the_real_command_starts_and_writes_nothing_private(folder, tmp_path):
    port = free_port()
    environment = {**os.environ, "POLICYLENS_DATA": str(folder), "PORT": str(port), "POLICYLENS_TRUSTED_PROXIES": "1"}
    environment.pop("OPENAI_API_KEY", None)
    before = {path for path in folder.rglob("*")}
    command = [sys.executable, "-m", "policylens.api"]
    server = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:

            def answers():
                with socket.socket() as one:
                    return one.connect_ex(("127.0.0.1", port)) == 0

            until(answers, 30)
            only_error(ask(client, **{"X-Forwarded-For": VISITOR}), "failed")
    finally:
        server.terminate()
        written = server.communicate(timeout=15)[0]
    assert f"http://127.0.0.1:{port}" in written and "isn't set" in written
    assert "giraffe" not in written and VISITOR not in written
    assert {path for path in folder.rglob("*")} == before


def test_a_bad_setting_stops_the_command_and_is_named(monkeypatch, capsys):
    from policylens.api.__main__ import main

    monkeypatch.setenv("PORT", "many")
    assert main() == 1
    assert "PORT" in capsys.readouterr().err
