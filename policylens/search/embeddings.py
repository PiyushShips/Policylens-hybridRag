"""Turn text into vectors with OpenAI, and save them so each text is paid for once.

004 loads the same saved vectors, which keeps its comparison with the baseline
fair. See `specs/003-baseline/plan.md` for the fixed settings.
"""

import hashlib
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODEL = "text-embedding-3-small"
SAVED_VECTORS = ROOT / f"data/embeddings/{MODEL}.npz"
DIMENSIONS = 1536
MAX_TOKENS_PER_RUN = 1_000_000
MAX_TOKENS_PER_TEXT = 8_192  # the model's own limit
BATCH_SIZE = 256  # texts per call, and how often vectors are saved
KEY_NAME = "OPENAI_API_KEY"
UNKNOWN = "unknown"

EmbedCall = Callable[[list[str]], list[list[float]]]


class EmbeddingError(Exception):
    """Embedding can't go ahead. The message is safe to show: it never has the key."""


def text_to_embed(chunk: dict) -> str:
    """The title, the heading if there is one, a blank line, then the chunk's text."""
    top = [chunk["title"]] + ([chunk["heading"]] if chunk["heading"] != UNKNOWN else [])
    return "\n".join(top) + "\n\n" + chunk["text"]


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def count_tokens(texts: list[str]) -> list[int]:
    """Counted on this machine. The first call downloads the model's word list."""
    import tiktoken  # always installed with langchain-openai

    encoding = tiktoken.encoding_for_model(MODEL)
    return [len(tokens) for tokens in encoding.encode_ordinary_batch(texts)]


class SavedVectors:
    """Vectors and token counts on disk, found by the SHA-256 of the embedded text."""

    def __init__(self, path: Path = SAVED_VECTORS):
        self.path = path
        self._items: dict[str, tuple[np.ndarray, int]] = {}
        if path.exists():
            with np.load(path, allow_pickle=False) as file:
                rows = zip(file["hashes"], file["vectors"], file["tokens"], strict=True)
                self._items = {str(key): (vector, int(tokens)) for key, vector, tokens in rows}

    def __contains__(self, text: str) -> bool:
        return text_hash(text) in self._items

    def __len__(self) -> int:
        return len(self._items)

    def vector(self, text: str) -> np.ndarray:
        return self._items[text_hash(text)][0]

    def tokens(self, text: str) -> int:
        return self._items[text_hash(text)][1]

    def add(self, texts: list[str], vectors: np.ndarray, tokens: list[int]) -> None:
        """Keep these vectors and write the file. A crash while writing leaves the old file whole."""
        for text, vector, count in zip(texts, vectors, tokens, strict=True):
            self._items[text_hash(text)] = (vector, count)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        unfinished = self.path.with_suffix(".tmp")
        with unfinished.open("wb") as file:
            np.savez(
                file,
                hashes=np.array(list(self._items)),
                vectors=np.stack([vector for vector, _ in self._items.values()]),
                tokens=np.array([count for _, count in self._items.values()], dtype=np.int64),
            )
        unfinished.replace(self.path)


def safe_message(error: Exception) -> str:
    """What went wrong, without the key. OpenAI's login errors quote part of it."""
    import openai

    if isinstance(error, openai.AuthenticationError):
        return f"OpenAI rejected the key. Check {KEY_NAME} in .env"
    message = str(error)
    key = os.environ.get(KEY_NAME, "").strip()
    if key:
        message = message.replace(key, "[key hidden]")
    message = re.sub(r"\bsk-[^\s'\",]+", "[key hidden]", message)
    return f"OpenAI call failed ({type(error).__name__}): {message}"


def openai_call() -> EmbedCall:
    """The real, paid call. Stops with a clear message if there is no key."""
    key = os.environ.get(KEY_NAME, "").strip()
    if not key:
        raise EmbeddingError(
            f"{KEY_NAME} isn't set. Add it to .env, and start the command with `uv run --env-file .env`"
        )
    import openai
    from langchain_openai import OpenAIEmbeddings

    model = OpenAIEmbeddings(model=MODEL, api_key=key, chunk_size=BATCH_SIZE)

    def call(texts: list[str]) -> list[list[float]]:
        try:
            return model.embed_documents(texts)
        except openai.OpenAIError as error:
            message = safe_message(error)
        # Raised outside `except`, so the original error isn't attached and can't be printed.
        raise EmbeddingError(message)

    return call


@dataclass(frozen=True)
class Embedded:
    vectors: np.ndarray  # one row per text, in the order given
    tokens_total: int  # for every text, including those already saved
    tokens_paid: int  # for the texts embedded in this run


def embed(
    texts: list[str],
    saved: SavedVectors,
    make_call: Callable[[], EmbedCall] = openai_call,
    count: Callable[[list[str]], list[int]] = count_tokens,
    max_tokens: int = MAX_TOKENS_PER_RUN,
) -> Embedded:
    """Vectors for all the texts. Only text that isn't saved yet is sent to OpenAI."""
    new = [text for text in dict.fromkeys(texts) if text not in saved]
    paid = 0
    if new:
        tokens = count(new)
        if sum(tokens) > max_tokens:
            raise EmbeddingError(
                f"Stopped before calling OpenAI: {sum(tokens):,} tokens to embed, and the limit is {max_tokens:,}"
            )
        if max(tokens) > MAX_TOKENS_PER_TEXT:
            raise EmbeddingError(
                f"Stopped before calling OpenAI: a text has {max(tokens):,} tokens, "
                f"and the model takes at most {MAX_TOKENS_PER_TEXT:,}"
            )
        call = make_call()
        for start in range(0, len(new), BATCH_SIZE):
            batch, batch_tokens = new[start : start + BATCH_SIZE], tokens[start : start + BATCH_SIZE]
            vectors = np.asarray(call(batch), dtype=np.float32)
            if vectors.shape != (len(batch), DIMENSIONS):
                raise EmbeddingError(
                    f"Expected {len(batch)} vectors of {DIMENSIONS} numbers, but got shape {vectors.shape}"
                )
            saved.add(batch, vectors, batch_tokens)
            paid += sum(batch_tokens)
    vectors = np.stack([saved.vector(t) for t in texts]) if texts else np.empty((0, DIMENSIONS), np.float32)
    return Embedded(vectors, sum(saved.tokens(t) for t in texts), paid)
