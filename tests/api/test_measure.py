"""006 T8: the measuring script, with the real backend and a made-up OpenAI, both on this computer."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from scripts.api import measure
from scripts.api.measure import main, percentile_95, problems, summarize
from test_app import FakeOpenAI
from test_stream import Reply, reply
from tests_api_samples import made_folder

KEY = "sk-made-up-1234567890"
QUESTIONS = [
    {"id": f"S1-{n:03}", "set": 1, "part": "final" if n > 35 else "tuning", "question": f"Is giraffe {n} allowed?"}
    for n in range(1, 121)
]
COST = 0.0002 + 7 * 0.02 / 1_000_000


@pytest.fixture
def openai():
    """A made-up OpenAI with its own local address, because the backend runs in another process."""
    fake = FakeOpenAI()
    fake.replies = [Reply(reply(("A secret giraffe rule.", [1]), ("Another rule.", [2])), size=40)]

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["content-length"]))
            answer = fake(httpx.Request("POST", f"http://127.0.0.1{self.path}", content=body))
            content = b"".join(answer.stream) if not isinstance(answer.stream, httpx.ByteStream) else answer.content
            self.send_response(answer.status_code)
            self.send_header("content-type", answer.headers["content-type"])
            self.send_header("content-length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_): ...

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fake.address = f"http://127.0.0.1:{server.server_port}/v1"
    yield fake
    server.shutdown()


@pytest.fixture
def run(tmp_path, monkeypatch, openai):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.setattr(measure, "git_state", lambda *_: {"git_commit": "abc1234def", "uncommitted_changes": False})
    folder, file, results = made_folder(tmp_path), tmp_path / "questions.jsonl", tmp_path / "results"
    file.write_text("".join(json.dumps(question) + "\n" for question in QUESTIONS))

    def go(**options):
        settings = {"questions_file": file, "data": folder, "results": results, "openai": openai.address, **options}
        return main(["--reason", "a test"], **settings)

    go.saved = lambda: [json.loads(path.read_text()) for path in sorted(results.glob("*-laptop.json"))]
    go.spending = lambda: json.loads((results / "spending.json").read_text())
    go.results = results
    return go


def test_a_full_run_has_120_entries_and_can_be_traced(run, openai):
    assert run() == 0
    [record] = run.saved()
    entries = record["entries"]
    assert [entry["id"] for entry in entries] == [question["id"] for question in QUESTIONS]
    assert (openai.vectors, openai.answers) == (120, 120)
    for entry in entries:
        assert (entry["outcome"], entry["claims"], entry["discards"], entry["attempts"]) == ("answered", 2, 0, 1)
        assert 0 <= entry["seconds_to_first_claim"] <= entry["seconds_to_finish"]
        assert (entry["input_tokens"], entry["output_tokens"]) == (1000, 200)
        assert entry["cost_usd"] == pytest.approx(COST)
    assert record["complete"] is True and record["stopped"] is None
    assert record["what"].startswith("LAPTOP RESULT")
    assert record["run"]["git_commit"] == "abc1234def" and record["run"]["reason"] == "a test"
    assert record["settings"]["visitor_limits_raised_for_this_run"]["POLICYLENS_VISITOR_PER_DAY"] == "1000"
    assert record["settings"]["limits"]["per_day"] == 30 and record["settings"]["instructions"]
    assert record["prices_per_million_usd"]["text-embedding-3-small"] == 0.02
    assert {"chunks.jsonl", "vectors.npz"} < set(record["app_files_sha256"])
    assert any(name.startswith("index/") for name in record["app_files_sha256"])
    assert 50 < record["peak_mb"] < 2000
    assert record["summary"]["cost_per_1000_usd"] == pytest.approx(1000 * COST, abs=1e-4)
    assert record["targets"]["failures_met"] is True

    # It holds no answer, question, score or key.
    text = json.dumps({**record, "settings": None})
    assert not [word for word in ("giraffe", "Another rule", KEY, "correct", "faithful", "score\"") if word in text]
    assert KEY not in (run.results / "spending.json").read_text()

    spending = run.spending()
    assert spending["total_usd"] == pytest.approx(120 * COST) == pytest.approx(record["cost_usd"])
    assert [(one["name"], one["calls"]) for one in spending["runs"]] == [("006 measure", 120)]


def test_failures_are_counted_and_keep_the_highest_cost(run, openai, monkeypatch):
    refused = httpx.Response(401, json={"error": {"message": "no"}})
    openai.replies = [openai.replies[0], refused, openai.replies[0], refused, openai.replies[0]]
    assert run() == 0  # a missed target is a result, not a broken run
    [record] = run.saved()
    assert [entry["id"] for entry in record["entries"] if entry.get("error") == "failed"] == ["S1-002", "S1-004"]
    assert (record["summary"]["answered"], record["summary"]["failed"]) == (118, 2)
    assert record["targets"]["failures_met"] is False
    assert record["cost_usd"] > 118 * COST + 2 * 3 * 0.002


def test_the_spending_limit_stops_it_and_keeps_what_was_paid_for(run, openai):
    assert run(spending_limit=0.01) == 1
    [record] = run.saved()
    assert record["complete"] is False and "would pass the limit" in record["stopped"]
    assert 0 < len(record["entries"]) == openai.answers < 120
    assert run.spending()["total_usd"] <= 0.01


def test_an_app_that_is_not_ready_costs_nothing(run, openai, tmp_path, capsys):
    folder = made_folder((tmp_path / "bad", (tmp_path / "bad").mkdir())[0])
    (folder / "vectors.npz").write_bytes(b"damaged")
    assert run(data=folder) == 1
    assert "isn't ready" in capsys.readouterr().err
    assert run.saved() == [] and openai.calls == 0


@pytest.mark.parametrize("why", ["uncommitted", "no key", "another address"])
def test_it_refuses_before_any_call(run, openai, monkeypatch, capsys, why):
    if why == "uncommitted":
        monkeypatch.setattr(measure, "git_state", lambda *_: {"git_commit": "abc", "uncommitted_changes": True})
    elif why == "no key":
        monkeypatch.delenv("OPENAI_API_KEY")
    else:
        monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:1")
    assert run() == 1
    assert openai.calls == 0 and not run.results.exists()
    assert "Stopped" in capsys.readouterr().err


def entry(finish, first=1.0, cost=0.001, attempts=1):
    return {"id": "x", "seconds_to_finish": finish, "seconds_to_first_claim": first, "cost_usd": cost, "attempts": attempts}


def test_the_summary_matches_an_example_worked_out_by_hand():
    entries = [entry(float(n), n / 2, 0.001 * n) for n in range(1, 21)]  # 1 to 20 seconds
    entries += [{"id": "y", "error": "failed", "seconds_to_finish": 30.0}, entry(3.0, None, 0.0, 2)]
    assert summarize(entries) == {
        "asked": 22, "answered": 21, "failed": 1, "needed_another_try": 1,
        "seconds_to_finish": {"median": 10.0, "p95": 19.0},
        "seconds_to_first_claim": {"median": 5.25, "p95": 9.5},
        "answers_with_a_claim": 20, "cost_per_1000_usd": 10.0,
    }  # fmt: skip
    assert percentile_95(list(range(1, 121))) == 114


def test_a_missing_field_or_entry_is_found():
    good = {"id": "x", "outcome": "answered", "claims": 1, "seconds_to_first_claim": 1.0, "seconds_to_finish": 2.0,
            "input_tokens": 1, "output_tokens": 1, "cost_usd": 0.1, "attempts": 1, "model": "m"}  # fmt: skip
    record = {"run": {"a": 1}, "settings": {"b": 1}, "machine": {"c": 1}, "peak_mb": 1.0, "entries": [good]}
    assert problems(record, ["x"]) == []
    assert problems(record, ["x", "y"])
    assert problems({**record, "peak_mb": None}, ["x"]) == ["peak memory"]
    assert problems({**record, "run": {"a": ""}}, ["x"]) == ["run.a"]
    for name in ("outcome", "input_tokens", "cost_usd", "seconds_to_finish", "seconds_to_first_claim"):
        assert problems({**record, "entries": [{**good, name: None}]}, ["x"]) == ["x"]
