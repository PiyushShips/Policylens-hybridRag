"""How fast, cheap and reliable is the finished backend on the laptop? (006 T8)

Usage: uv run --env-file .env python -m scripts.api.measure --reason "..."

This is paid, about 3 cents. It starts the real backend in its own process, exactly as
`python -m policylens.api` does, and sends it all 120 Set 1 questions, one at a time. They
are only realistic traffic: no answer is saved, scored or used for tuning. Everything
already paid for is saved, even if the run stops early.
"""

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import datetime
from importlib.metadata import version
from math import ceil
from pathlib import Path
from statistics import median

import httpx

from policylens.answers.model import PRICES, Spending, SpendingLimit
from policylens.answers.settings import MODEL, RETRIES, AnswerSettings
from policylens.api.package import CHUNKS, MANIFEST
from policylens.api.service import SECONDS
from policylens.api.settings import Limits, read_settings
from policylens.api.usage import highest_first_try
from policylens.api.vectors import PRICE as VECTOR_PRICE
from policylens.ingestion.report import git_state
from policylens.search.embeddings import KEY_NAME, MODEL as VECTOR_MODEL, ROOT
from scripts.answers.files import TRACKED, FileProblem, save_new
from scripts.api.memory import LIBRARIES, LIMIT_MB, START_SECONDS, free_port, stop_and_measure
from scripts.api.trial import LIMIT_USD, RESULTS, SPENDING, new_path
from scripts.testset.questions import QUESTIONS, load

QUESTION_COUNT = 120
MOST_FAILURES = 1
RAISED = {"POLICYLENS_VISITOR_PER_MINUTE": "1000", "POLICYLENS_VISITOR_PER_DAY": "1000"}
OPENAI_ADDRESSES = ("OPENAI_BASE_URL", "OPENAI_API_BASE")  # these could send the questions somewhere else
USAGE_FIELDS = ("input_tokens", "output_tokens", "cost_usd", "attempts", "model")


def ask(client: httpx.Client, question: dict) -> dict:
    """One question, timed from sending it. No text of the answer is kept."""
    entry = {"id": question["id"]}
    started = time.perf_counter()
    first, claims, discards, last = None, 0, 0, None
    seconds = lambda: round(time.perf_counter() - started, 2)  # noqa: E731
    try:
        with client.stream("POST", "/api/ask", json={"question": question["question"]}) as response:
            if response.status_code != 200:
                return {**entry, "error": json.loads(response.read())["code"], "seconds_to_finish": seconds()}
            event = None
            for line in response.iter_lines():
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: "):
                    if event == "claim":
                        first, claims = seconds() if first is None else first, claims + 1
                    elif event == "discard":
                        claims, discards = 0, discards + 1
                    else:
                        last = event, json.loads(line[6:]), seconds()
    except (httpx.HTTPError, ValueError, KeyError) as error:
        return {**entry, "error": f"no reply ({type(error).__name__})", "seconds_to_finish": seconds()}
    if last is None or last[0] != "answer":
        return {**entry, "error": last[1]["code"] if last else "ended early", "seconds_to_finish": last[2] if last else seconds()}
    answer = last[1]
    return {
        **entry,
        "outcome": answer["outcome"],
        "claims": claims,
        "discards": discards,
        "seconds_to_first_claim": first,  # none if nothing was found
        "seconds_to_finish": last[2],
        **{field: answer["usage"][field] for field in USAGE_FIELDS},
    }


def ask_all(questions: list[dict], data: Path, key: str, spending: Spending, highest: float, openai: str | None) -> dict:
    """Start the backend, ask everything, stop it. Entries paid for are always returned."""
    port, entries, stopped, peak = free_port(), [], None, None
    environment = {**os.environ, **RAISED, KEY_NAME: key, "POLICYLENS_DATA": str(data), "POLICYLENS_HOST": "127.0.0.1", "PORT": str(port)}
    if openai:
        environment["OPENAI_BASE_URL"] = openai
    server = subprocess.Popen([sys.executable, "-m", "policylens.api"], cwd=ROOT, env=environment, stdout=subprocess.DEVNULL)
    try:
        # A little longer than the app's own limit, so that its error arrives first.
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=SECONDS + 15, trust_env=False) as client:
            started = time.monotonic()
            while True:
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                    raise FileProblem("the backend isn't ready. Run `uv run python -m policylens.api.package`")
                except httpx.TransportError:
                    if server.poll() is not None or time.monotonic() - started > START_SECONDS:
                        raise FileProblem("the backend didn't start") from None
                    time.sleep(0.1)
            for number, question in enumerate(questions, start=1):
                try:
                    spending.reserve(highest)
                except SpendingLimit as error:
                    stopped = str(error)
                    break
                cost = None
                try:
                    entries.append(ask(client, question))
                    cost = entries[-1].get("cost_usd")  # after an error it isn't known, so the highest stays
                finally:
                    spending.settle(highest, cost)
                if number % 20 == 0:
                    print(f"{number} of {len(questions)} asked", flush=True)
                if server.poll() is not None:
                    stopped = "the backend stopped"
                    break
        if server.returncode is None:
            peak = stop_and_measure(server)
    finally:
        if server.returncode is None:
            server.kill()
            server.wait()
    return {"entries": entries, "stopped": stopped, "peak_mb": peak}


def percentile_95(values: list[float]) -> float:
    """As in 005: the value that 95% of them don't pass."""
    return sorted(values)[ceil(0.95 * len(values)) - 1]


def summarize(entries: list[dict]) -> dict:
    """Times and costs are for finished answers. Failed ones are counted separately."""
    done = [entry for entry in entries if "error" not in entry]
    finish = [entry["seconds_to_finish"] for entry in done]
    first = [entry["seconds_to_first_claim"] for entry in done if entry["seconds_to_first_claim"] is not None]
    both = lambda values: {"median": round(median(values), 2), "p95": percentile_95(values)} if values else None  # noqa: E731
    return {
        "asked": len(entries),
        "answered": len(done),
        "failed": len(entries) - len(done),
        "needed_another_try": sum(entry["attempts"] > 1 for entry in done),
        "seconds_to_finish": both(finish),
        "seconds_to_first_claim": both(first),
        "answers_with_a_claim": len(first),
        "cost_per_1000_usd": round(1000 * sum(entry["cost_usd"] for entry in done) / len(done), 4) if done else None,
    }


def problems(record: dict, ids: list[str]) -> list[str]:
    """What is missing from a complete result."""
    found = [f"{part}.{key}" for part in ("run", "settings", "machine") for key, value in record[part].items() if value in ("", None)]
    if [entry["id"] for entry in record["entries"]] != ids:
        found.append("an entry for every question")
    for entry in record["entries"]:
        needed = {"seconds_to_finish"} if "error" in entry else {"seconds_to_finish", "outcome", *USAGE_FIELDS}
        if any(entry.get(name) in (None, "") for name in needed):
            found.append(entry["id"])
        elif "error" not in entry and (entry["seconds_to_first_claim"] is None) != (entry["claims"] == 0):
            found.append(entry["id"])
    if record["peak_mb"] is None:
        found.append("peak memory")
    return found


def main(
    arguments: list[str] | None = None,
    questions_file: Path = QUESTIONS,
    data: Path | None = None,
    results: Path = RESULTS,
    spending_limit: float = LIMIT_USD,
    openai: str | None = None,
    repository: Path = ROOT,
) -> int:
    """`openai` is only for tests, which run a made-up OpenAI on this computer."""
    parser = argparse.ArgumentParser(description="Measure the backend with all 120 Set 1 questions. This is paid.")
    parser.add_argument("--reason", required=True, help="why this run is needed")
    options = parser.parse_args(arguments)
    if not options.reason.strip():
        parser.error("a reason can't be empty")
    git = git_state(repository, TRACKED)
    key = os.environ.get(KEY_NAME, "").strip()
    problem = None
    if git["uncommitted_changes"] is not False:
        problem = "there are uncommitted changes. Commit them first, so the result can be traced"
    elif not key:
        problem = f"{KEY_NAME} isn't set. Start the command with `uv run --env-file .env`"
    elif any(os.environ.get(name) for name in OPENAI_ADDRESSES):
        problem = f"{' or '.join(OPENAI_ADDRESSES)} is set, so this wouldn't measure the real OpenAI"
    if problem:
        print(f"Stopped: {problem}", file=sys.stderr)
        return 1
    now, data = datetime.now().astimezone(), data or read_settings({}).data
    questions = [question for question in load(questions_file) if question["set"] == 1]
    try:
        if len(questions) != QUESTION_COUNT:
            raise FileProblem(f"{QUESTION_COUNT} questions are needed, and {len(questions)} were found")
        try:
            files = json.loads((data / MANIFEST).read_text(encoding="utf-8"))["files"]
            chunks = [json.loads(line) for line in (data / CHUNKS).read_text(encoding="utf-8").splitlines()]
        except (OSError, ValueError, KeyError):
            raise FileProblem("the app folder is missing. Run `uv run python -m policylens.api.package`") from None
        limits = Limits()
        highest = (RETRIES + 1) * highest_first_try(chunks, limits)  # if every try of every call fails
        with Spending("006 measure", results / SPENDING.name, spending_limit, spending_limit) as spending:
            measured = ask_all(questions, data, key, spending, highest, openai)
            cost = round(spending.run_cost, 8)
        summary = summarize(measured["entries"])
        record = {
            "run": {"date": now.isoformat(timespec="seconds"), **git, "reason": options.reason},
            "what": "LAPTOP RESULT: the finished backend, asked all 120 Set 1 questions one at a time. No answer is scored",
            "complete": True,
            "stopped": measured["stopped"],
            "settings": {
                "model": MODEL, "vector_model": VECTOR_MODEL, **asdict(AnswerSettings()), "retries": RETRIES,
                "seconds_allowed": SECONDS, "limits": asdict(limits), "visitor_limits_raised_for_this_run": RAISED,
            },
            "prices_per_million_usd": {MODEL: asdict(PRICES[MODEL]), VECTOR_MODEL: VECTOR_PRICE},
            "machine": {"system": platform.platform(), "processor": platform.machine(), "python": platform.python_version()},
            "libraries": {name: version(name) for name in LIBRARIES},
            "app_files_sha256": files,
            "cost_usd": cost,
            "peak_mb": measured["peak_mb"],
            "summary": summary,
            "targets": {
                "peak_mb_at_most": LIMIT_MB, "failed_at_most": MOST_FAILURES, "cost_per_1000_usd_about": 1.0,
                "memory_met": measured["peak_mb"] is not None and measured["peak_mb"] <= LIMIT_MB,
                "failures_met": summary["asked"] == QUESTION_COUNT and summary["failed"] <= MOST_FAILURES,
            },
            "entries": measured["entries"],
        }  # fmt: skip
        missing = problems(record, [question["id"] for question in questions])
        record["complete"] = not missing and not measured["stopped"]
        if key in json.dumps(record):
            raise FileProblem("the result would have held the key")
        path = save_new(record, new_path(results, now, git["git_commit"], "laptop"))
    except (FileProblem, SpendingLimit) as error:
        print(f"Stopped, and no result was saved: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"peak_mb": record["peak_mb"], **summary}, indent=2))
    if not record["complete"]:
        print(f"INCOMPLETE: {measured['stopped'] or 'missing ' + ', '.join(missing[:5])}", file=sys.stderr)
    print(f"Cost ${cost:.6f}. Saved to {path}")
    return 0 if record["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
