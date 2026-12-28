"""007 T9: the 10 visits, with the real page, backend and browser, and a made-up OpenAI on this computer."""

import json
import re
import shutil

import httpx
import pytest

from policylens.search.embeddings import ROOT
from scripts.answers.files import FileProblem
from scripts.ui import visit
from scripts.ui.visit import NEEDED, QUESTIONS, is_complete_visit, main, problems
from test_measure import COST, KEY, openai  # noqa: F401 (a fixture)
from test_stream import Reply, reply
from tests_api_samples import made_folder

needs_page_tools = pytest.mark.skipif(
    not (ROOT / "frontend/node_modules").exists(), reason="needs the page's tools: npm ci in frontend/"
)
TESTS = {"tests_passed": 1, "tests_skipped": 0, "slowest_reaction_ms": 20.0, "reactions_measured": 1,
         "first_view_bytes": 80_000, "accessibility_checks": 1, "accessibility_failures": 0}  # fmt: skip
TWO = reply(("A made-up rule.", [1, 2]), ("Another rule.", [2]))
PARTLY = reply(("A made-up rule.", [3]), missing="Who approves it.")
NOTHING = reply(missing="Whether giraffes are allowed.")
REPLIES = [TWO, TWO, PARTLY, TWO, TWO, TWO, TWO, NOTHING, NOTHING, NOTHING]


@pytest.fixture
def run(tmp_path, monkeypatch, openai):  # noqa: F811
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.setattr(visit, "git_state", lambda *_: {"git_commit": "abc1234def", "uncommitted_changes": False})
    folder, results = made_folder(tmp_path), tmp_path / "results"
    openai.replies = [Reply(one, size=40) for one in REPLIES]

    def go(**options):
        settings = {"data": folder, "results": results, "openai": openai.address, "page_tests": lambda: TESTS, **options}
        return main(["--reason", "a test"], **settings)

    go.saved = lambda: [json.loads(path.read_text()) for path in sorted(results.glob("*-visits.json"))]
    go.spending = lambda: json.loads((results / "spending.json").read_text())
    go.results = results
    return go


@needs_page_tools
def test_ten_visits_are_complete_and_can_be_traced(run, openai):  # noqa: F811
    assert run() == 0
    [record] = run.saved()
    entries = record["entries"]
    assert [(entry["kind"], entry["question"]) for entry in entries] == QUESTIONS
    assert (openai.vectors, openai.answers) == (10, 10)
    assert [entry["differences"] for entry in entries] == [[]] * 10
    assert [entry["outcome"] for entry in entries] == ["answered"] * 2 + ["partly answered"] + ["answered"] * 4 + ["not covered"] * 3
    assert [(entry["citations"], entry["citations_opened"]) for entry in entries] == [(3, 3)] * 2 + [(1, 1)] + [(3, 3)] * 4 + [(0, 0)] * 3
    for entry in entries:
        assert all(entry[name] is not None for name in NEEDED) and entry["complete_visit"] is True
        assert entry["milliseconds_added"] > 0 and entry["cost_usd"] == pytest.approx(COST)
    assert record["complete"] is True and record["stopped"] is None
    assert record["run"]["git_commit"] == "abc1234def" and record["run"]["date"]
    assert record["settings"]["browser"].startswith("Chromium ")
    assert record["metrics"] == {
        "complete_visits": 10, "slowest_added_ms": max(entry["milliseconds_added"] for entry in entries),
        "slowest_reaction_ms": 20.0, "first_view_bytes": 80_000,
    }  # fmt: skip
    assert len(list(run.results.glob("*-visits/*-answer.png"))) == 10
    assert len(list(run.results.glob("*-visits/*-source.png"))) == 7
    assert run.spending()["total_usd"] == pytest.approx(10 * COST) == pytest.approx(record["cost_usd"])
    for file in (*run.results.glob("*.json"), *run.results.glob("*/*")):
        assert KEY.encode() not in file.read_bytes()


@needs_page_tools
def test_a_failed_question_is_asked_once_more_and_both_are_reported(run, openai):  # noqa: F811
    refused = httpx.Response(401, json={"error": {"message": "no"}})
    good = Reply(TWO, size=40)
    openai.replies = [refused, good, refused, refused, good]
    assert run() == 0  # a missed target is a result, not a broken run
    [record] = run.saved()
    first, second, third = record["entries"][:3]
    assert (first["earlier_error"], first["outcome"], first["complete_visit"]) == ("failed", "answered", True)
    assert (second["earlier_error"], second["error"], second["complete_visit"]) == ("failed", "failed", False)
    assert "no answer" in second["error_shown"] and third["earlier_error"] is None
    assert openai.answers == 12
    assert record["metrics"]["complete_visits"] == 9 and record["targets"]["complete_visits"] is False
    assert record["cost_usd"] > 9 * COST + 3 * 0.002  # without a token count, the highest cost stays


@needs_page_tools
def test_the_spending_stop_keeps_what_was_paid_for(run, openai):  # noqa: F811
    assert run(spending_limit=0.01) == 1
    [record] = run.saved()
    assert record["complete"] is False and "would pass the limit" in record["stopped"]
    assert 0 < len(record["entries"]) == openai.answers < 10
    assert run.spending()["total_usd"] <= 0.01


@needs_page_tools
def test_a_page_that_changes_the_answer_is_noticed(run, openai, monkeypatch, tmp_path):  # noqa: F811
    """The real check, with a page that has been changed on purpose."""
    real = visit.FRONTEND
    copy = tmp_path / "frontend"
    skipped = shutil.ignore_patterns("node_modules", "build", "dist", "test-results", "playwright-report")
    shutil.copytree(real, copy, ignore=skipped)
    (copy / "node_modules").symlink_to(real / "node_modules")
    answer, retrieval = copy / "src/views/Answer.tsx", copy / "src/views/Retrieval.tsx"
    for file, old, new in [(answer, "{claim.text}", "{claim.text.toUpperCase()}"), (retrieval, "toFixed(3)", "toFixed(2)")]:
        assert old in file.read_text()
        file.write_text(file.read_text().replace(old, new))
    monkeypatch.setattr(visit, "FRONTEND", copy)
    assert run() == 0
    [record] = run.saved()
    assert record["metrics"]["complete_visits"] == 0
    assert record["entries"][0]["differences"] == ["the claims", "the table of sections"]
    assert record["entries"][9]["differences"] == ["the table of sections"]


def test_failing_page_tests_stop_it_before_any_cost(run, openai, capsys):  # noqa: F811
    def failing():
        raise FileProblem("2 browser tests failed")

    assert run(page_tests=failing) == 1
    assert "2 browser tests failed" in capsys.readouterr().err
    assert openai.calls == 0 and not run.results.exists()


@pytest.mark.parametrize("why", ["uncommitted", "no key", "another address"])
def test_it_refuses_before_any_call(run, openai, monkeypatch, capsys, why):  # noqa: F811
    if why == "uncommitted":
        monkeypatch.setattr(visit, "git_state", lambda *_: {"git_commit": "abc", "uncommitted_changes": True})
    elif why == "no key":
        monkeypatch.delenv("OPENAI_API_KEY")
    else:
        monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:1")
    assert run() == 1
    assert openai.calls == 0 and not run.results.exists()
    assert "Stopped" in capsys.readouterr().err


def test_a_change_to_the_page_counts_as_uncommitted(run, monkeypatch):
    asked = []
    monkeypatch.setattr(visit, "git_state", lambda _, paths: asked.append(paths) or {"git_commit": "a", "uncommitted_changes": True})
    assert run() == 1
    assert {"frontend", "policylens", "scripts", "data"} <= set(asked[0])


def test_only_the_backend_gets_the_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    assert KEY not in visit.without_key().values() and "PATH" in visit.without_key()


def test_a_missing_field_or_entry_is_found():
    good = {name: 1 for name in NEEDED} | {"differences": [], "complete_visit": True}
    entries = [{"number": n, "question": question, **good} for n, (_, question) in enumerate(QUESTIONS, start=1)]
    record = {"run": {"a": 1}, "settings": {"b": 1}, "machine": {"c": 1}, "page_tests": {"d": 0}, "entries": entries}
    assert problems(record) == []
    assert problems({**record, "entries": entries[:9]}) == ["an entry for every question"]
    assert problems({**record, "run": {"a": ""}}) == ["run.a"]
    for name in (*NEEDED, "complete_visit"):
        assert problems({**record, "entries": [{**entries[0], name: None}, *entries[1:]]}) == [f"question 1: {name}"]


def test_a_visit_is_complete_only_if_everything_matched_and_opened():
    good = {"differences": [], "citations": 2, "citations_opened": 2}
    assert is_complete_visit(good)
    for change in ({"differences": ["the claims"]}, {"citations_opened": 1}, {"error": "failed"}):
        assert not is_complete_visit({**good, **change})


def test_the_ten_questions_are_new_and_of_the_right_kinds():
    kinds = [kind for kind, _ in QUESTIONS]
    assert kinds == ["example"] * 4 + ["table or old policy"] * 3 + ["not covered"] * 3
    page = (ROOT / "frontend/src/words.ts").read_text(encoding="utf-8")
    shown = re.findall(r'"(.+)"', page.split("EXAMPLES = [")[1].split("]")[0])
    assert [question for kind, question in QUESTIONS if kind == "example"] == shown

    simple = lambda text: " ".join(re.findall(r"[a-z0-9]+", text.lower()))  # noqa: E731
    known = set()
    for name in ("eval/questions.jsonl", "eval/complete/questions.jsonl"):
        known |= {simple(json.loads(line)["question"]) for line in (ROOT / name).read_text(encoding="utf-8").splitlines()}
    assert len(known) == 230
    assert not known & {simple(question) for _, question in QUESTIONS}
