"""003 T5: the run command and result file, with a made-up search.

The questions are the real ones. The chunks are made up from their correct
sections, so no chunk files, key or network are needed, and no real score is made.
"""

import json
import subprocess

import pytest

from policylens.ingestion.report import git_state
from policylens.search.embeddings import EmbeddingError
from scripts.eval import results as results_module
from scripts.eval.inputs import load_inputs
from scripts.eval.results import ResultError, check_record
from scripts.eval.run import TRACKED, Search, baseline_settings, main
from scripts.eval.score import averages
from scripts.testset.checks import section_key
from scripts.testset.questions import QUESTIONS, load

MARKER = "MARKER-policy-text-that-must-not-be-saved"
FAKE_KEY = "sk-proj-MADEUP1234567890abcdefWXYZ"


def write_lines(path, rows):
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


@pytest.fixture
def setup(tmp_path):
    """Chunk files with one chunk for each correct section, and a clean git repository."""
    questions = load(QUESTIONS)
    files = {}
    for number in (1, 2):
        keys = sorted({section_key(s) for q in questions if q["set"] == number for s in q["sections"]})
        files[number] = tmp_path / f"set{number}.jsonl"
        write_lines(
            files[number],
            [
                {
                    "chunk_id": f"set{number}-chunk{n}",
                    "doc_id": doc_id,
                    "chapter": chapter,
                    "section": section,
                    "status": "current",
                    "title": MARKER,
                    "heading": MARKER,
                    "text": f"{MARKER} {n}",
                }
                for n, (doc_id, chapter, section) in enumerate(keys)
            ],
        )
    repository = tmp_path / "repo"
    (repository / "scripts").mkdir(parents=True)
    (repository / "scripts/code.py").write_text("one = 1\n")
    git(repository, "init", "-q")
    git(repository, "add", ".")
    git(repository, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "first")
    questions_file = tmp_path / "questions.jsonl"
    write_lines(questions_file, questions)
    return {
        "questions_file": questions_file,
        "chunk_files": files,
        "results": tmp_path / "results",
        "repository": repository,
    }


def git(folder, *arguments):
    subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True)


def made_up(change=lambda results, number, question: results, exact=True):
    """A search that puts chunks in a fixed but mixed order for each question."""

    def prepare(inputs):
        def search(number, question):
            ids = [chunk["chunk_id"] for chunk in inputs.chunks_by_set[number]]
            start = len(question) % len(ids)
            ordered = (ids[start:] + ids[:start])[:10]
            return change([(chunk_id, 0.9 - n / 100) for n, chunk_id in enumerate(ordered)], number, question)

        return Search(
            "made-up",
            {"kind": "made up"},
            search,
            search if exact else None,
            "abc",
            {"paid_in_this_run": 0},
            {"name": "made up", "version": "1"},
        )

    return {"made-up": prepare}


def run(setup, *extra, searches=None, reason="a test"):
    return main(["made-up", "--reason", reason, *extra], searches=searches or made_up(), **setup)


def saved(setup):
    return sorted((setup["results"] / "made-up").glob("*.json")) if setup["results"].exists() else []


def record_of(setup):
    return json.loads(saved(setup)[0].read_text())


# A whole run


def test_file_has_every_field_and_the_right_counts(setup):
    assert run(setup) == 0
    record = record_of(setup)
    assert list(record) == ["run", "settings", "database", "inputs", "tokens", "scores", "exact_check", "questions"]
    assert set(record["run"]) == {"date", "git_commit", "uncommitted_changes", "search", "reason"}
    assert record["run"]["uncommitted_changes"] is False
    assert len(record["run"]["git_commit"]) == 40
    assert set(record["inputs"]) == {
        "test_set_version",
        "questions_sha256",
        "chunks_set1_sha256",
        "chunks_set2_sha256",
        "vectors_sha256",
    }
    assert all(value not in (None, "") for part in ("run", "settings", "database", "inputs", "tokens") for value in record[part].values())
    assert len(record["questions"]) == 150
    assert {name: group["questions"] for name, group in record["scores"].items()} == {
        "set1_final": 72,
        "set1_tuning": 30,
        "set2": 25,
    }
    assert sum(not line["scored"] for line in record["questions"]) == 23
    assert record["exact_check"]["scores_match"] is True


def test_question_lines_have_only_the_planned_fields(setup):
    run(setup)
    for line in record_of(setup)["questions"]:
        assert set(line) == {"id", "scored", "results", "first_hit", "hit_at_5", "all_found_at_5"}
        assert len(line["results"]) == 10


def test_scores_can_be_worked_out_again_from_the_lines(setup):
    run(setup)
    record = record_of(setup)
    parts = {q["id"]: (q["set"], q["part"]) for q in load(QUESTIONS)}
    for name, group in {"set1_final": (1, "final"), "set1_tuning": (1, "tuning"), "set2": (2, "final")}.items():
        lines = [line for line in record["questions"] if line["scored"] and parts[line["id"]] == group]
        assert averages(lines).items() <= record["scores"][name].items()
    assert any(0 < group["recall_at_5"] < 1 for group in record["scores"].values())


def test_a_record_that_does_not_add_up_is_refused(setup):
    run(setup)
    record = record_of(setup)
    record["scores"]["set2"]["recall_at_5"] = 0.99
    with pytest.raises(ResultError, match="set2 recall_at_5"):
        check_record(record, load(QUESTIONS))


def test_a_second_run_leaves_the_first_file_unchanged(setup, monkeypatch):
    class OneMoment(results_module.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 23, 12, 0, 0)

    monkeypatch.setattr("scripts.eval.run.datetime", OneMoment)
    run(setup, reason="first")
    before = saved(setup)[0].read_bytes()
    first = saved(setup)[0]
    run(setup, reason="second")
    assert len(saved(setup)) == 2
    assert first.read_bytes() == before


# Settings (R4, R16)


def test_baseline_settings_equal_the_plan():
    assert baseline_settings() == {
        "embedding_model": "text-embedding-3-small",
        "embedding_dimensions": 1536,
        "chunk_text_embedded": "title, heading unless unknown, blank line, chunk text",
        "question_text_embedded": "as written",
        "closeness": "cosine similarity",
        "database": "Chroma",
        "ef_search": 1000,
        "ef_construction": 1000,
        "results_per_question": 10,
        "recall_top": 5,
        "mrr_top": 10,
        "score_decimals": 5,
        "equal_scores": "chunk ID order",
        "keyword_search": False,
        "reranking": False,
        "question_rewriting": False,
        "status_filter": False,
    }


# Nothing private is saved (R14, R19)


def test_no_document_text_or_key_is_saved_or_shown(setup, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    run(setup)
    shown = capsys.readouterr()
    for text in (saved(setup)[0].read_text(), shown.out, shown.err):
        assert MARKER not in text
        assert FAKE_KEY not in text


# Problems that stop the run and save nothing (R20)


def stops(setup, capsys, message, **options):
    assert run(setup, **options) == 1
    assert message in capsys.readouterr().err
    assert saved(setup) == []


def test_missing_chunk_file(setup, capsys):
    setup["chunk_files"][2].unlink()
    stops(setup, capsys, "set2.jsonl is missing")


def test_mixed_versions(setup, capsys):
    questions = load(setup["questions_file"])
    questions[3]["version"] = "1.1"
    write_lines(setup["questions_file"], questions)
    stops(setup, capsys, "mixes test set versions 1.0, 1.1")


def test_section_that_matches_no_chunk(setup, capsys):
    questions = load(setup["questions_file"])
    questions[0]["sections"][0]["section"] = "99"
    write_lines(setup["questions_file"], questions)
    stops(setup, capsys, f"{questions[0]['id']} (HR-03 | none | 99)")


def test_result_from_the_other_set(setup, capsys):
    def swap(results, number, question):
        return [("set1-chunk0", 0.9)] if number == 2 else results

    stops(setup, capsys, "isn't a chunk in Set 2", searches=made_up(swap))


def test_same_chunk_twice(setup, capsys):
    stops(setup, capsys, "same chunk twice", searches=made_up(lambda results, *_: results[:1] * 2))


def test_embedding_problem(setup, capsys):
    def prepare(inputs):
        raise EmbeddingError("OPENAI_API_KEY isn't set")

    stops(setup, capsys, "Stopped: OPENAI_API_KEY isn't set", searches={"made-up": prepare})


def test_exact_calculation_that_differs_is_saved_and_fails(setup, capsys):
    def prepare(inputs):
        search = made_up()["made-up"](inputs)
        return Search("made-up", {}, lambda n, q: search.search(n, q)[::-1], search.search)

    assert run(setup, searches={"made-up": prepare}) == 1
    check = record_of(setup)["exact_check"]
    assert check["scores_match"] is False
    assert len(check["different_top_5"]) == 150
    assert "FAILED" in capsys.readouterr().err


def test_a_search_with_no_exact_version_can_be_scored(setup):
    assert run(setup, searches=made_up(exact=False)) == 0
    assert record_of(setup)["exact_check"] is None


# Reason and commit (R15, R16)


@pytest.mark.parametrize("arguments", [["made-up"], ["made-up", "--reason", " "]])
def test_a_reason_is_required(setup, capsys, arguments):
    with pytest.raises(SystemExit) as stopped:
        main(arguments, searches=made_up(), **setup)
    assert stopped.value.code != 0
    assert "--reason" in capsys.readouterr().err
    assert saved(setup) == []


@pytest.mark.parametrize("name", ["code.py", "new.py"])
def test_uncommitted_change_in_scripts_stops_unless_allowed(setup, capsys, name):
    (setup["repository"] / "scripts" / name).write_text("two = 2\n")
    stops(setup, capsys, "uncommitted changes")
    assert run(setup, "--allow-uncommitted") == 0
    assert record_of(setup)["run"]["uncommitted_changes"] is True


def test_code_outside_git_stops(setup, capsys, tmp_path):
    setup["repository"] = tmp_path / "nowhere"
    stops(setup, capsys, "uncommitted changes")


def test_git_state_still_ignores_scripts_for_earlier_reports(setup):
    (setup["repository"] / "scripts/code.py").write_text("two = 2\n")
    assert git_state(setup["repository"])["uncommitted_changes"] is False
    assert git_state(setup["repository"], TRACKED)["uncommitted_changes"] is True


def test_inputs_give_the_version_and_checksums(setup):
    inputs = load_inputs(setup["questions_file"], setup["chunk_files"])
    assert inputs.version == "1.0"
    assert all(len(value) == 64 for value in inputs.checksums.values())
