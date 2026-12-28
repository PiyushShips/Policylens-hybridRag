"""005 T2: the paid call, against a fake OpenAI. Nothing here can reach the network."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from itertools import count

import httpx
import pytest
from langchain_core.messages import HumanMessage, SystemMessage

from policylens.answers.answer import AnswerError, ModelReply, UnreadableReply, answer_chain
from policylens.answers.model import (
    PRICES,
    CallFailed,
    Price,
    RawReply,
    Spending,
    SpendingLimit,
    estimate_cost,
    highest_cost,
    openai_call,
    paid_ask,
)

KEY = "sk-made-up-1234567890"
MESSAGES = [SystemMessage("Rules"), HumanMessage("Sections and a question")]
PRICE = PRICES["gpt-6-luna"]
GOOD = '{"claims": [{"text": "You get 25 days.", "sections": [1]}], "missing": null}'


def body(text=GOOD, status="completed", content=None, **changes):
    content = content or [{"type": "output_text", "text": text, "annotations": []}]
    return {
        "id": "r", "object": "response", "created_at": 1, "status": status, "model": "gpt-6-luna-2026",
        "output": [{"type": "message", "id": "m", "role": "assistant", "status": status, "content": content}],
        "usage": {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                  "output_tokens": 200, "output_tokens_details": {"reasoning_tokens": 50}, "total_tokens": 1200},
        "parallel_tool_calls": True, "tool_choice": "auto", "tools": [], **changes,
    }  # fmt: skip


COST = (1000 * 0.10 + 200 * 0.50) / 1_000_000  # $0.0002
CUT_OFF = body('{"claims": [], "miss', status="incomplete", incomplete_details={"reason": "max_output_tokens"})
DECLINED = body(content=[{"type": "refusal", "refusal": "I can't help."}])


def error(status, message="boom", /, **details):
    return httpx.Response(status, json={"error": {"message": message, **details}})


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """`fake(reply, reply, ...)` gives an `ask` that gets these replies in turn. The last one repeats."""
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    opened = []

    def make(*replies, **limits):
        requests, waits = [], []

        def handle(request):
            reply = replies[min(len(requests), len(replies) - 1)]
            requests.append(json.loads(request.content))
            if isinstance(reply, Exception):
                raise reply
            return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)

        client = httpx.Client(transport=httpx.MockTransport(handle))
        spending = Spending("test", tmp_path / "spending.json", **limits)
        opened.append(spending)
        ask = paid_ask(openai_call(ModelReply, "low", http_client=client), spending, ModelReply, wait=waits.append)
        ask.requests, ask.waits, ask.spending = requests, waits, spending
        return ask

    yield make
    for spending in opened:
        spending.close()


def saved(tmp_path):
    return json.loads((tmp_path / "spending.json").read_text())


def fine(reply):
    pass


# What is sent, and a normal reply


def test_a_good_reply_and_its_cost(fake, tmp_path):
    ask = fake(body())
    reply, usage = ask(MESSAGES, fine)
    assert reply.claims[0].text == "You get 25 days."
    assert (usage.input_tokens, usage.output_tokens, usage.attempts, usage.model) == (1000, 200, 1, "gpt-6-luna-2026")
    assert usage.cost_usd == COST
    assert saved(tmp_path)["total_usd"] == COST
    assert (saved(tmp_path)["runs"][0]["calls"], saved(tmp_path)["runs"][0]["failed_calls"]) == (1, 0)


def test_the_request_follows_the_plan(fake):
    ask = fake(body())
    ask(MESSAGES, fine)
    [sent] = ask.requests
    assert sent["model"] == "gpt-6-luna"
    assert sent["reasoning"] == {"effort": "low"}
    assert sent["max_output_tokens"] == 4000
    assert sent["store"] is False
    assert sent["prompt_cache_options"] == {"mode": "explicit"}
    assert sent["text"]["format"]["strict"] is True
    assert set(sent["text"]["format"]["schema"]["required"]) == {"claims", "missing"}


def test_the_whole_chain_with_the_fake_openai(fake):
    chunk = {"chunk_id": "HR-90:3:1", "doc_id": "HR-90", "doc_number": "HR-90", "title": "Leave", "chapter": "none",
             "effective_date": "2026-01-01", "status": "current", "section": "3", "heading": "Days", "first_page": 1,
             "last_page": 1, "text": "25 days."}  # fmt: skip
    chain = answer_chain(lambda *_: [("HR-90:3:1", 0.5)], {"HR-90:3:1": chunk}, fake(body()))
    assert chain.invoke({"set": 1, "question": "How much leave?"}).outcome == "answered"


# Failures (R7)


@pytest.mark.parametrize(
    "failure, message, billed",
    [
        (httpx.ReadTimeout("slow"), "didn't reply within 60 seconds", False),
        (httpx.ConnectError("no network"), "OpenAI call failed", False),
        (error(500), "boom", False),
        (error(429, "slow down"), "slow down", False),
        (body(status="failed", error={"code": "server_error", "message": "boom"}, usage=None), "boom", False),
        (CUT_OFF, "cut off", True),
        (body(status="incomplete", output=[], incomplete_details={"reason": "max_output_tokens"}), "cut off", True),
        (DECLINED, "safety system declined", True),
        (body("not json"), "isn't in the right form", True),
        (body('{"claims": "many", "missing": null}'), "isn't in the right form", True),
    ],
)
def test_a_failure_is_retried_twice_then_is_an_error(fake, tmp_path, failure, message, billed):
    ask = fake(failure)
    with pytest.raises(AnswerError, match=message):
        ask(MESSAGES, fine)
    assert len(ask.requests) == 3
    assert ask.waits == [1, 4]
    each = COST if billed else highest_cost(MESSAGES, ModelReply, PRICE, 4000)
    [run] = saved(tmp_path)["runs"]
    assert run["cost_usd"] == pytest.approx(3 * each, abs=1e-8)
    assert (run["calls"], run["failed_calls"]) == (3, 0 if billed else 3)


def test_a_retry_that_works_is_used_and_every_attempt_is_paid(fake, tmp_path):
    ask = fake(CUT_OFF, httpx.ReadTimeout("slow"), body())
    reply, usage = ask(MESSAGES, fine)
    assert reply.claims and usage.attempts == 3
    highest = highest_cost(MESSAGES, ModelReply, PRICE, 4000)
    assert usage.cost_usd == pytest.approx(2 * COST + highest, abs=1e-8)
    assert saved(tmp_path)["total_usd"] == pytest.approx(usage.cost_usd, abs=1e-8)
    assert (usage.input_tokens, usage.output_tokens) == (2000, 400)


def test_a_reply_that_fails_our_check_is_asked_again(fake):
    def check(reply):
        raise UnreadableReply("cites section 9")

    ask = fake(body())
    with pytest.raises(UnreadableReply, match="cites section 9"):
        ask(MESSAGES, check)
    assert len(ask.requests) == 3


@pytest.mark.parametrize(
    "failure", [error(401, f"bad key {KEY}"), error(400), error(429, "no credit", code="insufficient_quota")]
)
def test_a_failure_that_would_repeat_is_not_retried(fake, failure):
    ask = fake(failure)
    with pytest.raises(CallFailed):
        ask(MESSAGES, fine)
    assert len(ask.requests) == 1


# Spending limits (R14)


def test_an_estimate_above_the_run_limit_makes_no_call(fake):
    ask = fake(body())
    with pytest.raises(SpendingLimit, match=r"estimated at \$1\.0100, would pass the limit of \$1\.00 a run"):
        ask.spending.check_estimate(1.01)
    ask.spending.check_estimate(0.99)
    assert ask.requests == []


def test_an_estimate_above_what_is_left_makes_no_call(tmp_path):
    (tmp_path / "spending.json").write_text(json.dumps({"total_usd": 2.5, "runs": [{"cost_usd": 2.5}]}))
    with Spending("test", tmp_path / "spending.json") as spending:
        with pytest.raises(SpendingLimit, match=r"\$3\.00 for the whole feature"):
            spending.check_estimate(0.6)
        spending.check_estimate(0.4)


def test_a_run_stops_before_passing_its_limit(fake, tmp_path):
    highest = highest_cost(MESSAGES, ModelReply, PRICE, 4000)
    ask = fake(body(), run_limit=highest + 2.5 * COST)
    for _ in range(3):
        ask(MESSAGES, fine)
    with pytest.raises(SpendingLimit, match="a run"):
        ask(MESSAGES, fine)
    assert len(ask.requests) == 3
    assert saved(tmp_path)["total_usd"] == pytest.approx(3 * COST)


def test_the_feature_stops_before_passing_its_limit(tmp_path, fake):
    (tmp_path / "spending.json").write_text(json.dumps({"total_usd": 2.9999, "runs": [{"cost_usd": 2.9999}]}))
    ask = fake(body())
    with pytest.raises(SpendingLimit, match="whole feature"):
        ask(MESSAGES, fine)
    assert ask.requests == []


def test_the_limit_holds_with_four_calls_at_once(tmp_path):
    highest = highest_cost(MESSAGES, ModelReply, PRICE, 4000)
    limit = 10.5 * highest
    seen, together, lock = [], threading.Barrier(4, timeout=5), threading.Lock()
    started = count()

    def call(messages):
        if next(started) < 4:  # counted at the start: a finished call may begin its next one before the others end
            together.wait()  # proves that four calls really are open at once
        with lock:
            seen.append(json.loads((tmp_path / "spending.json").read_text())["total_usd"])
        return RawReply(json.loads(GOOD), None, 0, int(highest / PRICE.output * 1_000_000), 0, 0, "m")

    with Spending("test", tmp_path / "spending.json", run_limit=limit) as spending:
        ask = paid_ask(call, spending, ModelReply)

        def one(_):
            try:
                ask(MESSAGES, fine)
                return True
            except SpendingLimit:
                return False

        with ThreadPoolExecutor(4) as pool:
            answered = sum(pool.map(one, range(40)))
    assert answered == len(seen) == 10
    assert max(seen) <= limit
    assert saved(tmp_path)["total_usd"] <= limit


def test_a_crash_during_a_call_leaves_the_highest_cost_on_record(tmp_path):
    highest = highest_cost(MESSAGES, ModelReply, PRICE, 4000)
    during = []

    def call(messages):
        during.append(saved(tmp_path))
        raise KeyboardInterrupt

    with Spending("test", tmp_path / "spending.json") as spending, pytest.raises(KeyboardInterrupt):
        paid_ask(call, spending, ModelReply)(MESSAGES, fine)
    for record in (during[0], saved(tmp_path)):
        assert record["total_usd"] == pytest.approx(highest, abs=1e-8)


def test_runs_add_up(fake, tmp_path):
    for _ in range(2):
        ask = fake(body())
        ask(MESSAGES, fine)
        ask.spending.close()
    record = saved(tmp_path)
    assert len(record["runs"]) == 2
    assert record["total_usd"] == pytest.approx(2 * COST)


def test_two_paid_runs_cannot_happen_at_once(tmp_path):
    with Spending("first", tmp_path / "spending.json"), pytest.raises(SpendingLimit, match="in progress"):
        Spending("second", tmp_path / "spending.json")
    Spending("third", tmp_path / "spending.json").close()


def test_a_damaged_record_is_never_read_as_nothing_spent(tmp_path):
    (tmp_path / "spending.json").write_text("{")
    with pytest.raises(json.JSONDecodeError):
        Spending("test", tmp_path / "spending.json")


# Costs worked out by hand


@pytest.mark.parametrize(
    "tokens, dollars",
    [
        ((1_000_000, 0), 0.10),
        ((0, 1_000_000), 0.50),
        ((1400, 300), 0.00029),
        ((1000, 0, 400, 500), 0.0000765),  # 100 fresh, 400 cached, 500 written
    ],
)
def test_cost(tokens, dollars):
    assert PRICE == Price(input=0.10, output=0.50, cached_input=0.01, cache_write=0.125)
    assert PRICE.cost(*tokens) == pytest.approx(dollars)


def test_estimate():
    # 2 prompts of 5 words, and 100 tokens in each reply: (10 x $0.10 + 200 x $0.50) / 1,000,000
    assert estimate_cost([MESSAGES] * 2, 100, count=lambda text: len(text.split())) == pytest.approx(0.000101)


# The key (R15)


def test_the_key_never_appears(fake, tmp_path):
    for failure in (error(401, f"bad key {KEY}"), error(500, f"boom {KEY}"), httpx.ConnectError(KEY)):
        ask = fake(failure)
        with pytest.raises(CallFailed) as stopped:
            ask(MESSAGES, fine)
        assert KEY not in str(stopped.value)
        assert stopped.value.__cause__ is None and stopped.value.__context__ is None
        ask.spending.close()
    assert all(KEY not in path.read_text() for path in tmp_path.iterdir())


def test_no_key_stops_with_a_clear_message():
    with pytest.raises(CallFailed, match="OPENAI_API_KEY isn't set"):
        openai_call(ModelReply, "low")
