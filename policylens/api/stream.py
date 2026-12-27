"""An answer that arrives one checked claim at a time.

The model's reply is read while it is still being written. A claim is passed on only
once it is finished and every section it cites was given to the model. The finished
answer is built by the same code as in 005, from the same request (006 R3-R5).
"""

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from typing import Protocol

from langchain_core.messages import BaseMessage
from langchain_core.utils.function_calling import convert_to_openai_function
from langchain_core.utils.json import parse_partial_json
from pydantic import ValidationError

from policylens.answers.answer import (
    NOT_COVERED,
    Answer,
    AnswerError,
    Claim,
    ModelReply,
    Search,
    UnreadableReply,
    Usage,
    build_answer,
    check_reply,
    missing_note,
    write_messages,
)
from policylens.answers.model import (
    PRICES,
    WAIT_SECONDS,
    CallFailed,
    RawReply,
    call_failure,
    chat_model,
    highest_cost,
    read,
)
from policylens.answers.settings import (
    API_WORDING,
    MAX_REPLY_TOKENS,
    MODEL,
    RETRIES,
    TIME_LIMIT_SECONDS,
    AnswerSettings,
)

LEAST_SECONDS_TO_RETRY = 5


@dataclass(frozen=True)
class ClaimReady:
    text: str
    chunk_ids: list[str]
    citations: list[dict]


@dataclass(frozen=True)
class Discard:
    """The claims shown so far came from a reply that failed. Remove them."""


@dataclass(frozen=True)
class Finished:
    answer: Answer
    found: list[tuple[str, float]]  # the sections given to the model, with their search scores


Event = ClaimReady | Discard | Finished
# Pieces of text as they arrive, then the whole reply, which is always last.
StreamCall = Callable[[list[BaseMessage]], Iterator[str | RawReply]]


class Budget(Protocol):
    """Where the cost of each call is counted: the highest possible first, then the real one."""

    def reserve(self, highest: float) -> None: ...

    def settle(self, reserved: float, actual: float | None) -> None: ...


def reply_format() -> dict:
    """The fixed form 005 asks for. Sent directly, because LangChain's own way holds the reply until the end."""
    form = convert_to_openai_function(ModelReply.model_json_schema(), strict=True)
    return {
        "format": {
            "type": "json_schema",
            "name": form["name"],
            "description": form["description"],
            "strict": True,
            "schema": form["parameters"],
        }
    }


def openai_stream(
    reasoning: str, http_client=None, key: str | None = None, seconds: float = TIME_LIMIT_SECONDS
) -> StreamCall:
    """The real, paid call. `http_client` is only for tests, which pass a fake OpenAI."""
    chat = chat_model(reasoning, http_client=http_client, key=key, seconds=seconds).bind(text=reply_format())

    def call(messages: list[BaseMessage]) -> Iterator[str | RawReply]:
        whole, failure = None, None
        pieces = chat.stream(messages)
        try:
            for piece in pieces:
                whole = piece if whole is None else whole + piece
                if piece.text:
                    yield str(piece.text)
        except Exception as error:
            failure = call_failure(error)
        finally:
            pieces.close()  # stops OpenAI from writing a reply nobody will read
        # Raised outside `except`, so the original error isn't attached and can't be printed.
        if failure:
            raise failure
        if whole is None:
            raise CallFailed("OpenAI sent an empty reply")
        try:
            content = json.loads(whole.text)
        except ValueError:
            content = None
        yield read({"raw": whole, "parsed": content})

    return call


def finished_claims(text: str) -> list[dict]:
    """The claims in an unfinished reply that can't change any more.

    The last one still can: its list of sections may be cut off, even in the middle of a
    number. It is finished once another claim or another field has started after it.
    """
    try:
        reply = parse_partial_json(text)
    except ValueError:
        return []
    claims = reply.get("claims") if isinstance(reply, dict) else None
    if not isinstance(claims, list):
        return []
    return claims[:-1] if list(reply)[-1] == "claims" else claims


def message(answer: Answer) -> str | None:
    """The line our code adds when some or all of the answer wasn't found."""
    return API_WORDING.not_covered if answer.outcome == NOT_COVERED else missing_note(answer.missing, API_WORDING)


def stream_answer(
    question: str,
    set_number: int,
    search: Search,
    chunks_by_id: dict[str, dict],
    call: StreamCall,
    budget: Budget,
    settings: AnswerSettings = AnswerSettings(),
    time_left: Callable[[], float] = lambda: float("inf"),
    wait: Callable[[float], None] = time.sleep,
) -> Iterator[Event]:
    """Checked claims, then the finished answer. Raises AnswerError if there is none, never "not covered".

    If a reply fails after claims were sent, `Discard` comes before the next try or the error.
    """
    started = time.perf_counter()
    if not question.strip():
        raise AnswerError("the question is empty")
    found = search(set_number, question, settings.sections)
    if not found:
        raise AnswerError("the search returned no sections")
    chunks = [chunks_by_id[chunk_id] for chunk_id, _ in found]
    messages = write_messages(question, chunks, settings.instructions)
    price = PRICES[MODEL]
    highest = highest_cost(messages, ModelReply, price, MAX_REPLY_TOKENS)

    def ready(raw_claim: dict) -> ClaimReady:
        try:
            claim = Claim.model_validate(raw_claim)
        except ValidationError:
            raise UnreadableReply("the reply isn't in the right form") from None
        one = build_answer(ModelReply(claims=[claim], missing=None), chunks, {})  # also checks its sections
        return ClaimReady(**one.claims[0], citations=one.citations)

    input_tokens = output_tokens = 0
    cost = 0.0
    for attempt in range(1, RETRIES + 2):
        sent: list[ClaimReady] = []
        text, raw, actual, failure = "", None, None, None
        budget.reserve(highest)
        pieces = call(messages)
        try:
            for piece in pieces:
                if isinstance(piece, RawReply):
                    raw = piece
                    continue
                text += piece
                for raw_claim in finished_claims(text)[len(sent) :]:
                    claim = ready(raw_claim)
                    sent.append(claim)
                    yield claim
            if raw is None:
                raise CallFailed("OpenAI's reply ended early")
            actual = price.cost(raw.input_tokens, raw.output_tokens, raw.cached_tokens, raw.written_tokens)
            input_tokens += raw.input_tokens
            output_tokens += raw.output_tokens
            if raw.problem:
                raise CallFailed(raw.problem)
            try:
                reply = ModelReply.model_validate(raw.content)
            except ValidationError:
                raise UnreadableReply("the reply isn't in the right form") from None
            check_reply(reply, len(chunks))
            claims = [ready(claim.model_dump()) for claim in reply.claims]
            if claims[: len(sent)] != sent:
                raise UnreadableReply("the finished reply doesn't match the claims already sent")
        except AnswerError as error:
            failure = error
        finally:
            # Also reached when the visitor leaves halfway: the call is stopped, and its cost still counts.
            pieces.close()
            budget.settle(highest, actual)
        cost += highest if actual is None else actual
        if failure is None:
            for claim in claims[len(sent) :]:
                yield claim
            seconds = round(time.perf_counter() - started, 2)
            usage = {**asdict(Usage(input_tokens, output_tokens, round(cost, 8), attempt, raw.model)), "seconds": seconds}
            yield Finished(build_answer(reply, chunks, usage), found)
            return
        if sent:
            yield Discard()
        pause = WAIT_SECONDS[min(attempt, len(WAIT_SECONDS)) - 1]
        if attempt > RETRIES or not getattr(failure, "retry", True) or time_left() - pause < LEAST_SECONDS_TO_RETRY:
            raise failure
        wait(pause)
