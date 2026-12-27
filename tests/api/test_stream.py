"""006 T2: checked claims one at a time, against a fake OpenAI. Nothing here can reach the network."""

import json
import traceback
from dataclasses import asdict

import httpx
import pytest

from policylens.answers.answer import ANSWERED, NOT_COVERED, PARTLY_ANSWERED, AnswerError, ModelReply, answer_chain, as_text
from policylens.answers.model import PRICES, CallFailed, highest_cost, openai_call, paid_ask
from policylens.answers.settings import API_WORDING, COMPLETE_WORDING, WORDING, AnswerSettings
from policylens.api.stream import ClaimReady, Discard, Finished, finished_claims, message, openai_stream, stream_answer

KEY = "sk-made-up-1234567890"
CHUNKS = {
    f"HR-90:{n}:1": {
        "chunk_id": f"HR-90:{n}:1", "set": 1, "doc_id": "HR-90", "doc_number": "HR-90", "title": "Made-up Policy",
        "version": "1.0", "effective_date": "2026-01-01", "status": "superseded" if n == 3 else "current",
        "chapter": "none", "section": str(n), "heading": f"Rule {n}", "first_page": 1, "last_page": 1, "text": f"Rule {n}.",
    }
    for n in range(1, 13)
}  # fmt: skip
QUESTION = "What are the rules?"
COST = (1000 * 0.10 + 200 * 0.50) / 1_000_000
USAGE = {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 200,
         "output_tokens_details": {"reasoning_tokens": 50}, "total_tokens": 1200}  # fmt: skip
OLD_LINES = (WORDING.not_covered, "Not covered by the policy documents", COMPLETE_WORDING.not_covered)


def reply(*claims, missing=None):
    return json.dumps({"claims": [{"text": text, "sections": sections} for text, sections in claims], "missing": missing})


TWO = reply(("First rule.", [1, 12]), ("Second rule.", [3]))


def whole(text, status="completed", content=None, **changes):
    content = content or [{"type": "output_text", "text": text, "annotations": []}]
    item = {"type": "message", "id": "m", "role": "assistant", "status": "completed", "content": content}
    return {"id": "r", "object": "response", "created_at": 1, "status": status, "model": "gpt-6-luna-2026", "output": [item],
            "usage": USAGE, "parallel_tool_calls": True, "tool_choice": "auto", "tools": [], **changes}  # fmt: skip


class Reply(httpx.SyncByteStream):
    """A streamed reply, a few letters at a time. `sent` shows how far it has got."""

    def __init__(self, text, size=4, stop_after=None, error=None, end="completed", refusal=None, final=None):
        self.text, self.size, self.stop_after, self.error = text, size, stop_after, error
        self.end, self.refusal, self.final = end, refusal, final
        self.sent, self.finished, self.closed = "", False, False

    def __iter__(self):
        number = 0

        def event(kind, **details):
            nonlocal number
            number += 1
            body = {"type": kind, "sequence_number": number, **details}
            return f"event: {kind}\ndata: {json.dumps(body)}\n\n".encode()

        place = {"item_id": "m", "output_index": 0, "content_index": 0}
        item = {"id": "m", "type": "message", "role": "assistant", "status": "in_progress", "content": []}
        yield event("response.created", response={**whole("", "in_progress"), "output": [], "usage": None})
        yield event("response.output_item.added", output_index=0, item=item)
        if self.refusal:
            yield event("response.content_part.added", **place, part={"type": "refusal", "refusal": ""})
            yield event("response.refusal.delta", **place, delta=self.refusal)
            yield event("response.refusal.done", **place, refusal=self.refusal)
            content = [{"type": "refusal", "refusal": self.refusal}]
            yield event("response.completed", response=whole("", content=content))
            return
        yield event("response.content_part.added", **place, part={"type": "output_text", "text": "", "annotations": []})
        for start in range(0, len(self.text), self.size):
            if self.stop_after is not None and start >= self.stop_after:
                if self.error:
                    raise self.error
                return  # the connection just ends
            piece = self.text[start : start + self.size]
            self.sent += piece
            yield event("response.output_text.delta", **place, delta=piece, logprobs=[])
        self.finished = True
        if self.end == "incomplete":
            details = {"reason": "max_output_tokens"}
            yield event("response.incomplete", response=whole(self.text, "incomplete", incomplete_details=details))
        elif self.end == "failed":
            problem = {"code": "server_error", "message": "boom"}
            yield event("response.failed", response=whole("", "failed", error=problem, usage=None))
        else:
            yield event("response.completed", response=whole(self.final or self.text))

    def close(self):
        self.closed = True


class Budget:
    def __init__(self):
        self.reserved, self.settled = [], []

    def reserve(self, highest):
        self.reserved.append(highest)

    def settle(self, reserved, actual):
        self.settled.append(actual)


@pytest.fixture
def ask(monkeypatch):
    """`ask(reply, reply, ...)` streams an answer from these replies in turn. The last one repeats."""
    monkeypatch.setenv("OPENAI_API_KEY", KEY)

    def make(*replies, sections=12, **options):
        requests, waits = [], []

        def handle(request):
            one = replies[min(len(requests), len(replies) - 1)]
            requests.append(json.loads(request.content))
            if isinstance(one, Exception):
                raise one
            if isinstance(one, httpx.Response):
                return one
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=one)

        client = httpx.Client(transport=httpx.MockTransport(handle))
        settings, budget = AnswerSettings(sections=sections), Budget()
        events = stream_answer(
            QUESTION, 1, search, CHUNKS, openai_stream(settings.reasoning, client), budget, settings, wait=waits.append, **options
        )
        make.requests, make.waits, make.budget = requests, waits, budget
        return events

    return make


def search(number, question, k):
    return [(chunk_id, round(0.9 - place / 100, 2)) for place, chunk_id in enumerate(CHUNKS)][:k]


def collect(events):
    """Every event, the claims left at the end, and the error if there was one."""
    seen, left, error = [], [], None
    try:
        for event in events:
            seen.append(event)
            if isinstance(event, ClaimReady):
                left.append({"text": event.text, "chunk_ids": event.chunk_ids})
            elif isinstance(event, Discard):
                left.clear()
    except AnswerError as problem:
        error = problem
    return seen, left, error


def test_the_first_claim_arrives_before_the_reply_ends(ask):
    slow = Reply(TWO)
    events = ask(slow)
    first = next(events)
    assert first.text == "First rule."
    assert first.chunk_ids == ["HR-90:1:1", "HR-90:12:1"]
    assert not slow.finished
    assert "Second rule." not in slow.sent
    rest = list(events)
    assert [type(event) for event in rest] == [ClaimReady, Finished]


@pytest.mark.parametrize("size", [1, 2, 3, 7, 1000])
@pytest.mark.parametrize(
    "text, outcome",
    [
        (TWO, ANSWERED),
        (reply(("First rule.", [1]), missing="Who approves it."), PARTLY_ANSWERED),
        (reply(missing="Whether pets are allowed."), NOT_COVERED),
        (reply(('Say "yes", [1] or {2}. \\ é 🙂', [2])), ANSWERED),
    ],
)
def test_the_claims_sent_equal_the_finished_answer(ask, text, outcome, size):
    seen, left, error = collect(ask(Reply(text, size)))
    assert error is None
    answer = seen[-1].answer
    assert answer.outcome == outcome
    assert left == answer.claims
    assert Discard() not in seen
    assert {c["chunk_id"] for e in seen[:-1] for c in e.citations} == {c["chunk_id"] for c in answer.citations}
    assert seen[-1].found == search(1, QUESTION, 12)
    assert answer.sections_used == list(CHUNKS)


def test_the_finished_answer_is_the_one_005_would_give(ask, monkeypatch):
    streamed = collect(ask(Reply(TWO)))[0][-1].answer.as_dict()
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=whole(TWO))))
    settings = AnswerSettings(sections=12)
    paid = paid_ask(openai_call(ModelReply, settings.reasoning, http_client=client), Budget(), ModelReply)
    old = answer_chain(search, CHUNKS, paid, settings).invoke({"set": 1, "question": QUESTION}).as_dict()
    assert streamed["usage"].pop("seconds") >= 0 and old["usage"].pop("seconds") >= 0
    assert streamed == old


def test_the_request_equals_005_except_for_streaming(ask):
    requests, short = [], reply(("A rule.", [1]))

    def handle(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json=whole(short))

    list(ask(Reply(short), sections=AnswerSettings().sections))
    [new] = ask.requests
    settings = AnswerSettings()
    client = httpx.Client(transport=httpx.MockTransport(handle))
    paid = paid_ask(openai_call(ModelReply, settings.reasoning, http_client=client), Budget(), ModelReply)
    answer_chain(search, CHUNKS, paid, settings).invoke({"set": 1, "question": QUESTION})
    [old] = requests
    assert (new.pop("stream"), old.pop("stream", False)) == (True, False)
    assert new == old
    assert (new["model"], new["reasoning"], settings.sections) == ("gpt-6-luna", {"effort": "medium"}, 8)


@pytest.mark.parametrize("number", [0, 13, -1])
def test_a_made_up_section_is_never_sent(ask, number):
    bad = reply(("Good rule.", [1]), ("Made-up rule.", [2, number]), ("Third rule.", [2]))
    seen, left, error = collect(ask(Reply(bad)))
    assert "Made-up rule." not in [event.text for event in seen if isinstance(event, ClaimReady)]
    assert left == []
    assert "cites section" in str(error)
    assert len(ask.requests) == 3


def test_a_made_up_section_in_the_last_claim_is_never_sent(ask):
    seen, left, error = collect(ask(Reply(reply(("Made-up rule.", [99])))))
    assert seen == [] and error


def test_a_bad_claim_stops_the_reply_at_once(ask):
    bad = Reply(reply(("Made-up rule.", [99]), *[(f"Rule {n}.", [1]) for n in range(50)]))
    collect(ask(bad, Reply(TWO)))
    assert not bad.finished and bad.closed


def test_a_claim_with_no_section_is_never_sent(ask):
    seen, _, error = collect(ask(Reply(reply(("No source.", []), ("Rule.", [1])))))
    assert seen == [] and "no section" in str(error)


def test_a_number_cut_in_half_is_never_used():
    text = reply(("First rule.", [1, 12]), ("Second rule.", [3]))
    for length in range(len(text) + 1):
        for claim in finished_claims(text[:length]):
            assert claim in json.loads(text)["claims"], text[:length]
    cut = text[: text.index("12") + 1]
    assert cut.endswith("[1, 1")
    assert finished_claims(cut) == []


def test_missing_written_first_does_not_release_an_unfinished_claim():
    assert finished_claims('{"missing": null, "claims": [{"text": "A rule.", "sections": [1') == []


BREAKS = {
    "ends early": dict(stop_after=75),
    "times out": dict(stop_after=75, error=httpx.ReadTimeout("slow")),
    "loses the connection": dict(stop_after=75, error=httpx.ReadError("gone")),
    "is cut short": dict(end="incomplete"),
    "fails at OpenAI": dict(end="failed"),
}


@pytest.mark.parametrize("name", BREAKS)
def test_a_break_after_a_claim_discards_it_then_tries_again(ask, name):
    good = reply(("A better answer.", [2]))
    seen, left, error = collect(ask(Reply(TWO, **BREAKS[name]), Reply(good)))
    assert error is None
    kinds = [type(event) for event in seen]
    assert kinds[0] is ClaimReady
    assert kinds[-3:] == [Discard, ClaimReady, Finished]
    assert left == seen[-1].answer.claims == [{"text": "A better answer.", "chunk_ids": ["HR-90:2:1"]}]
    assert seen[-1].answer.usage["attempts"] == 2
    assert ask.waits == [1]


@pytest.mark.parametrize("name", BREAKS)
def test_a_break_every_time_ends_in_an_error_with_no_claims_left(ask, name):
    seen, left, error = collect(ask(*[Reply(TWO, **BREAKS[name]) for _ in range(3)]))
    assert isinstance(error, AnswerError)
    assert left == []
    assert [type(event) for event in seen].count(Discard) == 3
    assert not any(isinstance(event, Finished) for event in seen)
    assert len(ask.requests) == 3 and ask.waits == [1, 4]


@pytest.mark.parametrize(
    "bad",
    [
        Reply("", refusal="I can't help."),
        Reply('{"claims": [], "missing": null}'),
        Reply("not the right form"),
        Reply('{"claims": "none", "missing": null}'),
        httpx.Response(500, json={"error": {"message": "boom"}}),
        httpx.ConnectTimeout("slow"),
    ],
    ids=["declined", "empty", "not JSON", "wrong form", "server error", "timeout"],
)
def test_a_failure_before_any_claim_is_an_error_and_has_nothing_to_discard(ask, bad):
    seen, left, error = collect(ask(bad))
    assert seen == [] and isinstance(error, AnswerError)
    assert len(ask.requests) == 3
    assert KEY not in "".join(traceback.format_exception(error))


def test_a_wrong_key_is_not_tried_again_and_never_shown(ask):
    refused = httpx.Response(401, json={"error": {"message": f"Incorrect API key provided: {KEY}"}})
    _, _, error = collect(ask(refused))
    assert len(ask.requests) == 1
    assert KEY not in "".join(traceback.format_exception(error))


def test_a_finished_reply_that_differs_from_the_claims_sent_is_refused(ask):
    """OpenAI's last event holds the whole reply again. What was shown must agree with the pieces."""
    seen, left, error = collect(ask(Reply(TWO)))
    assert left == seen[-1].answer.claims

    def two_versions(messages):
        from policylens.answers.model import RawReply

        yield TWO
        yield RawReply(json.loads(reply(("Something else.", [1]))), None, 10, 10, 0, 0, "m")

    events = stream_answer(QUESTION, 1, search, CHUNKS, two_versions, Budget(), AnswerSettings(sections=12), wait=lambda _: None)
    _, left, error = collect(events)
    assert left == [] and "doesn't match" in str(error)


def test_every_attempt_is_counted(ask):
    seen, _, _ = collect(ask(Reply(TWO, stop_after=75), Reply(TWO)))
    highest = ask.budget.reserved[0]
    assert ask.budget.reserved == [highest] * 2
    assert ask.budget.settled == [None, pytest.approx(COST)]  # no token count, so the highest cost stays
    assert seen[-1].answer.usage["cost_usd"] == pytest.approx(highest + COST)
    assert highest > highest_cost([], ModelReply, PRICES["gpt-6-luna"], 4000)


def test_a_visitor_who_leaves_stops_the_reply_and_it_still_counts(ask):
    slow = Reply(TWO)
    events = ask(slow)
    next(events)
    events.close()
    assert slow.closed and not slow.finished
    assert ask.budget.settled == [None]
    assert len(ask.requests) == 1


def test_no_retry_starts_with_too_little_time_left(ask):
    _, _, error = collect(ask(Reply(TWO, stop_after=10), time_left=lambda: 5.5))
    assert error and len(ask.requests) == 1 and ask.waits == []
    _, _, error = collect(ask(Reply(TWO, stop_after=10), Reply(TWO), time_left=lambda: 6.0))
    assert error is None and len(ask.requests) == 2


@pytest.mark.parametrize("question, found, words", [("  ", True, "empty"), (QUESTION, False, "no sections")])
def test_an_empty_question_or_search_is_an_error_with_no_call(question, found, words):
    def never(messages):
        raise AssertionError("called OpenAI")

    events = stream_answer(question, 1, search if found else lambda *_: [], CHUNKS, never, Budget())
    with pytest.raises(AnswerError, match=words):
        next(events)


def test_no_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(CallFailed, match="isn't set"):
        openai_stream("medium")


def test_the_new_lines_appear_exactly_and_the_old_ones_never(ask):
    nothing = collect(ask(Reply(reply(missing="Whether pets are allowed."))))[0][-1].answer
    part = collect(ask(Reply(reply(("A rule.", [1]), missing="Who approves it."))))[0][-1].answer
    everything = collect(ask(Reply(TWO)))[0][-1].answer
    assert message(nothing) == "I don't know. I didn't find an answer in the policy documents."
    assert message(part) == "I didn't find this part: Who approves it. The policies may still have a rule about it."
    assert message(everything) is None
    for answer in (nothing, part, everything):
        shown = f"{message(answer)} {as_text(answer, API_WORDING)} {json.dumps(answer.as_dict())}"
        assert not [line for line in OLD_LINES if line in shown]


def test_the_005_and_009_lines_have_not_changed():
    assert asdict(WORDING) == {
        "not_covered": "I don't know. The policy documents I have don't cover this.",
        "missing": "Not covered by the policy documents: {missing}",
    }
    assert COMPLETE_WORDING.missing.startswith("I didn't find this part: {missing}. The policies may still")
