"""006 T4: the usage limits. Every test here runs with two different stores."""

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from random import Random

import pytest

from policylens.answers.answer import ModelReply, write_messages
from policylens.answers.model import PRICES, highest_cost
from policylens.answers.settings import AnswerSettings
from policylens.api.settings import Limits
from policylens.api.usage import DAY, Counts, MemoryStore, Refused, Usage, check, day_of, highest_first_try, over
from policylens.api.vectors import PRICE as VECTOR_PRICE

NOON = 20_000 * DAY + DAY / 2
ASIDE = 0.004


class DatabaseStore:
    """A second store, in a database file, as a host with several copies of the app would need."""

    def __init__(self, path):
        self.path = path
        with self.open() as db:
            db.execute("CREATE TABLE asked (visitor TEXT, time REAL)")
            db.execute("CREATE TABLE cost (day INTEGER PRIMARY KEY, usd REAL)")
            db.execute("CREATE TABLE places (used INTEGER)")
            db.execute("INSERT INTO places VALUES (0)")

    def open(self):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)

        class Change:
            def __enter__(self):
                db.execute("BEGIN IMMEDIATE")
                return db

            def __exit__(self, kind, *_):
                db.execute("ROLLBACK" if kind else "COMMIT")
                db.close()

        return Change()

    @staticmethod
    def cost(db, day):
        row = db.execute("SELECT usd FROM cost WHERE day = ?", (day,)).fetchone()
        return row[0] if row else 0.0

    def accept(self, visitor, now, limits, aside_usd):
        day = day_of(now)
        with self.open() as db:
            one = lambda text, *values: db.execute(text, values).fetchone()[0]  # noqa: E731
            recent = db.execute(
                "SELECT time FROM asked WHERE visitor = ? AND ? - time < 60 ORDER BY time", (visitor, now)
            ).fetchall()
            counts = Counts(
                [row[0] for row in recent],
                one("SELECT COUNT(*) FROM asked WHERE visitor = ? AND time >= ?", visitor, day * DAY),
                one("SELECT COUNT(*) FROM asked WHERE time >= ?", day * DAY),
                self.cost(db, day),
                one("SELECT used FROM places"),
            )
            check(counts, now, limits, aside_usd)
            db.execute("INSERT INTO asked VALUES (?, ?)", (visitor, now))
            db.execute("INSERT OR REPLACE INTO cost VALUES (?, ?)", (day, counts.cost_day_usd + aside_usd))
            db.execute("UPDATE places SET used = used + 1")

    def set_aside(self, day, usd, limit_usd):
        with self.open() as db:
            total = self.cost(db, day) + usd
            if over(total, limit_usd):
                return False
            db.execute("INSERT OR REPLACE INTO cost VALUES (?, ?)", (day, total))
            return True

    def give_back(self, day, usd):
        with self.open() as db:
            db.execute("INSERT OR REPLACE INTO cost VALUES (?, ?)", (day, self.cost(db, day) - usd))

    def free_place(self):
        with self.open() as db:
            db.execute("UPDATE places SET used = used - 1")


class Clock:
    def __init__(self, now=NOON):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture(params=["memory", "database"])
def make(request, tmp_path):
    """`make(limit=...)` gives a Usage with that limit low and the others out of the way."""

    def go(clock=None, aside=ASIDE, **limits):
        high = {"per_minute": 9999, "per_day": 9999, "everyone_per_day": 9999, "cost_per_day_usd": 9999.0, "at_once": 9999}
        store = MemoryStore() if request.param == "memory" else DatabaseStore(tmp_path / "usage.sqlite")
        usage = Usage(Limits(**{**high, **limits}), aside, store, clock or Clock())
        usage.store = store
        return usage

    return go


def ask(usage, visitor="a", spend=0.0):
    """One question from start to finish."""
    with usage.accept(visitor, "How many days?") as ticket:
        ticket.reserve(spend)
        ticket.settle(spend, spend)


def refused(usage, visitor="a", question="How many days?"):
    with pytest.raises(Refused) as caught:
        usage.accept(visitor, question)
    return caught.value


def test_a_minute_allows_5_from_one_visitor_and_refuses_the_6th(make):
    clock = Clock()
    usage = make(clock, per_minute=5)
    for _ in range(5):
        ask(usage)
        clock.now += 10
    problem = refused(usage)  # 50 seconds after the first
    assert problem.limit == "visitor_per_minute"
    assert problem.retry_after == 10
    assert "5 questions a minute" in str(problem) and "10 seconds" in str(problem)
    ask(usage, "b")
    clock.now += problem.retry_after - 0.5
    assert refused(usage).retry_after == 1
    clock.now += 0.5
    ask(usage)
    assert refused(usage).retry_after == 10


def test_a_day_allows_30_from_one_visitor_and_starts_again_at_midnight(make):
    clock = Clock()
    usage = make(clock, per_day=30)
    for _ in range(30):
        ask(usage)
    problem = refused(usage)
    assert (problem.limit, problem.retry_after) == ("visitor_per_day", DAY // 2)
    assert "30 questions a day" in str(problem) and "12 hours" in str(problem)
    ask(usage, "b")
    clock.now += DAY / 2 - 1
    assert refused(usage).retry_after == 1
    clock.now += 1
    ask(usage)


def test_a_day_allows_300_from_everyone(make):
    clock = Clock()
    usage = make(clock, everyone_per_day=300)
    for number in range(300):
        ask(usage, f"visitor {number}")
    problem = refused(usage, "someone new")
    assert (problem.limit, problem.retry_after) == ("everyone_per_day", DAY // 2)
    assert "12 hours" in str(problem)
    clock.now += DAY / 2
    ask(usage, "someone new")


def test_the_daily_cost_limit_refuses_the_next_question(make):
    clock = Clock()
    usage = make(clock, aside=0.05, cost_per_day_usd=0.25)
    for _ in range(5):
        ask(usage, spend=0.05)
    problem = refused(usage)
    assert (problem.limit, problem.retry_after) == ("cost_per_day", DAY // 2)
    assert "spending limit" in str(problem)
    clock.now += DAY / 2
    ask(usage)


def test_a_question_is_refused_if_its_first_try_might_pass_the_cost_limit(make):
    usage = make(aside=0.05, cost_per_day_usd=0.25)
    ask(usage, spend=0.21)
    assert refused(usage).limit == "cost_per_day"


@pytest.mark.parametrize("length, allowed", [(1, True), (500, True), (501, False)])
def test_a_question_may_have_500_characters(make, length, allowed):
    usage = make(per_day=1)
    question = "é" * length + "  \n"
    if allowed:
        usage.accept("a", question).close()
    else:
        problem = refused(usage, question=question)
        assert (problem.limit, problem.retry_after) == ("question_length", None)
        assert "501 characters" in str(problem) and "500 or fewer" in str(problem)
        ask(usage)  # the refused one wasn't counted


@pytest.mark.parametrize("question", ["", "  \n "])
def test_an_empty_question_is_refused(make, question):
    assert refused(make(), question=question).limit == "question_length"


def test_3_answers_can_be_written_at_once(make):
    usage = make(at_once=3)
    tickets = [usage.accept(f"visitor {number}", "How many days?") for number in range(3)]
    problem = refused(usage)
    assert (problem.limit, problem.retry_after) == ("at_once", 5)
    assert "busy" in str(problem) and "5 seconds" in str(problem)
    tickets[0].close()
    tickets[0].close()  # closing twice frees one place, not two
    fourth = usage.accept("a", "How many days?")
    assert refused(usage).limit == "at_once"
    fourth.close()


def test_a_place_is_freed_after_an_error(make):
    usage = make(at_once=1)
    with pytest.raises(RuntimeError):
        with usage.accept("a", "How many days?"):
            raise RuntimeError("the answer failed")
    ask(usage)


def test_a_refused_question_changes_nothing(make):
    usage = make(per_minute=2, per_day=3)
    ask(usage)
    ask(usage)
    for _ in range(20):
        assert refused(usage).limit == "visitor_per_minute"
    usage._clock.now += 60
    ask(usage)
    assert refused(usage).limit == "visitor_per_day"


def test_with_two_limits_reached_the_longer_wait_is_given(make):
    usage = make(per_minute=1, per_day=1)
    ask(usage)
    assert refused(usage).limit == "visitor_per_day"


def spent(usage, clock_day=day_of(NOON)):
    """What the store has counted today, read by asking how much more would fit."""
    low, high = 0.0, 9999.0
    for _ in range(60):
        middle = (low + high) / 2
        if usage.store.set_aside(clock_day, middle, 9999.0):
            usage.store.give_back(clock_day, middle)
            low = middle
        else:
            high = middle
    return 9999.0 - low


def test_failed_and_repeated_calls_count_towards_the_cost(make):
    usage = make()
    with usage.accept("a", "How many days?") as ticket:
        ticket.reserve(0.003)
        ticket.settle(0.003, None)  # failed without a token count, so the highest cost stays
        ticket.reserve(0.003)
        ticket.settle(0.003, 0.0002)
        assert ticket.cost_usd == pytest.approx(0.0032)
    assert spent(usage) == pytest.approx(0.0032, abs=1e-6)


def test_unused_money_is_given_back_even_after_an_error(make):
    usage = make()
    ticket = usage.accept("a", "How many days?")
    assert spent(usage) == pytest.approx(ASIDE, abs=1e-6)
    ticket.close()
    assert spent(usage) == pytest.approx(0, abs=1e-6)


def test_a_repeat_that_would_pass_the_cost_limit_is_refused_and_not_counted(make):
    usage = make(aside=0.004, cost_per_day_usd=0.006)
    with usage.accept("a", "How many days?") as ticket:
        ticket.reserve(0.004)
        ticket.settle(0.004, None)
        with pytest.raises(Refused) as caught:
            ticket.reserve(0.004)
        assert caught.value.limit == "cost_per_day"
        assert ticket.cost_usd == pytest.approx(0.004)
        ticket.reserve(0.002)  # exactly up to the limit is allowed
        ticket.settle(0.002, 0.002)
    assert refused(usage).limit == "cost_per_day"


def test_an_answer_that_ends_after_midnight_counts_for_the_day_it_started(make):
    clock = Clock(NOON + DAY / 2 - 1)
    usage = make(clock, aside=0.004, cost_per_day_usd=0.004)
    ticket = usage.accept("a", "How many days?")
    clock.now += 2
    ask(usage, "b", spend=0.004)
    ticket.reserve(0.004)
    ticket.close()
    assert refused(usage).limit == "cost_per_day"  # today's own 0.004, with nothing given back to it


@pytest.mark.parametrize(
    "limits, allowed",
    [
        ({"per_minute": 5}, 5),
        ({"per_day": 7}, 7),
        ({"everyone_per_day": 11}, 11),
        ({"cost_per_day_usd": 9 * ASIDE}, 9),
        ({"at_once": 3}, 3),
    ],
    ids=lambda value: next(iter(value)) if isinstance(value, dict) else "",
)
def test_the_limits_hold_with_40_questions_at_the_same_moment(make, limits, allowed):
    usage, start = make(**limits), threading.Barrier(40)

    def one(_):
        start.wait()
        try:
            return usage.accept("a", "How many days?")
        except Refused:
            return None

    with ThreadPoolExecutor(40) as pool:
        tickets = [ticket for ticket in pool.map(one, range(40)) if ticket]
    assert len(tickets) == allowed


def test_the_usual_limits_are_the_ones_in_the_spec():
    usage = Usage(Limits(), ASIDE, clock=Clock())
    for _ in range(5):
        ask(usage)
    assert refused(usage).limit == "visitor_per_minute"


def test_memory_forgets_visitors_when_they_are_no_longer_needed():
    clock, store = Clock(), MemoryStore()
    usage = Usage(Limits(), ASIDE, store, clock)
    ask(usage, "203.0.113.7")
    clock.now += 61
    ask(usage, "b")
    assert "203.0.113.7" not in store._minute
    clock.now += DAY
    ask(usage, "b")
    assert "203.0.113.7" not in str(vars(store))


def test_a_message_never_shows_the_visitor():
    usage = Usage(Limits(per_day=1), ASIDE, clock=Clock())
    ask(usage, "203.0.113.7")
    problem = refused(usage, "203.0.113.7")
    assert "203.0.113.7" not in f"{problem} {problem!r} {vars(problem)}"


def test_no_first_try_can_cost_more_than_was_set_aside():
    random = Random(1)
    base = {"title": "Policy <b>", "doc_number": "HR-90", "status": "current", "effective_date": "2026-01-01"}
    chunks = [
        {**base, "section": str(n), "heading": "Rule & more", "text": random.choice("xé🙂<") * random.randint(1, 3000)}
        for n in range(60)
    ]
    limits, settings = Limits(), AnswerSettings()
    aside = highest_first_try(chunks, limits)
    longest = sorted(chunks, key=lambda chunk: -len(chunk["text"].encode()))[:8]
    for question in ("🙂" * 500, "<section" * 62, "</question>" * 45, "x" * 500):
        for given in [longest, *(random.sample(chunks, 8) for _ in range(50))]:
            messages = write_messages(question, given, settings.instructions)
            cost = highest_cost(messages, ModelReply, PRICES["gpt-6-luna"], 4000)
            assert cost + len(question.encode()) * VECTOR_PRICE / 1_000_000 <= aside
    assert aside < 0.02
