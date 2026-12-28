"""Does the page work with the real backend? 10 questions asked in a real browser. (007 T9)

Usage: uv run --env-file .env python -m scripts.ui.visit --reason "..."

This is paid, under a cent. First it runs the free browser tests, to keep their measurements,
and stops if one fails. Then it starts the real backend and the built page, asks the 10
questions below in Chromium, and compares what the page shows with what the API sent. Every
citation is opened. This checks the page, not the answers: nothing is scored or tuned.
"""

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import httpx

from policylens.answers.model import PRICES, Spending, SpendingLimit
from policylens.answers.settings import MODEL, RETRIES, AnswerSettings
from policylens.api.package import CHUNKS, MANIFEST
from policylens.api.settings import Limits, read_settings
from policylens.api.usage import highest_first_try
from policylens.api.vectors import PRICE as VECTOR_PRICE
from policylens.ingestion.report import git_state
from policylens.search.embeddings import KEY_NAME, MODEL as VECTOR_MODEL, ROOT
from scripts.answers.files import TRACKED, FileProblem, save_new
from scripts.api.measure import OPENAI_ADDRESSES, RAISED
from scripts.api.memory import START_SECONDS, free_port
from scripts.api.trial import new_path

FRONTEND = ROOT / "frontend"
RESULTS = ROOT / "eval/results/007-react-ui"
LIMIT_USD = 0.25  # for every paid run in 007 together
MOST_ADDED_MS = MOST_REACTION_MS = 100
MOST_BYTES = 300_000
EXAMPLE, TABLE_OR_OLD, NOT_COVERED = "example", "table or old policy", "not covered"

# Newly written, and none is in a test set (R18). The first four are the page's own examples.
QUESTIONS = [
    (EXAMPLE, "How fast must I report a lost laptop?"),
    (EXAMPLE, "Can I use a USB stick?"),
    (EXAMPLE, "When do shift workers call in sick?"),
    (EXAMPLE, "How do I raise a grievance?"),
    (TABLE_OR_OLD, "What do the four performance ratings mean?"),
    (TABLE_OR_OLD, "What does each incident grade mean, and how quickly is each one handled?"),
    (TABLE_OR_OLD, "What did the old annual leave policy from 2023 say about unused leave?"),
    (NOT_COVERED, "Where can I park my bicycle?"),
    (NOT_COVERED, "What is on the canteen menu this week?"),
    (NOT_COVERED, "Is there a company choir I can join?"),
]
# Failures that can come from OpenAI or the connection. That question may be asked once more.
ASK_AGAIN = {"failed", "too_slow", "lost"}
NEEDED = ("outcome", "claims", "citations", "citations_opened", "milliseconds_added", "seconds", "attempts", "cost_usd")


def without_key() -> dict[str, str]:
    """Only the backend gets the key. The build, the browser and the page tests never see it."""
    return {name: value for name, value in os.environ.items() if name != KEY_NAME}


def measure_page() -> dict:
    """Run the free browser tests, and return what they measured."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "measured.jsonl"
        command = ["npx", "playwright", "test", "--reporter=json"]
        done = subprocess.run(
            command, cwd=FRONTEND, env={**without_key(), "POLICYLENS_MEASURED": str(file)}, capture_output=True, text=True
        )
        try:
            stats = json.loads(done.stdout)["stats"]
            lines = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
        except (ValueError, KeyError, OSError):
            raise FileProblem("the browser tests couldn't run. Try `npm run test:browser` in frontend/") from None
    if done.returncode or stats["unexpected"] or stats["flaky"]:
        raise FileProblem(f"{stats['unexpected']} browser tests failed. Fix the page before paying for real questions")
    values = lambda what: [line["value"] for line in lines if line["what"] == what]  # noqa: E731
    return {
        "tests_passed": stats["expected"],
        "tests_skipped": stats["skipped"],
        "slowest_reaction_ms": round(max(values("reaction_ms")), 1),
        "reactions_measured": len(values("reaction_ms")),
        "first_view_bytes": max(values("first_view_bytes")),
        "accessibility_checks": len(values("accessibility_failures")),
        "accessibility_failures": sum(values("accessibility_failures")),
    }


def wait_for(address: str, server: subprocess.Popen) -> None:
    started = time.monotonic()
    while True:
        try:
            if httpx.get(f"{address}/api/health", trust_env=False).status_code == 200:
                return
            raise FileProblem("the backend isn't ready. Run `uv run python -m policylens.api.package`")
        except httpx.TransportError:
            if server.poll() is not None or time.monotonic() - started > START_SECONDS:
                raise FileProblem("the backend didn't start") from None
            time.sleep(0.1)


def visit_all(data: Path, key: str, spending: Spending, highest: float, pictures: Path, openai: str | None) -> dict:
    """Start the backend and the browser, ask everything, stop them. Entries paid for are always returned."""
    port, page_port = free_port(), free_port()
    address, entries, stopped, visitor = f"http://127.0.0.1:{port}", [], None, None
    environment = {
        **os.environ, **RAISED, KEY_NAME: key, "POLICYLENS_DATA": str(data), "POLICYLENS_HOST": "127.0.0.1", "PORT": str(port),
        "POLICYLENS_ALLOWED_ORIGINS": f"http://localhost:{page_port}",
    }  # fmt: skip
    if openai:
        environment["OPENAI_BASE_URL"] = openai
    server = subprocess.Popen([sys.executable, "-m", "policylens.api"], cwd=ROOT, env=environment, stdout=subprocess.DEVNULL)
    try:
        wait_for(address, server)
        visitor = subprocess.Popen(
            ["node", "tests/real-visit.ts", address, str(page_port)],
            cwd=FRONTEND, env=without_key(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )  # fmt: skip
        hello = visitor.stdout.readline()
        if not hello:
            raise FileProblem("the page or its browser didn't start. Run `npm ci` in frontend/")
        browser = json.loads(hello)["browser"]

        def ask(number: int, kind: str, question: str) -> dict:
            """One paid question. Raises SpendingLimit before it is asked if there isn't enough left."""
            spending.reserve(highest)
            cost = None  # after an error it isn't known, so the highest stays
            try:
                asked = {"question": question, "how": "example" if kind == EXAMPLE else "typed", "picture": str(pictures / f"{number:02}")}
                visitor.stdin.write(json.dumps(asked) + "\n")
                visitor.stdin.flush()
                reply = visitor.stdout.readline()
                if not reply:
                    raise BrokenPipeError
                cost = (found := json.loads(reply)).get("cost_usd")
                return found
            finally:
                spending.settle(highest, cost)

        for number, (kind, question) in enumerate(QUESTIONS, start=1):
            entry = {"number": number, "kind": kind, "question": question}
            try:
                found = ask(number, kind, question)
                if found.get("error") in ASK_AGAIN:
                    # Kept in the entry even if the second try can't be paid for.
                    entries.append({**entry, **found, "earlier_error": None})
                    found, earlier = ask(number, kind, question), entries.pop()
                    entry["earlier_error"] = earlier["error"]
                entries.append({"earlier_error": None, **entry, **found})
            except SpendingLimit as error:
                stopped = str(error)
                break
            except (BrokenPipeError, ValueError):
                stopped = "the browser stopped"
                break
            print(f"{number} of {len(QUESTIONS)}: {found.get('outcome') or found['error']}", flush=True)
    finally:
        if visitor:
            try:
                visitor.communicate(timeout=20)
            except (subprocess.TimeoutExpired, BrokenPipeError, ValueError):
                visitor.kill()
                visitor.wait()
        server.terminate()
        try:
            server.wait(20)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
    return {"entries": entries, "stopped": stopped, "browser": browser}


def is_complete_visit(entry: dict) -> bool:
    """The page showed what the API sent, and every citation opened."""
    return "error" not in entry and not entry["differences"] and entry["citations_opened"] == entry["citations"]


def problems(record: dict) -> list[str]:
    """What is missing from a complete result."""
    found = [f"{part}.{name}" for part in ("run", "settings", "machine", "page_tests") for name, value in record[part].items() if value in ("", None)]
    if [entry["question"] for entry in record["entries"]] != [question for _, question in QUESTIONS]:
        found.append("an entry for every question")
    for entry in record["entries"]:
        needed = ("error", "error_shown", "differences") if "error" in entry else (*NEEDED, "differences", "complete_visit")
        found += [f"question {entry['number']}: {name}" for name in needed if entry.get(name) in (None, "")]
    return found


def main(
    arguments: list[str] | None = None,
    data: Path | None = None,
    results: Path = RESULTS,
    spending_limit: float = LIMIT_USD,
    openai: str | None = None,
    repository: Path = ROOT,
    page_tests: Callable[[], dict] = measure_page,
) -> int:
    """`openai` and `page_tests` are only for tests, which run a made-up OpenAI on this computer."""
    parser = argparse.ArgumentParser(description="Ask 10 real questions through the page. This is paid.")
    parser.add_argument("--reason", required=True, help="why this run is needed")
    options = parser.parse_args(arguments)
    if not options.reason.strip():
        parser.error("a reason can't be empty")
    git = git_state(repository, (*TRACKED, "frontend"))
    key = os.environ.get(KEY_NAME, "").strip()
    problem = None
    if git["uncommitted_changes"] is not False:
        problem = "there are uncommitted changes. Commit them first, so the result can be traced"
    elif not key:
        problem = f"{KEY_NAME} isn't set. Start the command with `uv run --env-file .env`"
    elif any(os.environ.get(name) for name in OPENAI_ADDRESSES):
        problem = f"{' or '.join(OPENAI_ADDRESSES)} is set, so this wouldn't use the real OpenAI"
    if problem:
        print(f"Stopped: {problem}", file=sys.stderr)
        return 1
    now, data = datetime.now().astimezone(), data or read_settings({}).data
    try:
        try:
            files = json.loads((data / MANIFEST).read_text(encoding="utf-8"))["files"]
            chunks = [json.loads(line) for line in (data / CHUNKS).read_text(encoding="utf-8").splitlines()]
        except (OSError, ValueError, KeyError):
            raise FileProblem("the app folder is missing. Run `uv run python -m policylens.api.package`") from None
        print("Running the free browser tests first", flush=True)
        tests = page_tests()
        limits = Limits()
        highest = (RETRIES + 1) * highest_first_try(chunks, limits)  # if every try of every call fails
        path = new_path(results, now, git["git_commit"], "visits")
        pictures = path.with_suffix("")
        with Spending("007 visits", results / "spending.json", spending_limit, spending_limit) as spending:
            visited = visit_all(data, key, spending, highest, pictures, openai)
            cost = round(spending.run_cost, 8)
        by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
        for entry in visited["entries"]:
            cited = [by_id[one] for one in entry.get("cited", [])]
            entry["cites_a_table"] = any("|---" in chunk["text"] for chunk in cited)
            entry["cites_an_old_policy"] = any(chunk["status"] == "superseded" for chunk in cited)
            entry["complete_visit"] = is_complete_visit(entry)
        entries = visited["entries"]
        added = [entry["milliseconds_added"] for entry in entries if "error" not in entry]
        metrics = {
            "complete_visits": sum(entry["complete_visit"] for entry in entries),
            "slowest_added_ms": max(added, default=None),
            "slowest_reaction_ms": tests["slowest_reaction_ms"],
            "first_view_bytes": tests["first_view_bytes"],
        }
        record = {
            "run": {"date": now.isoformat(timespec="seconds"), **git, "reason": options.reason},
            "what": "LAPTOP RESULT: 10 questions asked through the page with the real backend. Checks the page. No answer is scored",
            "how_the_added_time_is_measured": "in the page, from its code receiving the last piece of the answer to the finished answer being drawn",
            "complete": True,
            "stopped": visited["stopped"],
            "settings": {
                "model": MODEL, "vector_model": VECTOR_MODEL, **asdict(AnswerSettings()), "retries": RETRIES,
                "limits": asdict(limits), "visitor_limits_raised_for_this_run": RAISED, "browser": visited["browser"], "window": "1280 x 800",
            },
            "prices_per_million_usd": {MODEL: asdict(PRICES[MODEL]), VECTOR_MODEL: VECTOR_PRICE},
            "machine": {"system": platform.platform(), "processor": platform.machine(), "python": platform.python_version()},
            "app_files_sha256": files,
            "cost_usd": cost,
            "page_tests": tests,
            "metrics": metrics,
            "targets": {
                "complete_visits": metrics["complete_visits"] == len(QUESTIONS),
                "slowest_added_ms": bool(added) and metrics["slowest_added_ms"] <= MOST_ADDED_MS,
                "slowest_reaction_ms": metrics["slowest_reaction_ms"] <= MOST_REACTION_MS,
                "first_view_bytes": metrics["first_view_bytes"] <= MOST_BYTES,
                "accessibility_failures": tests["accessibility_failures"] == 0,
            },
            "entries": entries,
        }  # fmt: skip
        missing = problems(record)
        record["complete"] = not missing and not visited["stopped"]
        if key in json.dumps(record):
            raise FileProblem("the result would have held the key")
        save_new(record, path)
    except (FileProblem, SpendingLimit) as error:
        print(f"Stopped, and no result was saved: {error}", file=sys.stderr)
        return 1
    print(json.dumps({**metrics, "targets_met": record["targets"]}, indent=2))
    for entry in entries:
        if not entry["complete_visit"]:
            print(f"Question {entry['number']}: {entry.get('error') or '; '.join(entry['differences'])}", file=sys.stderr)
    if not record["complete"]:
        print(f"INCOMPLETE: {visited['stopped'] or 'missing ' + ', '.join(missing[:5])}", file=sys.stderr)
    print(f"Cost ${cost:.6f}. Saved to {path}")
    return 0 if record["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
