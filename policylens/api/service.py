"""One question in, events out: `claim`, `discard`, then one `answer` or one `error`.

The work runs in its own thread, so a stuck call can't hold up the error message, and a
visitor who leaves can't leave a cost uncounted. The thread owns the ticket from the
moment the question is accepted, and always closes it.
"""

import asyncio
import logging
import threading
import time
from collections.abc import AsyncIterator, Callable

from policylens.answers.answer import AnswerError
from policylens.answers.settings import AnswerSettings
from policylens.api.package import SET, AppData
from policylens.api.settings import Settings
from policylens.api.stream import ClaimReady, Discard, Finished, message, openai_stream, stream_answer
from policylens.api.usage import Refused, Store, Ticket, Usage, highest_first_try
from policylens.api.vectors import question_vectors

LABEL = "Synthetic policies for a fictional company. Not real HR, legal or security advice."
WARNING = "This answer may leave out a rule or exception. Check the policy before you act."
SECONDS = 30  # from an accepted question to an answer or an error (R7)
TOO_SLOW = {"code": "too_slow", "message": "This answer took too long. Please try again."}
FAILED = {"code": "failed", "message": "Something went wrong, so there is no answer. Please try again in a minute."}
SECTION_FIELDS = ("chunk_id", "doc_id", "title", "chapter", "section", "heading", "first_page", "last_page", "status")

Event = tuple[str, dict]
log = logging.getLogger("policylens.api")


class Left(AnswerError):
    """Nobody is waiting for this answer any more."""

    retry = False


def log_failure(error: Exception) -> None:
    """The kind of problem only. What OpenAI wrote after the colon could repeat the question (R13)."""
    detail = str(error).split(":")[0] if isinstance(error, AnswerError) else "unexpected"
    log.warning("no answer: %s, %s", type(error).__name__, detail)


class Service:
    def __init__(
        self,
        data: AppData,
        settings: Settings,
        store: Store | None = None,
        http_client=None,
        seconds: float = SECONDS,
        clock: Callable[[], float] = time.time,
        wait: Callable[[float], None] = time.sleep,
    ):
        import openai

        self._data, self._settings, self._seconds, self._wait = data, settings, seconds, wait
        self._chunks = data.chunks_by_id
        self._answers = AnswerSettings()
        self._usage = Usage(settings.limits, highest_first_try(data.chunks, settings.limits), store, clock)
        self._client = http_client or openai.DefaultHttpxClient()  # shared, so connections are reused
        self._searching = threading.Lock()  # the index isn't known to be safe with several searches at once
        self._call = None

    def source(self, chunk_id: str) -> dict | None:
        return self._chunks.get(chunk_id)

    def ask(self, visitor: str, question: str) -> AsyncIterator[Event]:
        """Raises Refused before anything is paid for. Must be called from the server's event loop."""
        ticket = self._usage.accept(visitor, question)
        deadline = time.monotonic() + self._seconds
        loop, events, left = asyncio.get_running_loop(), asyncio.Queue(), threading.Event()

        def send(event: Event) -> None:
            try:
                loop.call_soon_threadsafe(events.put_nowait, event)
            except RuntimeError:  # the server is shutting down
                left.set()

        try:
            threading.Thread(target=self._work, args=(question.strip(), ticket, deadline, send, left), daemon=True).start()
        except BaseException:
            ticket.close()
            raise
        return self._events(events, deadline, left)

    async def _events(self, events: asyncio.Queue, deadline: float, left: threading.Event) -> AsyncIterator[Event]:
        shown = False
        try:
            while True:
                try:
                    async with asyncio.timeout(deadline - time.monotonic()):
                        name, details = await events.get()
                except TimeoutError:
                    log.warning("no answer: over the time limit")
                    name, details = "error", TOO_SLOW
                if name == "error" and shown:
                    yield "discard", {}
                shown = name == "claim"
                yield name, details
                if name in ("answer", "error"):
                    return
        finally:
            left.set()  # finished, too slow, or the visitor left: the thread can stop

    def _work(self, question: str, ticket: Ticket, deadline: float, send: Callable, left: threading.Event) -> None:
        """Runs in its own thread. The ticket is closed before the last event, so the place is free by then."""
        try:
            with ticket:
                last = self._answer(question, ticket, deadline, send, left)
        except Refused as refusal:  # a repeated call would have passed the daily cost limit
            last = "error", {"code": refusal.limit, "message": str(refusal)}
        except Exception as error:
            if not isinstance(error, Left):
                log_failure(error)
            last = "error", FAILED
        send(last)

    def _answer(self, question: str, ticket: Ticket, deadline: float, send: Callable, left: threading.Event) -> Event:
        def time_left() -> float:
            return 0.0 if left.is_set() else deadline - time.monotonic()

        key = self._settings.openai_key
        if self._call is None:
            self._call = openai_stream(self._answers.reasoning, self._client, key, self._seconds)
        vector_of = question_vectors(key, ticket, self._client, time_left, self._wait, self._seconds)

        def search(set_number: int, text: str, k: int):
            vector = vector_of(text)  # before the lock, so one slow call doesn't hold up the others
            with self._searching:
                self._data.search.vector_of = lambda _: vector
                return self._data.search.vector_search(set_number, text, k)

        def call(messages):
            pieces = self._call(messages)
            try:
                for piece in pieces:
                    if left.is_set():
                        raise Left("the visitor left")
                    yield piece
            finally:
                pieces.close()

        steps = stream_answer(question, SET, search, self._chunks, call, ticket, self._answers, time_left, self._wait)
        for event in steps:
            if isinstance(event, ClaimReady):
                send(("claim", {"text": event.text, "chunk_ids": event.chunk_ids, "citations": event.citations}))
            elif isinstance(event, Discard):
                send(("discard", {}))
            else:
                return "answer", self._finished(event, ticket)
        raise AnswerError("the answer never finished")

    def _finished(self, event: Finished, ticket: Ticket) -> dict:
        answer = event.answer.as_dict()
        sections = [
            {"rank": rank, "score": score, **{field: self._chunks[chunk_id][field] for field in SECTION_FIELDS}}
            for rank, (chunk_id, score) in enumerate(event.found, start=1)
        ]
        # The ticket also has the cost of the question's vector.
        usage = {**answer["usage"], "cost_usd": round(ticket.cost_usd, 8)}
        return {
            **answer,
            "message": message(event.answer),
            "sections": sections,
            "usage": usage,
            "label": LABEL,
            "warning": WARNING,
        }
