"""Does the real OpenAI behave like the made-up one? A small check before the API is built (006 T3).

Usage: uv run --env-file .env python -m scripts.api.trial --reason "..."

This is paid, about a cent. First it gets a live vector for each of the 35 Set 1 tuning
questions, and compares the 8 sections found with those found from the saved vectors.
If any differ, it saves the differences and stops. Then it streams 5 answers. Nothing
is scored. Exits with 1 if a check fails. The result is saved either way.
"""

import argparse
import json
import os
import statistics
import sys
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from policylens.answers.answer import AnswerError
from policylens.answers.model import PRICES, Spending, SpendingLimit
from policylens.answers.settings import MODEL, AnswerSettings
from policylens.api.package import SET, AppData, PackageProblem, load as load_app
from policylens.api.settings import read_settings
from policylens.api.stream import ClaimReady, Discard, Finished, StreamCall, message, openai_stream, stream_answer
from policylens.api.vectors import PRICE as VECTOR_PRICE, question_vectors
from policylens.ingestion.report import git_state
from policylens.search.embeddings import KEY_NAME, MODEL as VECTOR_MODEL, ROOT, EmbeddingError, SavedVectors
from policylens.search.hybrid import VectorOf, saved_only
from policylens.search.ranking import unit
from scripts.answers.files import TRACKED, FileProblem, save_new
from scripts.testset.questions import QUESTIONS, load

RESULTS = ROOT / "eval/results/006-api"
SPENDING = RESULTS / "spending.json"
LIMIT_USD = 1.0  # for every paid run in 006 together
QUESTION_COUNT = 35
ANSWER_COUNT = 5
SECTIONS = AnswerSettings().sections


def one_of_each_type(questions: list[dict]) -> list[dict]:
    """The first question of each of the first 5 types in the file, so the answers differ in shape."""
    first: dict[str, dict] = {}
    for question in questions:
        first.setdefault(question["type"], question)
    return list(first.values())[:ANSWER_COUNT]


def new_path(results: Path, now: datetime, commit: str, name: str) -> Path:
    """A name no other run has, so that a result already paid for can always be saved."""
    while (path := results / f"{now:%Y-%m-%d-%H%M%S}-{commit[:7]}-{name}.json").exists():
        now += timedelta(seconds=1)
    return path


def compare_sections(questions: list[dict], data: AppData, saved: VectorOf, live: VectorOf) -> dict:
    """The sections found from a saved vector and from a live one, for each question."""
    different, seconds, similarity = [], [], []
    for question in questions:
        text = question["question"]
        started = time.perf_counter()
        new = live(text)
        seconds.append(time.perf_counter() - started)
        old = saved(text)
        similarity.append(float(unit(old) @ unit(new)))
        found = []
        for vector in (old, new):
            data.search.vector_of = lambda _, vector=vector: vector
            found.append(data.search.vector_search(SET, text, SECTIONS))
        if [one[0] for one in found[0]] != [one[0] for one in found[1]]:
            different.append({"id": question["id"], "saved": found[0], "live": found[1]})
    return {
        "questions": len(questions),
        "same_sections_in_the_same_order": len(questions) - len(different),
        "different": different,
        "lowest_similarity": round(min(similarity), 6),
        "vector_seconds": {"median": round(statistics.median(seconds), 2), "highest": round(max(seconds), 2)},
    }


def stream_one(question: dict, data: AppData, call: StreamCall, spending: Spending) -> dict:
    """One answer, with when each part arrived."""
    started = time.perf_counter()
    claims, discards, first, finished = [], 0, None, None
    record = {"id": question["id"], "type": question["type"]}
    try:
        for event in stream_answer(question["question"], SET, data.search.vector_search, data.chunks_by_id, call, spending):
            if isinstance(event, ClaimReady):
                if first is None:
                    first = round(time.perf_counter() - started, 2)
                claims.append({"text": event.text, "chunk_ids": event.chunk_ids})
            elif isinstance(event, Discard):
                discards += 1
                claims = []
            elif isinstance(event, Finished):
                finished = event
    except AnswerError as error:
        return {**record, "error": str(error), "seconds_to_finish": round(time.perf_counter() - started, 2)}
    return {
        **record,
        "seconds_to_first_claim": first,  # none if nothing was found
        "seconds_to_finish": round(time.perf_counter() - started, 2),
        "discards": discards,
        "claims_sent_equal_the_answer": claims == finished.answer.claims,
        "message": message(finished.answer),
        "answer": finished.answer.as_dict(),
    }


def main(
    arguments: list[str] | None = None,
    make_live: Callable[[str, Spending], VectorOf] = question_vectors,
    make_call: Callable[[str], StreamCall] = openai_stream,
    questions_file: Path = QUESTIONS,
    data_folder: Path | None = None,
    saved: VectorOf | None = None,
    results: Path = RESULTS,
    spending_limit: float = LIMIT_USD,
    repository: Path = ROOT,
) -> int:
    parser = argparse.ArgumentParser(description="Try live vectors and streaming on the real OpenAI. This is paid.")
    parser.add_argument("--reason", required=True, help="why this run is needed")
    options = parser.parse_args(arguments)
    if not options.reason.strip():
        parser.error("a reason can't be empty")
    git = git_state(repository, TRACKED)
    if git["uncommitted_changes"] is not False:
        print("Stopped: there are uncommitted changes. Commit them first, so the result can be traced", file=sys.stderr)
        return 1
    now, settings, key = datetime.now().astimezone(), AnswerSettings(), os.environ.get(KEY_NAME, "").strip()
    questions = [q for q in load(questions_file) if q["set"] == SET and q["part"] == "tuning"]
    data = None
    try:
        if len(questions) != QUESTION_COUNT:
            raise FileProblem(f"{QUESTION_COUNT} tuning questions are needed, and {len(questions)} were found")
        saved = saved or saved_only(SavedVectors())
        for question in questions:
            saved(question["question"])  # a missing one stops the run before anything is paid for
        data = load_app(data_folder or read_settings().data)
        answers, stopped = [], None
        with Spending("006 trial", results / SPENDING.name, spending_limit, spending_limit) as spending:
            live, call = make_live(key, spending), make_call(settings.reasoning)
            sections = None
            try:
                sections = compare_sections(questions, data, saved, live)
                if not sections["different"]:
                    data.search.vector_of = live
                    for question in one_of_each_type(questions):
                        answers.append(stream_one(question, data, call, spending))
            except SpendingLimit as error:
                stopped = str(error)
            except AnswerError as error:
                stopped = f"a live vector failed: {error}"
            cost = round(spending.run_cost, 8)
        passed = (
            stopped is None
            and not sections["different"]
            and len(answers) == ANSWER_COUNT
            and all(answer.get("claims_sent_equal_the_answer") for answer in answers)
        )
        record = {
            "run": {"date": now.isoformat(timespec="seconds"), **git, "reason": options.reason},
            "what": "live question vectors and streamed answers from the real OpenAI, on the laptop. Nothing is scored",
            "settings": {"model": MODEL, "vector_model": VECTOR_MODEL, **asdict(settings)},
            "prices_per_million_usd": {MODEL: asdict(PRICES[MODEL]), VECTOR_MODEL: VECTOR_PRICE},
            "app_files_sha256": data.manifest["files"],
            "cost_usd": cost,
            "passed": passed,
            "stopped": stopped,
            "sections": sections,
            "answers": answers,
        }
        if key and key in json.dumps(record):
            raise FileProblem("the result would have held the key")
        path = save_new(record, new_path(results, now, git["git_commit"], "trial"))
    except (FileProblem, PackageProblem, EmbeddingError, AnswerError, SpendingLimit) as error:
        print(f"Stopped, and no result was saved: {error}", file=sys.stderr)
        return 1
    finally:
        if data:
            data.close()
    if sections:
        print(f"Same sections in the same order: {sections['same_sections_in_the_same_order']} of {sections['questions']}")
        for one in sections["different"]:
            print(f"  different: {one['id']}")
    for answer in answers:
        times = f"first claim {answer.get('seconds_to_first_claim')} s, finished {answer['seconds_to_finish']} s"
        print(f"{answer['id']}: {answer.get('error') or answer['answer']['outcome']}, {times}")
    if stopped:
        print(f"Stopped early: {stopped}", file=sys.stderr)
    print(f"{'Passed' if passed else 'FAILED'}. Cost ${cost:.6f}. Saved to {path}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
