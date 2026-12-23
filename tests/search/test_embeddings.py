"""003 T1: saved vectors, the cost limit and key safety. OpenAI is replaced by a stand-in."""

import os
import subprocess
import traceback
from pathlib import Path

import httpx
import numpy as np
import openai
import pytest

from policylens.search import embeddings
from policylens.search.embeddings import (
    BATCH_SIZE,
    DIMENSIONS,
    MAX_TOKENS_PER_RUN,
    EmbeddingError,
    SavedVectors,
    embed,
    openai_call,
    safe_message,
    text_to_embed,
)

ROOT = Path(__file__).resolve().parents[2]
FAKE_KEY = "sk-proj-MADEUP1234567890abcdefWXYZ"


class StandIn:
    """Acts as OpenAI: remembers each batch, and can fail on a chosen call."""

    def __init__(self, fail_on: int | None = None):
        self.batches, self.fail_on = [], fail_on

    def __call__(self):
        return self.call

    def call(self, texts):
        if len(self.batches) + 1 == self.fail_on:
            raise EmbeddingError("connection lost")
        self.batches.append(texts)
        return [vector_for(text) for text in texts]

    @property
    def texts(self):
        return [text for batch in self.batches for text in batch]


def vector_for(text):
    seed = int(embeddings.text_hash(text)[:8], 16)
    return np.random.default_rng(seed).normal(size=DIMENSIONS).tolist()


def words(texts):
    return [len(text.split()) for text in texts]


def run(texts, path, stand_in, **options):
    return embed(texts, SavedVectors(path), make_call=stand_in, count=words, **options)


def chunk(text="4.1 Ask first.", heading="Booking leave"):
    return {"title": "Annual Leave Policy", "heading": heading, "text": text}


# Text that is embedded


def test_text_is_title_heading_and_chunk_text():
    assert text_to_embed(chunk()) == "Annual Leave Policy\nBooking leave\n\n4.1 Ask first."


def test_unknown_heading_is_left_out():
    assert text_to_embed(chunk(heading="unknown")) == "Annual Leave Policy\n\n4.1 Ask first."


# Saving and reusing


def test_second_run_makes_no_calls_and_gives_the_same_vectors(tmp_path):
    path, texts = tmp_path / "v.npz", ["one two", "three"]
    first = run(texts, path, StandIn())
    again = StandIn()
    second = run(texts, path, again)
    assert again.batches == []
    assert np.array_equal(first.vectors, second.vectors)
    assert (first.tokens_total, first.tokens_paid) == (3, 3)
    assert (second.tokens_total, second.tokens_paid) == (3, 0)


def test_only_changed_text_is_embedded_again(tmp_path):
    path = tmp_path / "v.npz"
    chunks = [chunk(f"{n}.1 Rule {n}.") for n in range(5)]
    run([text_to_embed(c) for c in chunks], path, StandIn())
    chunks[2]["text"] = "2.1 A new rule."
    second = StandIn()
    result = run([text_to_embed(c) for c in chunks], path, second)
    assert second.texts == [text_to_embed(chunks[2])]
    assert result.tokens_paid == words(second.texts)[0]


def test_vectors_come_back_in_the_order_asked(tmp_path):
    path = tmp_path / "v.npz"
    run(["b", "a"], path, StandIn())
    result = run(["a", "c", "b"], path, StandIn())
    expected = np.array([vector_for(t) for t in ("a", "c", "b")], dtype=np.float32)
    assert np.array_equal(result.vectors, expected)


def test_repeated_text_is_paid_for_once(tmp_path):
    stand_in = StandIn()
    result = run(["same", "same"], tmp_path / "v.npz", stand_in)
    assert stand_in.texts == ["same"]
    assert len(result.vectors) == 2


def test_earlier_batches_are_kept_when_a_later_one_fails(tmp_path):
    path = tmp_path / "v.npz"
    texts = [f"text {n}" for n in range(BATCH_SIZE * 2 + 10)]
    with pytest.raises(EmbeddingError, match="connection lost"):
        run(texts, path, StandIn(fail_on=3))
    assert len(SavedVectors(path)) == BATCH_SIZE * 2
    rest = StandIn()
    run(texts, path, rest)
    assert rest.texts == texts[BATCH_SIZE * 2 :]


def test_vectors_of_the_wrong_size_are_not_saved(tmp_path):
    path = tmp_path / "v.npz"
    with pytest.raises(EmbeddingError, match="1536"):
        run(["a"], path, lambda: lambda texts: [[0.1, 0.2]])
    assert not path.exists()


# Cost limit


def test_limit_is_one_million_tokens():
    assert MAX_TOKENS_PER_RUN == 1_000_000


@pytest.mark.parametrize("total, stops", [(1_000_000, False), (1_000_001, True)])
def test_stops_before_any_call_above_the_limit(tmp_path, total, stops):
    texts = [f"text {n}" for n in range(200)]
    stand_in = StandIn()

    def count(new):
        return [5_000] * 199 + [total - 5_000 * 199]

    def go():
        return embed(texts, SavedVectors(tmp_path / "v.npz"), make_call=stand_in, count=count)

    if stops:
        with pytest.raises(EmbeddingError, match="1,000,001 tokens"):
            go()
        assert stand_in.batches == []
    else:
        assert go().tokens_paid == total


def test_saved_text_does_not_count_toward_the_limit(tmp_path):
    path = tmp_path / "v.npz"
    run(["one two three"], path, StandIn())
    assert run(["one two three", "four"], path, StandIn(), max_tokens=1).tokens_paid == 1


def test_a_text_too_long_for_the_model_stops_before_any_call(tmp_path):
    stand_in = StandIn()
    with pytest.raises(EmbeddingError, match="8,193 tokens"):
        embed(["long"], SavedVectors(tmp_path / "v.npz"), make_call=stand_in, count=lambda t: [8_193])
    assert stand_in.batches == []


# Key safety


@pytest.mark.parametrize("value", [None, "", "  "])
def test_missing_key_is_named(monkeypatch, value):
    if value is not None:
        monkeypatch.setenv("OPENAI_API_KEY", value)
    with pytest.raises(EmbeddingError, match="OPENAI_API_KEY"):
        openai_call()


def login_error():
    response = httpx.Response(401, request=httpx.Request("POST", "https://api.openai.com/v1/embeddings"))
    return openai.AuthenticationError(f"Incorrect API key provided: {FAKE_KEY}", response=response, body=None)


def test_login_error_never_shows_the_key(monkeypatch):
    from langchain_openai import OpenAIEmbeddings

    def rejected(self, texts):
        raise login_error()

    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(OpenAIEmbeddings, "embed_documents", rejected)
    with pytest.raises(EmbeddingError) as caught:
        openai_call()(["hello"])
    printed = "".join(traceback.format_exception(caught.value))
    assert "OPENAI_API_KEY" in str(caught.value)
    assert FAKE_KEY not in printed
    assert "WXYZ" not in printed


@pytest.mark.parametrize("shown", [FAKE_KEY, "sk-proj-********WXYZ"])
def test_other_errors_hide_a_whole_or_partly_masked_key(shown):
    message = safe_message(openai.OpenAIError(f"Bad request with '{shown}' in it"))
    assert "WXYZ" not in message
    assert "Bad request" in message


# Settings around it


def test_tracing_is_off():
    from langsmith.utils import tracing_is_enabled

    assert not tracing_is_enabled()
    assert os.environ["LANGSMITH_TRACING"] == "false"


@pytest.mark.parametrize("path", ["data/embeddings/text-embedding-3-small.npz", "data/chroma/chroma.sqlite3"])
def test_built_data_is_ignored_by_git(path):
    assert subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", path]).returncode == 0
