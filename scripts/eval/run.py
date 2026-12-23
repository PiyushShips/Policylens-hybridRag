"""Run one search on every question, score it, and save the result.

Usage: uv run --env-file .env python -m scripts.eval.run baseline --reason "why this run"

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
from pathlib import Path

from policylens.ingestion.report import git_state
from policylens.search.embeddings import EmbeddingError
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


def baseline_settings() -> dict:
    """The fixed settings in `specs/003-baseline/plan.md`."""
    from policylens.search import baseline, embeddings

    return {
        "embedding_model": embeddings.MODEL,
        "embedding_dimensions": embeddings.DIMENSIONS,
        "chunk_text_embedded": "title, heading unless unknown, blank line, chunk text",
        "question_text_embedded": "as written",
        "closeness": "cosine similarity",
        "database": "Chroma",
        "ef_search": baseline.SEARCH_WIDTH,
        "ef_construction": baseline.SEARCH_WIDTH,
        "results_per_question": baseline.RESULTS_PER_QUESTION,
        "recall_top": RECALL_TOP,
        "mrr_top": MRR_TOP,
        "score_decimals": baseline.SCORE_DECIMALS,
        "equal_scores": "chunk ID order",
        "keyword_search": False,
        "reranking": False,
        "question_rewriting": False,
        "status_filter": False,
    }


def prepare_baseline(inputs: Inputs) -> Search:
    from policylens.search.baseline import BaselineSearch
    from policylens.search.embeddings import SavedVectors, embed, text_to_embed

    texts = [text_to_embed(chunk) for chunks in inputs.chunks_by_set.values() for chunk in chunks]
    texts += [question["question"] for question in inputs.questions]
    saved = SavedVectors()
    embedded = embed(texts, saved)
    search = BaselineSearch(inputs.chunks_by_set, saved.vector)
    return Search(
        folder="003-baseline",
        settings=baseline_settings(),
        search=search.search,
        exact=search.exact_search,
        vectors_sha256=hashlib.sha256(embedded.vectors.tobytes()).hexdigest(),
        tokens={"all_vectors": embedded.tokens_total, "paid_in_this_run": embedded.tokens_paid},
    )


SEARCHES: dict[str, Callable[[Inputs], Search]] = {"baseline": prepare_baseline}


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
        lines = run_questions(search.search, inputs)
        exact = compare_exact(lines, run_questions(search.exact, inputs), inputs) if search.exact else None
        now = datetime.now().astimezone()
        record = build_record(
            name=options.search,
            reason=options.reason.strip(),
            git=git,
            settings=search.settings,
            inputs=inputs,
            vectors_sha256=search.vectors_sha256,
            tokens=search.tokens,
            lines=lines,
            exact_check=exact,
            now=now,
        )
        check_record(record, inputs.questions)
    except (InputError, EmbeddingError, ResultError) as error:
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
