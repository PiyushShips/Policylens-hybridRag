"""Run one search on every question, score it, and save the result.

Usage: uv run --env-file .env python -m scripts.eval.run baseline --reason "why this run"
       uv run python -m scripts.eval.run qdrant-vector --reason "why this run"
       uv run python -m scripts.eval.run hybrid --reason "why this run"

Only the baseline can call OpenAI, for text that has no saved vector yet. The two
Qdrant searches use saved vectors only, and stop if one is missing.

Every run is kept in its own file. Uncommitted code is refused, because its result
couldn't be traced to a commit. Exits with 1 if the run stops or its checks fail.

To score another search, add a function to SEARCHES that returns a `Search`.
"""

import argparse
import hashlib
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from importlib.metadata import version
from pathlib import Path

import numpy as np

from policylens.ingestion.report import git_state
from policylens.search import hybrid
from policylens.search.embeddings import (
    DIMENSIONS,
    MODEL,
    SAVED_VECTORS,
    EmbeddingError,
    SavedVectors,
    embed,
    text_to_embed,
)
from policylens.search.ranking import RESULTS_PER_QUESTION, SCORE_DECIMALS
from scripts.eval.inputs import InputError, Inputs, load_inputs
from scripts.eval.results import ResultError, build_record, check_record, compare_exact, run_questions, save
from scripts.eval.score import GROUPS, MRR_TOP, RECALL_TOP
from scripts.testset.checks import CHUNK_FILES
from scripts.testset.questions import QUESTIONS

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "eval/results"
TRACKED = ("policylens", "data", "scripts", "eval/questions.jsonl", "pyproject.toml", "uv.lock")
TARGETS = "Project targets for the finished app: Recall@5 85-90%+, MRR 0.75+"

RunSearch = Callable[[int, str], list[tuple[str, float]]]


@dataclass(frozen=True)
class Search:
    folder: str  # inside eval/results/
    settings: dict
    search: RunSearch  # set number and question -> (chunk ID, score) pairs, best first
    exact: RunSearch | None = None  # the same search without shortcuts, if there is one
    vectors_sha256: str | None = None
    tokens: dict | None = None
    database: dict | None = None
    close: Callable[[], None] = lambda: None


OFF = {"reranking": False, "question_rewriting": False, "status_filter": False}


def shared_settings() -> dict:
    """The settings every search has in common, so that only the search changes."""
    return {
        "embedding_model": MODEL,
        "embedding_dimensions": DIMENSIONS,
        "chunk_text_embedded": "title, heading unless unknown, blank line, chunk text",
        "question_text_embedded": "as written",
        "closeness": "cosine similarity",
        "results_per_question": RESULTS_PER_QUESTION,
        "recall_top": RECALL_TOP,
        "mrr_top": MRR_TOP,
        "score_decimals": SCORE_DECIMALS,
    }


def baseline_settings() -> dict:
    """The fixed settings in `specs/003-baseline/plan.md`."""
    from policylens.search import baseline

    return {
        **shared_settings(),
        "database": "Chroma",
        "ef_search": baseline.SEARCH_WIDTH,
        "ef_construction": baseline.SEARCH_WIDTH,
        "equal_scores": "chunk ID order",
        "keyword_search": False,
        **OFF,
    }


def qdrant_settings(keywords: bool) -> dict:
    """The fixed settings in `specs/004-hybrid/plan.md`. Without keywords, it is the control."""
    settings = {**shared_settings(), "database": "Qdrant Edge", "vector_search": "exact"}
    if not keywords:
        return {**settings, "equal_scores": "chunk ID order", "keyword_search": False, **OFF}
    return {
        **settings,
        "keyword_search": True,
        "keyword_text": "same text as embedded",
        "keyword_ranking": "BM25",
        "bm25_k": hybrid.BM25_K,
        "bm25_b": hybrid.BM25_B,
        "word_handling": "lowercase, split into words, English stemming, English stopwords removed",
        "keyword_score_decimals": hybrid.KEYWORD_DECIMALS,
        "list_size": hybrid.LIST_SIZE,
        "merge": "reciprocal rank fusion, equal weights",
        "rrf_constant": hybrid.RRF_CONSTANT,
        "merged_score_decimals": hybrid.MERGED_DECIMALS,
        "equal_scores": "vector list order, then chunk ID order",
        **OFF,
    }


def all_texts(inputs: Inputs) -> list[str]:
    """Every text that needs a vector, always in the same order, so checksums can be compared."""
    chunks = [text_to_embed(chunk) for own in inputs.chunks_by_set.values() for chunk in own]
    return chunks + [question["question"] for question in inputs.questions]


def vectors_checksum(vectors: np.ndarray) -> str:
    return hashlib.sha256(vectors.tobytes()).hexdigest()


def prepare_baseline(inputs: Inputs, vectors_file: Path = SAVED_VECTORS, index: Path | None = None) -> Search:
    from policylens.search.baseline import INDEX, BaselineSearch

    saved = SavedVectors(vectors_file)
    embedded = embed(all_texts(inputs), saved)
    search = BaselineSearch(inputs.chunks_by_set, saved.vector, index or INDEX)
    return Search(
        folder="003-baseline",
        settings=baseline_settings(),
        search=search.search,
        exact=search.exact_search,
        vectors_sha256=vectors_checksum(embedded.vectors),
        tokens={"all_vectors": embedded.tokens_total, "paid_in_this_run": embedded.tokens_paid},
        database={"name": "Chroma", "version": version("chromadb")},
    )


def prepare_qdrant(
    inputs: Inputs, keywords: bool, vectors_file: Path = SAVED_VECTORS, index: Path = hybrid.INDEX
) -> Search:
    """Hybrid search, or vector search alone as the control. Never calls OpenAI."""
    saved = SavedVectors(vectors_file)
    vector_of = hybrid.saved_only(saved)
    texts = all_texts(inputs)
    vectors = np.stack([vector_of(text) for text in texts])
    search = hybrid.HybridSearch(inputs.chunks_by_set, vector_of, index)
    return Search(
        folder="004-hybrid",
        settings=qdrant_settings(keywords),
        search=search.hybrid_search if keywords else search.vector_search,
        vectors_sha256=vectors_checksum(vectors),
        tokens={"all_vectors": sum(saved.tokens(text) for text in texts), "paid_in_this_run": 0},
        database={"name": "Qdrant Edge", "version": version("qdrant-edge-py")},
        close=search.close,
    )


SEARCHES: dict[str, Callable[[Inputs], Search]] = {
    "baseline": prepare_baseline,
    "qdrant-vector": partial(prepare_qdrant, keywords=False),
    "hybrid": partial(prepare_qdrant, keywords=True),
}


def show(record: dict) -> None:
    for name in GROUPS:
        scores = record["scores"][name]
        several = scores["all_sections_found"]
        older = scores["older_version_above"]
        print(
            f"{name}: Recall@5 {scores['recall_at_5']} ({scores['hits_at_5']} of {scores['questions']}), "
            f"MRR {scores['mrr']}, all sections found {several['all_found']} of {several['questions']}, "
            f"older version above {older['count']} of {older['questions']}"
        )
    print(TARGETS)


def main(
    arguments: list[str] | None = None,
    searches: dict[str, Callable[[Inputs], Search]] = SEARCHES,
    questions_file: Path = QUESTIONS,
    chunk_files: dict[int, Path] = CHUNK_FILES,
    results: Path = RESULTS,
    repository: Path = ROOT,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.eval.run")
    parser.add_argument("search", choices=sorted(searches))
    parser.add_argument("--reason", required=True, help="why this run is being made")
    parser.add_argument("--allow-uncommitted", action="store_true", help="for experiments only")
    options = parser.parse_args(arguments)
    if not options.reason.strip():
        parser.error("--reason can't be empty")

    git = git_state(repository, TRACKED)
    if git["uncommitted_changes"] is not False and not options.allow_uncommitted:
        print("Stopped: there are uncommitted changes. Commit them first, so the result can be traced", file=sys.stderr)
        return 1
    try:
        inputs = load_inputs(questions_file, chunk_files)
        search = searches[options.search](inputs)
        try:
            lines = run_questions(search.search, inputs)
            exact = compare_exact(lines, run_questions(search.exact, inputs), inputs) if search.exact else None
        finally:
            search.close()
        now = datetime.now().astimezone()
        record = build_record(
            name=options.search,
            reason=options.reason.strip(),
            git=git,
            settings=search.settings,
            database=search.database,
            inputs=inputs,
            vectors_sha256=search.vectors_sha256,
            tokens=search.tokens,
            lines=lines,
            exact_check=exact,
            now=now,
        )
        check_record(record, inputs.questions)
    except (InputError, EmbeddingError, hybrid.IndexProblem, ResultError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    path = save(record, results / search.folder, now)
    show(record)
    print(f"Saved to {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    if exact and not exact["scores_match"]:
        print("FAILED: the exact calculation gives different scores", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
