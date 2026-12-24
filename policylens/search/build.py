"""Embed every chunk and question, build the Chroma index, and check it.

Usage: uv run --env-file .env python -m policylens.search.build

Only text that isn't saved yet is sent to OpenAI. The check compares Chroma's top
5 with an exact calculation for every question. It never looks at the correct
answers, so no score is seen here. Exits with 1 if anything is wrong.
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path

from policylens.search.baseline import INDEX, BaselineSearch
from policylens.search.embeddings import (
    DIMENSIONS,
    MAX_TOKENS_PER_RUN,
    ROOT,
    SAVED_VECTORS,
    EmbedCall,
    EmbeddingError,
    SavedVectors,
    count_tokens,
    embed,
    openai_call,
    text_to_embed,
)

CHUNK_FILES = {1: ROOT / "data/chunks/set1.jsonl", 2: ROOT / "data/chunks/set2.jsonl"}
QUESTIONS = ROOT / "eval/questions.jsonl"
COMPLETE_QUESTIONS = ROOT / "eval/complete/questions.jsonl"  # 009
TOP = 5


def read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def differences(search: BaselineSearch, questions: list[dict]) -> list[dict]:
    """Questions where Chroma's top 5 isn't the exact top 5."""
    found = []
    for question in questions:
        chroma, exact = (
            [chunk_id for chunk_id, _ in run(question["set"], question["question"])[:TOP]]
            for run in (search.search, search.exact_search)
        )
        if chroma != exact:
            found.append({"id": question["id"], "chroma": chroma, "exact": exact})
    return found


def main(
    chunk_files: dict[int, Path] = CHUNK_FILES,
    questions_file: Path = QUESTIONS,
    vectors_file: Path = SAVED_VECTORS,
    index: Path = INDEX,
    make_call: Callable[[], EmbedCall] = openai_call,
    count: Callable[[list[str]], list[int]] = count_tokens,
    more_questions: Path | None = None,
) -> int:
    missing = [path for path in chunk_files.values() if not path.exists()]
    if missing:
        print("Stopped: run `uv run python -m policylens.ingestion` first", file=sys.stderr)
        return 1
    chunks = {number: read_lines(path) for number, path in chunk_files.items()}
    questions = read_lines(questions_file) + (read_lines(more_questions) if more_questions else [])
    texts = [text_to_embed(chunk) for number in chunks for chunk in chunks[number]]
    texts += [question["question"] for question in questions]

    saved = SavedVectors(vectors_file)
    try:
        # One short text goes first, so a bad key or an empty account stops the run early.
        first = embed([questions[0]["question"]], saved, make_call, count)
        result = embed(texts, saved, make_call, count, MAX_TOKENS_PER_RUN - first.tokens_paid)
    except EmbeddingError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    print(f"Tokens: {result.tokens_total:,} in total, {first.tokens_paid + result.tokens_paid:,} paid for in this run")
    print(f"Vectors: {len(result.vectors):,} texts, {result.vectors.shape[1]:,} numbers each")

    search = BaselineSearch(chunks, saved.vector, index)
    ok = result.vectors.shape[1] == DIMENSIONS
    for number in chunks:
        indexed = search.client.get_collection(f"set{number}").count()
        ok = ok and indexed == len(chunks[number])
        print(f"Set {number}: {indexed} of {len(chunks[number])} chunks indexed")

    different = differences(search, questions)
    print(f"Chroma's top {TOP} matches the exact calculation for {len(questions) - len(different)} of {len(questions)}")
    for item in different:
        print(f"  {item['id']}: Chroma {item['chroma']}, exact {item['exact']}")
    return 0 if ok and not different else 1


if __name__ == "__main__":
    sys.exit(main(more_questions=COMPLETE_QUESTIONS))
