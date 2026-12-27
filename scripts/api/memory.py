"""How much memory will the backend need? A first test, before the API is built (006 R1).

Usage: uv run python -m scripts.api.memory --reason "..."

Free. It starts a bare web server in its own process, with the pipeline and the Set 1
index loaded, and sends it 20 questions, 3 at a time. The OpenAI libraries do their
normal work, but a made-up OpenAI inside the server replies, so nothing leaves the
laptop. Exits with 1 if the peak is over the limit. The result is saved either way.
"""

import argparse
import base64
import json
import os
import platform
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import httpx
import numpy as np

from policylens.answers.model import PRICES
from policylens.answers.settings import MODEL, AnswerSettings
from policylens.api.package import MANIFEST, PackageProblem
from policylens.api.settings import Settings, read_settings
from policylens.ingestion.report import git_state
from policylens.search.embeddings import KEY_NAME, ROOT
from scripts.answers.files import TRACKED, FileProblem, save_new
from scripts.testset.questions import QUESTIONS, load

RESULTS = ROOT / "eval/results/006-api"
LIMIT_MB = 450
QUESTION_COUNT = 20
AT_ONCE = 3
START_SECONDS = 60
MADE_UP_KEY = "made-up"
LIBRARIES = ("fastapi", "uvicorn", "langchain-openai", "openai", "qdrant-edge-py", "numpy")


def made_up_openai(request: httpx.Request) -> httpx.Response:
    """Stands in for OpenAI: a vector for a question, or an answer with 6 long claims."""
    if request.url.path.endswith("/embeddings"):
        asked = json.loads(request.content)
        seed = sum(str(asked["input"]).encode("utf-8"))
        vector = np.random.default_rng(seed).normal(size=1536).astype(np.float32)
        shown = base64.b64encode(vector.tobytes()).decode() if asked.get("encoding_format") == "base64" else vector.tolist()
        data = [{"object": "embedding", "index": 0, "embedding": shown}]
        usage = {"prompt_tokens": 10, "total_tokens": 10}
        return httpx.Response(200, json={"object": "list", "model": asked["model"], "data": data, "usage": usage})
    claims = [{"text": f"Made-up claim {n}. " + "It says something about a policy. " * 5, "sections": [n]} for n in range(1, 7)]
    text = json.dumps({"claims": claims, "missing": None})
    content = [{"type": "output_text", "text": text, "annotations": []}]
    message = {"type": "message", "id": "m", "role": "assistant", "status": "completed", "content": content}
    usage = {
        "input_tokens": 2000, "input_tokens_details": {"cached_tokens": 0},
        "output_tokens": 400, "output_tokens_details": {"reasoning_tokens": 100}, "total_tokens": 2400,
    }  # fmt: skip
    return httpx.Response(200, json={
        "id": "r", "object": "response", "created_at": 1, "status": "completed", "model": "made-up", "output": [message],
        "usage": usage, "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
    })  # fmt: skip


class NothingSpent:
    """The replies are made up, so there is no cost to record."""

    def reserve(self, highest: float) -> None: ...

    def settle(self, reserved: float, actual: float | None) -> None: ...


def serve(settings: Settings) -> None:
    """The bare server. Only this process is measured."""
    import uvicorn
    from fastapi import FastAPI
    from langchain_openai import OpenAIEmbeddings

    from policylens.answers.answer import ModelReply, answer_chain
    from policylens.answers.model import openai_call, paid_ask
    from policylens.api.package import SET, load as load_app
    from policylens.search.embeddings import MODEL as VECTOR_MODEL

    if settings.openai_key != MADE_UP_KEY:
        raise SystemExit("this test never runs with a real key")
    data = load_app(settings.data)
    client = httpx.Client(transport=httpx.MockTransport(made_up_openai))
    embeddings = OpenAIEmbeddings(
        model=VECTOR_MODEL, api_key=settings.openai_key, http_client=client, check_embedding_ctx_length=False
    )
    data.search.vector_of = lambda text: np.asarray(embeddings.embed_query(text), dtype=np.float32)
    lock = threading.Lock()

    def search(number: int, question: str, k: int):
        with lock:
            return data.search.vector_search(number, question, k)

    answers = AnswerSettings()
    ask = paid_ask(openai_call(ModelReply, answers.reasoning, http_client=client), NothingSpent(), ModelReply)
    chain = answer_chain(search, data.chunks_by_id, ask, answers)
    app = FastAPI()

    @app.get("/ready")
    def ready() -> dict:
        return {"chunks": len(data.chunks)}

    @app.post("/ask")
    def answer(body: dict) -> dict:
        return chain.invoke({"set": SET, "question": body["question"]}).as_dict()

    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning", access_log=False)


def free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


def stop_and_measure(server: subprocess.Popen) -> float:
    """The most memory the process ever held, in MB of 1,048,576 bytes, as the system counted it."""
    server.terminate()
    _, status, used = os.wait4(server.pid, 0)
    server.returncode = os.waitstatus_to_exitcode(status)
    return round(used.ru_maxrss / (2**20 if sys.platform == "darwin" else 2**10), 1)


def ask_all(questions: list[str], data: Path) -> dict:
    """Start the server, ask, stop it, and return what was measured."""
    port = free_port()
    environment = {
        **os.environ, KEY_NAME: MADE_UP_KEY, "POLICYLENS_DATA": str(data), "POLICYLENS_HOST": "127.0.0.1", "PORT": str(port),
    }  # fmt: skip
    server = subprocess.Popen([sys.executable, "-m", "scripts.api.memory", "--serve"], cwd=ROOT, env=environment)
    peak = None
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False) as client:
            started = time.monotonic()
            while True:
                if server.poll() is not None:
                    raise FileProblem("the server stopped before it was ready")
                try:
                    chunks = client.get("/ready").raise_for_status().json()["chunks"]
                    break
                except httpx.TransportError:
                    if time.monotonic() - started > START_SECONDS:
                        raise FileProblem(f"the server wasn't ready after {START_SECONDS} seconds") from None
                    time.sleep(0.1)

            def one(question: str) -> dict:
                return client.post("/ask", json={"question": question}).raise_for_status().json()

            with ThreadPoolExecutor(AT_ONCE) as pool:
                answers = list(pool.map(one, questions))
        peak = stop_and_measure(server)
    except httpx.HTTPError as error:
        raise FileProblem(f"a question failed ({type(error).__name__})") from None
    finally:
        if peak is None and server.poll() is None:
            server.kill()
            server.wait()
    if any(len(answer["sections_used"]) != AnswerSettings().sections or not answer["claims"] for answer in answers):
        raise FileProblem("an answer is incomplete, so this isn't a fair test")
    return {"chunks": chunks, "answered": len(answers), "peak_mb": peak}


def main(
    arguments: list[str] | None = None,
    measure: Callable[[list[str], Path], dict] = ask_all,
    questions_file: Path = QUESTIONS,
    data: Path | None = None,
    results: Path = RESULTS,
    repository: Path = ROOT,
) -> int:
    parser = argparse.ArgumentParser(description="Measure the memory of a bare backend. Free.")
    parser.add_argument("--reason", help="why this run is needed")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args(arguments)
    if options.serve:
        serve(read_settings())
        return 0
    if not (options.reason or "").strip():
        parser.error("a reason is needed")
    git = git_state(repository, TRACKED)
    if git["uncommitted_changes"] is not False:
        print("Stopped: there are uncommitted changes. Commit them first, so the result can be traced", file=sys.stderr)
        return 1
    data, now = data or read_settings().data, datetime.now().astimezone()
    # Tuning questions, used only as realistic text. The replies are made up, so nothing is scored.
    questions = [q["question"] for q in load(questions_file) if q["set"] == 1 and q["part"] == "tuning"][:QUESTION_COUNT]
    try:
        if len(questions) != QUESTION_COUNT:
            raise FileProblem(f"{QUESTION_COUNT} questions are needed, and {len(questions)} were found")
        try:
            files = json.loads((data / MANIFEST).read_text(encoding="utf-8"))["files"]
        except (OSError, ValueError, KeyError):
            raise PackageProblem("the app folder is missing. Run `uv run python -m policylens.api.package`") from None
        measured = measure(questions, data)
        record = {
            "run": {"date": now.isoformat(timespec="seconds"), **git, "reason": options.reason},
            "what": "bare web server with the pipeline and the Set 1 index, on the laptop, with made-up OpenAI replies",
            "settings": {"model": MODEL, **asdict(AnswerSettings()), "questions_at_once": AT_ONCE},
            "prices_per_million_usd": asdict(PRICES[MODEL]),
            "cost_usd": 0.0,
            "machine": {"system": platform.platform(), "processor": platform.machine(), "python": platform.python_version()},
            "libraries": {name: version(name) for name in LIBRARIES},
            "app_files_sha256": files,
            "limit_mb": LIMIT_MB,
            **measured,
            "within_limit": measured["peak_mb"] <= LIMIT_MB,
        }
        path = save_new(record, results / f"{now:%Y-%m-%d-%H%M%S}-{git['git_commit'][:7]}-memory.json")
    except (FileProblem, PackageProblem) as error:
        print(f"Stopped, and no result was saved: {error}", file=sys.stderr)
        return 1
    print(f"Peak memory: {record['peak_mb']} MB, and the limit is {LIMIT_MB} MB. Saved to {path}")
    return 0 if record["within_limit"] else 1


if __name__ == "__main__":
    sys.exit(main())
