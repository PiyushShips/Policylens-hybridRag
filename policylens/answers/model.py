"""The paid OpenAI call, with a time limit, retries and spending limits.

The highest possible cost of a call is written down before the call is made, and
corrected afterwards. So the limits hold with several calls at once, and a crash
can only leave the record too high, never too low.
"""

import fcntl
import json
import os
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from langchain_core.messages import BaseMessage
from pydantic import BaseModel, ValidationError

from policylens.answers.answer import AnswerError, Ask, UnreadableReply, Usage
from policylens.answers.settings import MAX_REPLY_TOKENS, MODEL, RETRIES, TIME_LIMIT_SECONDS
from policylens.search.embeddings import KEY_NAME, ROOT, safe_message

SPENDING = ROOT / "eval/results/005-answers/spending.json"
RUN_LIMIT_USD = 1.0
FEATURE_LIMIT_USD = 3.0
HIDDEN_TOKENS = 500  # room for what OpenAI adds to a prompt
WAIT_SECONDS = (1, 4)  # before the first and second retry


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens. From OpenAI's pricing page, checked 2026-12-23."""

    input: float
    output: float
    cached_input: float
    cache_write: float

    def cost(self, input_tokens: int, output_tokens: int, cached: int = 0, written: int = 0) -> float:
        fresh = input_tokens - cached - written
        total = fresh * self.input + cached * self.cached_input + written * self.cache_write
        return (total + output_tokens * self.output) / 1_000_000


PRICES = {MODEL: Price(input=0.10, output=0.50, cached_input=0.01, cache_write=0.125)}


class SpendingLimit(Exception):
    """A limit would be passed. The whole run has to stop, not just one question."""


class CallFailed(AnswerError):
    """OpenAI gave no usable reply. The message is safe to show: it never has the key."""

    def __init__(self, message: str, retry: bool = True):
        super().__init__(message)
        self.retry = retry


@dataclass(frozen=True)
class RawReply:
    """What came back, whether or not it can be used."""

    content: dict | None
    problem: str | None  # why it can't be used
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    written_tokens: int
    model: str


Call = Callable[[list[BaseMessage]], RawReply]


class Spending:
    """The saved record of every paid run. Only one run can have it open at a time."""

    def __init__(
        self,
        name: str,
        path: Path = SPENDING,
        run_limit: float = RUN_LIMIT_USD,
        feature_limit: float = FEATURE_LIMIT_USD,
    ):
        self.path, self.run_limit, self.feature_limit = path, run_limit, feature_limit
        self._thread_lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._folder = os.open(path.parent, os.O_RDONLY)
        try:
            fcntl.flock(self._folder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # A damaged file stops the run here. It is never treated as "nothing spent".
            self._runs = json.loads(path.read_text(encoding="utf-8"))["runs"] if path.exists() else []
        except BlockingIOError:
            os.close(self._folder)
            raise SpendingLimit("another paid run is in progress") from None
        except BaseException:
            os.close(self._folder)
            raise
        self._run = {
            "started": datetime.now().astimezone().isoformat(timespec="seconds"),
            "name": name,
            "calls": 0,
            "failed_calls": 0,
            "cost_usd": 0.0,
        }

    def __enter__(self) -> "Spending":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def close(self) -> None:
        if self._folder is not None:
            os.close(self._folder)  # also lets go of the lock
            self._folder = None

    @property
    def run_cost(self) -> float:
        return self._run["cost_usd"]

    @property
    def total(self) -> float:
        return sum(run["cost_usd"] for run in self._runs) + self.run_cost

    def _check(self, extra: float, what: str) -> None:
        if self.run_cost + extra > self.run_limit:
            raise SpendingLimit(f"{what} would pass the limit of ${self.run_limit:.2f} a run")
        if self.total + extra > self.feature_limit:
            raise SpendingLimit(f"{what} would pass the limit of ${self.feature_limit:.2f} for the whole feature")

    def check_estimate(self, estimate: float) -> None:
        """Before the first call: is the whole run likely to fit?"""
        self._check(estimate, f"this run, estimated at ${estimate:.4f},")

    def reserve(self, highest: float) -> None:
        """Before each call: count its highest possible cost as spent."""
        with self._thread_lock:
            self._check(highest, "the next call")
            self._run["calls"] += 1
            self._run["cost_usd"] += highest
            self._write()

    def settle(self, reserved: float, actual: float | None) -> None:
        """After each call: correct the cost. Without a token count, the highest cost stays."""
        with self._thread_lock:
            if actual is None:
                self._run["failed_calls"] += 1
            else:
                self._run["cost_usd"] += actual - reserved
            self._write()

    def _write(self) -> None:
        runs = [*self._runs, {**self._run, "cost_usd": round(self.run_cost, 8)}]
        content = json.dumps({"total_usd": round(self.total, 8), "runs": runs}, indent=2) + "\n"
        unfinished = self.path.with_suffix(".tmp")
        unfinished.write_text(content, encoding="utf-8")
        unfinished.replace(self.path)


def count_tokens(text: str) -> int:
    """Counted on this machine, for estimates only. The first call downloads the word list."""
    import tiktoken

    return len(tiktoken.get_encoding("o200k_base").encode_ordinary(text))


def estimate_cost(
    prompts: Iterable[list[BaseMessage]],
    reply_tokens: int,
    model: str = MODEL,
    count: Callable[[str], int] = count_tokens,
) -> float:
    """What a run should cost if every reply has about this many tokens."""
    price = PRICES[model]
    return sum(price.cost(sum(count(str(m.content)) for m in messages), reply_tokens) for messages in prompts)


def highest_cost(messages: list[BaseMessage], form: type[BaseModel], price: Price, max_reply_tokens: int) -> float:
    """A token is at least one byte, so counting bytes can only overstate the prompt."""
    size = len(json.dumps(form.model_json_schema())) + sum(len(str(m.content).encode("utf-8")) for m in messages)
    tokens = size + HIDDEN_TOKENS
    return price.cost(tokens, max_reply_tokens, written=tokens)


def chat_model(
    reasoning: str,
    model: str = MODEL,
    max_reply_tokens: int = MAX_REPLY_TOKENS,
    http_client=None,
    key: str | None = None,
    seconds: float = TIME_LIMIT_SECONDS,
):
    """How OpenAI is called. The scored runs and the live app share this, so they can't drift apart.

    The key comes from the environment unless it is given. The live app also waits less long.
    """
    key = os.environ.get(KEY_NAME, "").strip() if key is None else key
    if not key:
        raise CallFailed(
            f"{KEY_NAME} isn't set. Add it to .env, and start the command with `uv run --env-file .env`", retry=False
        )
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model,
        api_key=key,
        use_responses_api=True,
        reasoning={"effort": reasoning},
        max_tokens=max_reply_tokens,
        timeout=seconds,
        max_retries=0,  # ours are counted, LangChain's wouldn't be
        store=False,
        extra_body={"prompt_cache_options": {"mode": "explicit"}},  # no paid cache writes
        http_client=http_client,
    )


def call_failure(error: Exception) -> CallFailed:
    """What went wrong with a call, in words that are safe to show, and whether trying again could help."""
    import httpx
    import openai

    # While a reply is streaming, a timeout comes from httpx itself.
    if isinstance(error, (openai.APITimeoutError, httpx.TimeoutException)):
        return CallFailed(f"OpenAI didn't reply within {TIME_LIMIT_SECONDS} seconds")
    if isinstance(error, openai.APIStatusError):
        # A wrong key, no credit or a bad request will fail the same way again.
        no_credit = getattr(error, "code", None) == "insufficient_quota"
        passing = error.status_code >= 500 or error.status_code in (408, 409, 429)
        return CallFailed(safe_message(error), retry=passing and not no_credit)
    return CallFailed(safe_message(error))  # LangChain raises a plain ValueError when OpenAI reports a failed reply


def openai_call(
    form: type[BaseModel],
    reasoning: str,
    model: str = MODEL,
    max_reply_tokens: int = MAX_REPLY_TOKENS,
    http_client=None,
) -> Call:
    """The real, paid call. `http_client` is only for tests, which pass a fake OpenAI."""
    chat = chat_model(reasoning, model, max_reply_tokens, http_client).with_structured_output(
        form.model_json_schema(), method="json_schema", strict=True, include_raw=True
    )

    def call(messages: list[BaseMessage]) -> RawReply:
        try:
            result = chat.invoke(messages)
        except Exception as error:
            failure = call_failure(error)
        else:
            return read(result)
        # Raised outside `except`, so the original error isn't attached and can't be printed.
        raise failure

    return call


def read(result: dict) -> RawReply:
    """Only a finished reply counts. LangChain can turn a cut-off one into "no claims"."""
    raw, content, problem = result["raw"], result["parsed"], None
    status = raw.response_metadata.get("status")
    if status != "completed":
        reason = (raw.response_metadata.get("incomplete_details") or {}).get("reason")
        problem = f"the reply was cut off ({reason or status})"
    elif any(isinstance(part, dict) and part.get("type") == "refusal" for part in raw.content):
        problem = "OpenAI's safety system declined to reply"
    elif not isinstance(content, dict):
        problem = "the reply isn't in the right form"
    usage = raw.usage_metadata
    if usage is None:
        raise CallFailed("OpenAI didn't say how many tokens were used")
    details = usage.get("input_token_details") or {}
    return RawReply(
        content=None if problem else content,
        problem=problem,
        input_tokens=usage["input_tokens"],
        output_tokens=usage["output_tokens"],
        cached_tokens=details.get("cache_read") or 0,
        written_tokens=details.get("cache_creation") or 0,
        model=raw.response_metadata.get("model_name", "unknown"),
    )


def paid_ask(
    call: Call,
    spending: Spending,
    form: type[BaseModel],
    model: str = MODEL,
    max_reply_tokens: int = MAX_REPLY_TOKENS,
    retries: int = RETRIES,
    wait: Callable[[float], None] = time.sleep,
) -> Ask:
    """Ask, check the reply, and try again if it fails. Every attempt is counted and paid for."""
    price = PRICES[model]

    def ask(messages: list[BaseMessage], check: Callable) -> tuple[BaseModel, Usage]:
        highest = highest_cost(messages, form, price, max_reply_tokens)
        input_tokens = output_tokens = 0
        cost = 0.0
        for attempt in range(1, retries + 2):
            spending.reserve(highest)
            actual = None
            try:
                raw = call(messages)
                actual = price.cost(raw.input_tokens, raw.output_tokens, raw.cached_tokens, raw.written_tokens)
                input_tokens += raw.input_tokens
                output_tokens += raw.output_tokens
                if raw.problem:
                    raise CallFailed(raw.problem)
                try:
                    reply = form.model_validate(raw.content)
                except ValidationError:
                    raise UnreadableReply("the reply isn't in the right form") from None
                check(reply)
            except AnswerError as error:
                if attempt > retries or not getattr(error, "retry", True):
                    raise
            else:
                cost += actual
                return reply, Usage(input_tokens, output_tokens, round(cost, 8), attempt, raw.model)
            finally:
                spending.settle(highest, actual)
            cost += highest if actual is None else actual
            wait(WAIT_SECONDS[min(attempt, len(WAIT_SECONDS)) - 1])
        raise AssertionError("unreachable")

    return ask
