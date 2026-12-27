"""A vector for each new question, from OpenAI. This is the live app's first paid call.

The chunks' vectors are already in the app folder. Questions are embedded one at a time
and aren't kept.
"""

import time
from collections.abc import Callable

import numpy as np

from policylens.answers.model import WAIT_SECONDS, CallFailed, call_failure
from policylens.answers.settings import RETRIES, TIME_LIMIT_SECONDS
from policylens.api.stream import LEAST_SECONDS_TO_RETRY, Budget
from policylens.search.embeddings import DIMENSIONS, KEY_NAME, MODEL
from policylens.search.hybrid import VectorOf

# US dollars per million tokens. From OpenAI's page for the model, checked 2026-12-27.
PRICE = 0.02


def question_vectors(
    key: str,
    budget: Budget,
    http_client=None,
    time_left: Callable[[], float] = lambda: float("inf"),
    wait: Callable[[float], None] = time.sleep,
    seconds: float = TIME_LIMIT_SECONDS,
) -> VectorOf:
    """The real, paid call. `http_client` is only for tests, which pass a fake OpenAI."""
    if not key:
        raise CallFailed(f"{KEY_NAME} isn't set", retry=False)
    import openai

    # Our own retries are counted and paid for. OpenAI's wouldn't be.
    client = openai.OpenAI(api_key=key, timeout=seconds, max_retries=0, http_client=http_client)

    def once(text: str) -> tuple[np.ndarray, float]:
        try:
            reply = client.embeddings.create(model=MODEL, input=text)
            vector = np.asarray(reply.data[0].embedding, dtype=np.float32)
            cost = reply.usage.prompt_tokens * PRICE / 1_000_000
        except Exception as error:
            failure = call_failure(error)
        else:
            if vector.shape == (DIMENSIONS,) and np.isfinite(vector).all() and vector.any():
                return vector, cost
            failure = CallFailed("OpenAI sent a vector that can't be used")
        # Raised outside `except`, so the original error isn't attached and can't be printed.
        raise failure

    def vector_of(text: str) -> np.ndarray:
        # A token is at least one byte, so this can only be too high.
        highest = len(text.encode("utf-8")) * PRICE / 1_000_000
        for attempt in range(1, RETRIES + 2):
            budget.reserve(highest)
            cost = None
            try:
                vector, cost = once(text)
                return vector
            except CallFailed as error:
                failure = error
            finally:
                budget.settle(highest, cost)
            pause = WAIT_SECONDS[min(attempt, len(WAIT_SECONDS)) - 1]
            if attempt > RETRIES or not failure.retry or time_left() - pause < LEAST_SECONDS_TO_RETRY:
                raise failure
            wait(pause)
        raise AssertionError("unreachable")

    return vector_of
