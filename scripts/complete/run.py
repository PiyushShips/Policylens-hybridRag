"""Answer the 009 tuning or final questions with the 005 or the 009 version, and save every answer.

Usage: uv run --env-file .env python -m scripts.complete.run tuning --version 009 --reason "..." [--sections 16] [--split]
       uv run --env-file .env python -m scripts.complete.run final --version 005 --reason "..."

This is paid. It answers only. `scripts.complete.judge` gives the verdicts, so that the
user can grade answers before any verdict exists.
"""

import argparse
import hashlib
import json
import sys
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime

import numpy as np

from policylens.answers.answer import AnswerError, Ask, ModelReply, Search, answer_chain, write_messages
from policylens.answers.model import PRICES, Spending, SpendingLimit, count_tokens, estimate_cost
from policylens.answers.settings import MODEL, AnswerSettings, CompleteSettings
from policylens.answers.split import (
    SPLIT_INSTRUCTIONS,
    SPLIT_REASONING,
    SearchVectors,
    split_ask,
    split_finder,
    split_messages,
)
from policylens.ingestion.report import git_state
from policylens.search.embeddings import EmbeddingError, SavedVectors
from policylens.search.embeddings import openai_call as embedding_call
from policylens.search.hybrid import HybridSearch, IndexProblem, saved_only
from scripts.answers import run as run_005
from scripts.answers.files import FileProblem, counted_runs, private_file, read, save_new, uncleared_runs, withhold
from scripts.answers.score import count_outcomes
from scripts.complete.inputs import NEW, OLD, TRACKED_009, VERSIONS, Places, kind_of_run, load_inputs
from scripts.eval.inputs import InputError, Inputs
from scripts.eval.run import all_texts, vectors_checksum

LIMITS = {"tuning": 6, "final": 2}  # tuning rounds in total, and final runs of each version
SECTIONS = (8, 12, 16)
EXPECTED_SPLIT_TOKENS = 200  # for the estimate only


@dataclass(frozen=True)
class OpenSearch:
    search: Search
    vectors_sha256: str
    prepare: Callable[[list[str]], float]  # makes vectors for split searches, and returns the cost
    close: Callable[[], None] = lambda: None


def open_search(inputs: Inputs, spending: Spending, split: bool) -> OpenSearch:
    """Vector search in Qdrant Edge, as in 005. Only the searches from splitting need new, paid vectors."""
    saved = SavedVectors()
    vector_of = saved_only(saved)
    checksum = vectors_checksum(np.stack([vector_of(text) for text in all_texts(inputs)]))
    prepare = lambda texts: 0.0  # noqa: E731
    if split:
        made = SearchVectors(saved, embedding_call(), spending)
        vector_of, prepare = made.vector_of, made.prepare
    index = HybridSearch(inputs.chunks_by_set, vector_of)
    return OpenSearch(index.vector_search, checksum, prepare, index.close)


def paid(spending: Spending, settings: AnswerSettings) -> tuple[Ask, Ask | None]:
    """The real model, for answers and, if it's on, for splitting."""
    return run_005.paid(spending, settings), split_ask(spending) if splits(settings) else None


def splits(settings: AnswerSettings) -> bool:
    return getattr(settings, "split", False)


def full_settings(settings: AnswerSettings) -> dict:
    full = run_005.full_settings(settings)
    if splits(settings):
        checksum = hashlib.sha256(SPLIT_INSTRUCTIONS.encode("utf-8")).hexdigest()
        full["splitting"] = {"reasoning": SPLIT_REASONING, "instructions_sha256": checksum}
    return full


def check_allowed(part: str, version: str, settings: dict, commit: str, bug_rerun: str | None, places: Places) -> None:
    """R10 and R13. Only a rerun for a named bug may pass the limits."""
    tuning, final = ({v: counted_runs(kind_of_run(p, v), places.results) for v in VERSIONS} for p in ("tuning", "final"))
    if part == "final":
        if not places.sample.exists():
            raise FileProblem("the answers to grade haven't been picked. Run `scripts.complete.grade pick` first")
        if settings not in [read(path)["settings"] for path in tuning[version]]:
            raise FileProblem("these settings don't match any saved tuning run")
    if bug_rerun:
        return
    if part == "tuning":
        if any(final.values()):
            raise FileProblem("the final questions have been answered, so the settings can't be tuned any more")
        if settings in [read(path)["settings"] for path in tuning[version]]:
            raise FileProblem("these settings have already been run, and a second try could pass by luck")
        used = sum(map(len, tuning.values()))
        if used >= LIMITS[part]:
            raise FileProblem(f"{used} tuning runs are saved, and {LIMITS[part]} is the limit")
        return
    if len(final[version]) >= LIMITS[part]:
        raise FileProblem(f"{LIMITS[part]} final runs of the {version} version are saved, and that is the limit")
    if final[version] and read(final[version][0])["settings"] != settings:
        raise FileProblem("the first final run of this version used other settings")
    if any(read(path)["run"]["git_commit"] != commit for own in final.values() for path in own):
        raise FileProblem("an earlier final run used another commit, so the runs couldn't be compared (R9)")


def answer_questions(inputs: Inputs, settings: AnswerSettings, spending: Spending, find, make_asks, count) -> tuple[list[dict], str]:
    """Every answer, and the checksum of the vectors behind the search."""
    ask, ask_to_split = make_asks(spending, settings)
    opened = find(inputs, spending, splits(settings))
    try:
        lock, chunks = threading.Lock(), inputs.chunks_by_id

        def search(number: int, text: str, k: int):
            with lock:  # the index isn't known to be safe with several searches at once
                return opened.search(number, text, k)

        prompts = [
            write_messages(
                question["question"],
                [chunks[chunk_id] for chunk_id, _ in search(question["set"], question["question"], settings.sections)],
                settings.instructions,
            )
            for question in inputs.questions
        ]
        estimate = estimate_cost(prompts, run_005.EXPECTED_REPLY_TOKENS, count=count)
        finder = None
        if ask_to_split:
            finder = split_finder(ask_to_split, opened.prepare)
            split_prompts = [split_messages(question["question"]) for question in inputs.questions]
            estimate += estimate_cost(split_prompts, EXPECTED_SPLIT_TOKENS, count=count)
        spending.check_estimate(estimate)
        chain = answer_chain(search, chunks, ask, settings, finder)
        return run_005.answer_all(inputs.questions, chain), opened.vectors_sha256
    finally:
        opened.close()


def main(
    arguments: list[str] | None = None,
    find: Callable[[Inputs, Spending, bool], OpenSearch] = open_search,
    make_asks: Callable[[Spending, AnswerSettings], tuple[Ask, Ask | None]] = paid,
    count: Callable[[str], int] = count_tokens,
    places: Places = Places(),
) -> int:
    parser = argparse.ArgumentParser(description="Answer the 009 tuning or final questions. This is paid.")
    parser.add_argument("part", choices=sorted(LIMITS))
    parser.add_argument("--version", required=True, choices=VERSIONS, help="005 is before, 009 is after")
    parser.add_argument("--reason", required=True, help="why this run is needed")
    parser.add_argument("--sections", type=int, choices=SECTIONS, help="009 tuning only")
    parser.add_argument("--split", action="store_true", default=None, help="009 tuning only: split each question")
    parser.add_argument("--bug-rerun", help="the bug that was fixed, if this repeats an earlier run because of one")
    options = parser.parse_args(arguments)
    if not options.reason.strip() or (options.bug_rerun is not None and not options.bug_rerun.strip()):
        parser.error("a reason can't be empty")
    changes = {key: value for key in ("sections", "split") if (value := getattr(options, key)) is not None}
    if changes and (options.part == "final" or options.version == OLD):
        parser.error("only a 009 tuning run can change settings. Every other run uses the ones in settings.py")

    git = git_state(places.repository, TRACKED_009)
    if git["uncommitted_changes"] is not False:
        print("Stopped: there are uncommitted changes. Commit them first, so the result can be traced", file=sys.stderr)
        return 1
    settings = CompleteSettings(**changes) if options.version == NEW else AnswerSettings()
    now, kind = datetime.now().astimezone(), kind_of_run(options.part, options.version)
    try:
        check_allowed(
            options.part, options.version, full_settings(settings), git["git_commit"], options.bug_rerun, places
        )
        inputs = load_inputs(options.part, places)
        with Spending(f"answers, {kind}", places.spending) as spending:
            lines, vectors_sha256 = answer_questions(inputs, settings, spending, find, make_asks, count)
            cost = round(spending.run_cost, 8)
        chunks = inputs.chunks_by_id
        public, withheld = withhold(lines, uncleared_runs(list(chunks.values())))
        record = {
            "run": {
                "date": now.isoformat(timespec="seconds"),
                **git,
                "part": options.part,
                "version": options.version,
                "reason": options.reason,
                "bug_rerun": options.bug_rerun,
            },
            "settings": full_settings(settings),
            "prices_per_million_usd": asdict(PRICES[MODEL]),
            "models_returned": sorted({line["usage"]["model"] for line in lines}),
            "inputs": {"test_set_version": inputs.version, **inputs.checksums, "vectors_sha256": vectors_sha256},
            "counts": count_outcomes(inputs.questions, lines),
            "cost_usd": cost,
            "lines": public,
        }
        run_005.check_answers(record, inputs.questions, chunks)
        path = run_005.file_path(places.results, now, git["git_commit"], kind)
        if withheld:
            save_new(withheld, private_file(path, places.private))
        save_new(record, path)
    except (InputError, EmbeddingError, IndexProblem, AnswerError, SpendingLimit, FileProblem) as error:
        print(f"Stopped, and no result was saved: {error}", file=sys.stderr)
        return 1
    print(json.dumps(record["counts"], indent=2))
    print(f"Answered {len(lines)} questions for ${cost:.6f}. Saved to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
