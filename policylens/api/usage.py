"""How much the app may be used, and what it has spent today (006 R12).

A question is accepted or refused before anything is paid for. When it is accepted, the
highest possible cost of its first try is set aside at the same moment, so the daily
limit holds with several answers at once, and an accepted question can always be asked.

The counts live in a store. This one keeps them in memory, so they start again when the
app restarts. A host that runs several copies of the app would need a store they share.
"""

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from policylens.answers.answer import ModelReply, show_section, write_messages
from policylens.answers.model import PRICES, highest_cost
from policylens.answers.settings import MAX_REPLY_TOKENS, MODEL, AnswerSettings
from policylens.api.settings import Limits
from policylens.api.vectors import PRICE as VECTOR_PRICE

MINUTE, DAY = 60, 86_400
BUSY_SECONDS = 5  # when to try again if too many answers are being written
MOST_BYTES_PER_CHARACTER = 4


class Refused(Exception):
    """A limit was reached. The message is written for the visitor."""

    def __init__(self, limit: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.limit, self.retry_after = limit, retry_after  # seconds, or None if waiting won't help


@dataclass(frozen=True)
class Counts:
    """What a store knows at one moment, for one visitor."""

    visitor_minute: list[float]  # when the visitor's questions of the last minute were accepted, oldest first
    visitor_day: int
    everyone_day: int
    cost_day_usd: float  # spent or set aside
    being_written: int


class Store(Protocol):
    """Where the counts are kept. Each action must happen all at once, whoever else is asking."""

    def accept(self, visitor: str, now: float, limits: Limits, aside_usd: float) -> None:
        """Count the question, take a place and set its cost aside. Raises Refused, and then changes nothing."""

    def set_aside(self, day: int, usd: float, limit_usd: float) -> bool:
        """Set more aside. False, with nothing changed, if that would pass the limit."""

    def give_back(self, day: int, usd: float) -> None:
        """Return what was set aside and not spent."""

    def free_place(self) -> None: ...


def day_of(now: float) -> int:
    """Days are counted in UTC, from midnight to midnight."""
    return int(now // DAY)


def until_tomorrow(now: float) -> int:
    return math.ceil((day_of(now) + 1) * DAY - now)


def in_words(seconds: int) -> str:
    for size, name in ((3600, "hour"), (60, "minute"), (1, "second")):
        if seconds >= size:
            number = math.ceil(seconds / size)
            return f"{number} {name}{'' if number == 1 else 's'}"
    return "a moment"


def cost_refusal(now: float) -> Refused:
    wait = until_tomorrow(now)
    return Refused(
        "cost_per_day", f"The app has reached its spending limit for today. Please try again in about {in_words(wait)}.", wait
    )


def check(counts: Counts, now: float, limits: Limits, aside_usd: float) -> None:
    """Raises Refused at the first limit reached. The longest waits come first, so the advice is right."""
    tomorrow = until_tomorrow(now)
    again = f"Please try again in about {in_words(tomorrow)}."
    if counts.visitor_day >= limits.per_day:
        raise Refused("visitor_per_day", f"You've reached the limit of {limits.per_day} questions a day. {again}", tomorrow)
    if counts.everyone_day >= limits.everyone_per_day:
        raise Refused("everyone_per_day", f"The app has answered all the questions it can today. {again}", tomorrow)
    if over(counts.cost_day_usd + aside_usd, limits.cost_per_day_usd):
        raise cost_refusal(now)
    if len(counts.visitor_minute) >= limits.per_minute:
        wait = max(1, math.ceil(counts.visitor_minute[-limits.per_minute] + MINUTE - now))
        raise Refused(
            "visitor_per_minute",
            f"You've reached the limit of {limits.per_minute} questions a minute. Please try again in {in_words(wait)}.",
            wait,
        )
    if counts.being_written >= limits.at_once:
        raise Refused(
            "at_once",
            f"The app is busy with other questions. Please try again in {in_words(BUSY_SECONDS)}.",
            BUSY_SECONDS,
        )


def over(total: float, limit: float) -> bool:
    """Adding many small costs leaves tiny rounding errors, which mustn't decide anything."""
    return total > limit + 1e-9


class MemoryStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._minute: dict[str, list[float]] = {}
        self._day: int | None = None
        self._visitors: dict[str, int] = {}
        self._everyone = 0
        self._cost: dict[int, float] = {}
        self._being_written = 0

    def accept(self, visitor: str, now: float, limits: Limits, aside_usd: float) -> None:
        with self._lock:
            self._forget(now)
            counts = Counts(
                self._minute.get(visitor, []),
                self._visitors.get(visitor, 0),
                self._everyone,
                self._cost.get(day_of(now), 0.0),
                self._being_written,
            )
            check(counts, now, limits, aside_usd)
            self._minute.setdefault(visitor, []).append(now)
            self._visitors[visitor] = counts.visitor_day + 1
            self._everyone += 1
            self._cost[day_of(now)] = counts.cost_day_usd + aside_usd
            self._being_written += 1

    def _forget(self, now: float) -> None:
        """Visitors' addresses are dropped as soon as they aren't needed (R13)."""
        self._minute = {
            visitor: recent
            for visitor, times in self._minute.items()
            if (recent := [one for one in times if now - one < MINUTE])
        }
        if day_of(now) != self._day:
            self._day, self._visitors, self._everyone = day_of(now), {}, 0
            # An answer started just before midnight can still correct yesterday's cost.
            self._cost = {day: cost for day, cost in self._cost.items() if day >= day_of(now) - 1}

    def set_aside(self, day: int, usd: float, limit_usd: float) -> bool:
        with self._lock:
            total = self._cost.get(day, 0.0) + usd
            if over(total, limit_usd):
                return False
            self._cost[day] = total
            return True

    def give_back(self, day: int, usd: float) -> None:
        with self._lock:
            self._cost[day] = self._cost.get(day, 0.0) - usd

    def free_place(self) -> None:
        with self._lock:
            self._being_written -= 1


class Ticket:
    """One accepted question. It counts the cost of every call, and must be closed at the end.

    `stream_answer` and `question_vectors` use it as their budget.
    """

    def __init__(self, store: Store, now: float, limit_usd: float, aside_usd: float, clock: Callable[[], float]):
        self._store, self._day, self._limit, self._clock = store, day_of(now), limit_usd, clock
        self._aside, self._used = aside_usd, 0.0
        self._lock, self._open = threading.Lock(), True

    @property
    def cost_usd(self) -> float:
        return self._used

    def reserve(self, highest: float) -> None:
        """Count the highest possible cost of a call. Later tries may need more than was set aside."""
        with self._lock:
            more = self._used + highest - self._aside
            if more > 0:
                if not self._store.set_aside(self._day, more, self._limit):
                    raise cost_refusal(self._clock())
                self._aside += more
            self._used += highest

    def settle(self, reserved: float, actual: float | None) -> None:
        """Correct the cost afterwards. Without a token count, the highest cost stays."""
        if actual is not None:
            with self._lock:
                self._used += actual - reserved

    def close(self) -> None:
        with self._lock:
            if not self._open:
                return
            self._open = False
            try:
                self._store.give_back(self._day, self._aside - self._used)
            finally:
                self._store.free_place()

    def __enter__(self) -> "Ticket":
        return self

    def __exit__(self, *_) -> None:
        self.close()


class Usage:
    """Decides whether a question may be asked."""

    def __init__(self, limits: Limits, aside_usd: float, store: Store | None = None, clock: Callable[[], float] = time.time):
        self.limits, self._aside, self._clock = limits, aside_usd, clock
        self._store = MemoryStore() if store is None else store

    def accept(self, visitor: str, question: str) -> Ticket:
        """Raises Refused before anything is paid for. A refused question isn't counted."""
        length, most = len(question.strip()), self.limits.question_characters
        if not length:
            raise Refused("question_length", "Please type a question.")
        if length > most:
            raise Refused(
                "question_length", f"Your question is {length} characters long. Please shorten it to {most} or fewer."
            )
        now = self._clock()
        self._store.accept(visitor, now, self.limits, self._aside)
        return Ticket(self._store, now, self.limits.cost_per_day_usd, self._aside, self._clock)


def highest_first_try(chunks: list[dict], limits: Limits, settings: AnswerSettings = AnswerSettings()) -> float:
    """The most a first try can cost: the longest question, the longest sections and the longest reply."""
    longest = sorted(chunks, key=lambda chunk: len(show_section(len(chunks), chunk).encode("utf-8")), reverse=True)
    question_bytes = limits.question_characters * MOST_BYTES_PER_CHARACTER
    messages = write_messages("x" * question_bytes, longest[: settings.sections], settings.instructions)
    answer = highest_cost(messages, ModelReply, PRICES[MODEL], MAX_REPLY_TOKENS)
    return answer + question_bytes * VECTOR_PRICE / 1_000_000
