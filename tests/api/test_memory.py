"""006 T1: the first memory test. The replies are made up, so it is free."""

import json

import pytest

from scripts.api import memory
from scripts.api.memory import LIMIT_MB, QUESTION_COUNT, ask_all, main
from tests_api_samples import made_folder

GIT = {"git_commit": "abc1234def", "uncommitted_changes": False}


@pytest.fixture
def run(tmp_path, monkeypatch):
    folder = made_folder(tmp_path)
    monkeypatch.setattr(memory, "git_state", lambda *_: GIT)

    def go(peak=200.0, reason="first test"):
        measure = lambda questions, data: {"chunks": 12, "answered": len(questions), "peak_mb": peak}  # noqa: E731
        return main(["--reason", reason], measure=measure, data=folder, results=tmp_path / "results")

    go.saved = lambda: [json.loads(path.read_text()) for path in (tmp_path / "results").glob("*-memory.json")]
    return go


def test_a_real_server_answers_20_questions_and_is_measured(tmp_path):
    measured = ask_all([f"What is rule {n}?" for n in range(QUESTION_COUNT)], made_folder(tmp_path))
    assert (measured["chunks"], measured["answered"]) == (12, QUESTION_COUNT)
    assert 50 < measured["peak_mb"] < 2000


def test_a_server_that_cannot_start_is_an_error(tmp_path):
    with pytest.raises(memory.FileProblem, match="before it was ready"):
        ask_all(["What is rule 1?"], tmp_path / "nothing here")


def test_the_result_can_be_traced(run):
    assert run() == 0
    [record] = run.saved()
    assert record["run"]["git_commit"] == GIT["git_commit"]
    assert record["run"]["reason"] == "first test"
    assert "on the laptop" in record["what"]
    assert record["cost_usd"] == 0
    assert record["prices_per_million_usd"]["input"] == 0.10
    assert record["settings"]["sections"] == 8
    assert {"chunks.jsonl", "vectors.npz"} < set(record["app_files_sha256"])
    assert record["answered"] == QUESTION_COUNT
    assert not [key for key, value in record.items() if value in ("", None, {})]


@pytest.mark.parametrize("peak, code", [(LIMIT_MB, 0), (LIMIT_MB + 0.1, 1)])
def test_a_peak_over_the_limit_fails_but_is_still_saved(run, peak, code):
    assert run(peak) == code
    [record] = run.saved()
    assert (record["peak_mb"], record["within_limit"]) == (peak, code == 0)


def test_uncommitted_code_is_refused(run, monkeypatch, capsys):
    monkeypatch.setattr(memory, "git_state", lambda *_: {**GIT, "uncommitted_changes": True})
    assert run() == 1
    assert "Commit them first" in capsys.readouterr().err
    assert run.saved() == []


def test_a_missing_app_folder_says_what_to_run(run, tmp_path, monkeypatch, capsys):
    assert main(["--reason", "x"], measure=None, data=tmp_path / "none", results=tmp_path / "results") == 1
    assert "policylens.api.package" in capsys.readouterr().err


def test_the_server_never_runs_with_a_real_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-looks-real")
    with pytest.raises(SystemExit, match="real key"):
        main(["--serve"])
