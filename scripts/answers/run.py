"""Answer the tuning or final questions with the real model, and save every answer.

Usage: uv run --env-file .env python -m scripts.answers.run tuning --reason "..." [--sections 8] [--reasoning none]
       uv run --env-file .env python -m scripts.answers.run final --reason "..."

This is paid. It answers only. `scripts.answers.judge` gives the verdicts, so that
the user can grade answers before any verdict exists.
"""

import argparse
import hashlib
import json
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from policylens.answers.answer import CITATION_FIELDS, NOT_COVERED, AnswerError, Ask, ModelReply, Search, answer_chain, write_messages
from policylens.answers.model import PRICES, SPENDING, Spending, SpendingLimit, count_tokens, estimate_cost, openai_call, paid_ask
from policylens.answers.settings import MAX_REPLY_TOKENS, MODEL, RETRIES, TIME_LIMIT_SECONDS, AnswerSettings
from policylens.ingestion.report import git_state
from policylens.search.embeddings import EmbeddingError, SavedVectors
from policylens.search.hybrid import HybridSearch, IndexProblem, saved_only
from scripts.answers.files import (
    PRIVATE,
    RESULTS,
    ROOT,
    TRACKED,
    FileProblem,
    answer_files,
    counted_runs,
    private_file,
    read,
    save_new,
    uncleared_runs,
    withhold,
)
from scripts.answers.score import count_outcomes
from scripts.eval.inputs import InputError, Inputs, load_inputs
from scripts.eval.run import all_texts, vectors_checksum
from scripts.testset.checks import CHUNK_FILES
from scripts.testset.questions import QUESTIONS

LIMITS = {"tuning": 6, "final": 2}
AT_ONCE = 4
EXPECTED_REPLY_TOKENS = 400  # for the estimate only


@dataclass(frozen=True)
class OpenSearch:
    search: Search
    vectors_sha256: str
    close: Callable[[], None] = lambda: None


def open_search(inputs: Inputs) -> OpenSearch:
    """Vector search in Qdrant Edge, as chosen in 004. It uses saved vectors, so it's free."""
    vector_of = saved_only(SavedVectors())
    vectors = np.stack([vector_of(text) for text in all_texts(inputs)])
    index = HybridSearch(inputs.chunks_by_set, vector_of)
    return OpenSearch(index.vector_search, vectors_checksum(vectors), index.close)


def paid(spending: Spending, settings: AnswerSettings) -> Ask:
    return paid_ask(openai_call(ModelReply, settings.reasoning), spending, ModelReply)


def full_settings(settings: AnswerSettings) -> dict:
    return {
        "model": MODEL,
        **asdict(settings),
        "instructions_sha256": hashlib.sha256(settings.instructions.encode("utf-8")).hexdigest(),
        "search": "vector search in Qdrant Edge",
        "max_reply_tokens": MAX_REPLY_TOKENS,
        "time_limit_seconds": TIME_LIMIT_SECONDS,
        "retries": RETRIES,
    }


def check_allowed(part: str, settings: dict, bug_rerun: str | None, results: Path) -> None:
    """R8-R10: at most 6 tuning runs, then at most 2 final runs with settings that were tuned."""
    if part == "tuning" and answer_files("final", results) and not bug_rerun:
        raise FileProblem("the final questions have been answered, so the settings can't be tuned any more")
    if part == "final" and settings not in [read(path)["settings"] for path in answer_files("tuning", results)]:
        raise FileProblem("these settings don't match any saved tuning run")
    if part == "final" and any(read(path)["settings"] != settings for path in counted_runs("final", results)) and not bug_rerun:
        raise FileProblem("the first final run used other settings")
    used = len(counted_runs(part, results))
    if used >= LIMITS[part] and not bug_rerun:
        raise FileProblem(f"{used} {part} runs are saved, and {LIMITS[part]} is the limit")


def file_path(results: Path, now: datetime, commit: str, part: str) -> Path:
    """A name no other run has, so that answers already paid for can always be saved."""
    while True:
        path = results / f"{now:%Y-%m-%d-%H%M%S}-{commit[:7]}-answers-{part}.json"
        if not path.exists():
            return path
        now += timedelta(seconds=1)


def answer_all(questions: list[dict], chain) -> list[dict]:
    """Four at a time. The first failure stops the run, because an incomplete run isn't a result (R7)."""

    def one(question: dict) -> dict:
        try:
            answer = chain.invoke({"set": question["set"], "question": question["question"]})
        except AnswerError as error:
            raise AnswerError(f"{question['id']}: {error}") from None
        return {"id": question["id"], **answer.as_dict()}

    with ThreadPoolExecutor(AT_ONCE) as pool:
        waiting = [pool.submit(one, question) for question in questions]
        try:
            return [future.result() for future in waiting]
        except BaseException:
            pool.shutdown(wait=True, cancel_futures=True)
            raise


def check_answers(record: dict, questions: list[dict], chunks: dict[str, dict]) -> None:
    """Check the finished file against the chunks, whatever the code above did (R1-R3, R17)."""
    if [line["id"] for line in record["lines"]] != [question["id"] for question in questions]:
        raise FileProblem("the file doesn't have one line for every question")
    for line in record["lines"]:
        cited = {chunk_id for claim in line["claims"] for chunk_id in claim["chunk_ids"]}
        if any(not claim["chunk_ids"] for claim in line["claims"]) or not cited <= set(line["sections_used"]):
            raise FileProblem(f"{line['id']}: a claim cites nothing, or a section that wasn't given")
        if (line["outcome"] == NOT_COVERED) != (not line["claims"]):
            raise FileProblem(f"{line['id']}: the outcome doesn't match the claims")
        if {citation["chunk_id"] for citation in line["citations"]} != cited:
            raise FileProblem(f"{line['id']}: the citations don't match the claims")
        for citation in line["citations"]:
            if citation != {field: chunks[citation["chunk_id"]][field] for field in CITATION_FIELDS}:
                raise FileProblem(f"{line['id']}: a citation doesn't match the chunk file")
    empty = [f"{part}.{key}" for part in ("run", "settings", "inputs") for key, value in record[part].items() if value in ("", None)]
    if set(empty) - {"run.bug_rerun"}:
        raise FileProblem(f"missing details: {', '.join(empty)}")
    if record["counts"] != count_outcomes(questions, record["lines"]):
        raise FileProblem("the counts don't match the answers")


def main(
    arguments: list[str] | None = None,
    find: Callable[[Inputs], OpenSearch] = open_search,
    make_ask: Callable[[Spending, AnswerSettings], Ask] = paid,
    count: Callable[[str], int] = count_tokens,
    questions_file: Path = QUESTIONS,
    chunk_files: dict[int, Path] = CHUNK_FILES,
    results: Path = RESULTS,
    private: Path = PRIVATE,
    spending_file: Path = SPENDING,
    repository: Path = ROOT,
) -> int:
    parser = argparse.ArgumentParser(description="Answer the tuning or final questions. This is paid.")
    parser.add_argument("part", choices=sorted(LIMITS))
    parser.add_argument("--reason", required=True, help="why this run is needed")
    parser.add_argument("--sections", type=int, choices=(5, 8), help="tuning only")
    parser.add_argument("--reasoning", choices=("none", "low", "medium"), help="tuning only")
    parser.add_argument("--bug-rerun", help="the bug that was fixed, if this repeats an earlier run because of one")
    options = parser.parse_args(arguments)
    if not options.reason.strip() or (options.bug_rerun is not None and not options.bug_rerun.strip()):
        parser.error("a reason can't be empty")
    changes = {key: value for key in ("sections", "reasoning") if (value := getattr(options, key)) is not None}
    if options.part == "final" and changes:
        parser.error("a final run always uses the settings in settings.py")

    git = git_state(repository, TRACKED)
    if git["uncommitted_changes"] is not False:
        print("Stopped: there are uncommitted changes. Commit them first, so the result can be traced", file=sys.stderr)
        return 1
    settings, now = AnswerSettings(**changes), datetime.now().astimezone()
    try:
        check_allowed(options.part, full_settings(settings), options.bug_rerun, results)
        inputs = load_inputs(questions_file, chunk_files)
        chunks = inputs.chunks_by_id
        questions = [question for question in inputs.questions if question["part"] == options.part]
        opened = find(inputs)
        try:
            lock = threading.Lock()

            def search(number: int, text: str, k: int):
                with lock:  # the index isn't known to be safe with several searches at once
                    return opened.search(number, text, k)

            prompts = [
                write_messages(
                    question["question"],
                    [chunks[chunk_id] for chunk_id, _ in search(question["set"], question["question"], settings.sections)],
                    settings.instructions,
                )
                for question in questions
            ]
            with Spending(f"answers, {options.part}", spending_file) as spending:
                spending.check_estimate(estimate_cost(prompts, EXPECTED_REPLY_TOKENS, count=count))
                lines = answer_all(questions, answer_chain(search, chunks, make_ask(spending, settings), settings))
                cost = round(spending.run_cost, 8)
        finally:
            opened.close()
        public, withheld = withhold(lines, uncleared_runs(list(chunks.values())))
        record = {
            "run": {
                "date": now.isoformat(timespec="seconds"),
                **git,
                "part": options.part,
                "reason": options.reason,
                "bug_rerun": options.bug_rerun,
            },
            "settings": full_settings(settings),
            "prices_per_million_usd": asdict(PRICES[MODEL]),
            "models_returned": sorted({line["usage"]["model"] for line in lines}),
            "inputs": {"test_set_version": inputs.version, **inputs.checksums, "vectors_sha256": opened.vectors_sha256},
            "counts": count_outcomes(questions, lines),
            "cost_usd": cost,
            "lines": public,
        }
        check_answers(record, questions, chunks)
        path = file_path(results, now, git["git_commit"], options.part)
        if withheld:
            save_new(withheld, private_file(path, private))
        save_new(record, path)
    except (InputError, EmbeddingError, IndexProblem, AnswerError, SpendingLimit, FileProblem) as error:
        print(f"Stopped, and no result was saved: {error}", file=sys.stderr)
        return 1
    print(json.dumps(record["counts"], indent=2))
    print(f"Answered {len(lines)} questions for ${cost:.6f}. Saved to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
