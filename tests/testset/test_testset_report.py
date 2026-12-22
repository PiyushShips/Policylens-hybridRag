"""T1: the check command, its report, the real questions file and R17 (no paid service)."""

import ast
import json
import sys
from pathlib import Path

import pytest

from testset_samples import chunks, one_of_each_type, question, section
from scripts.testset.check import main
from scripts.testset.checks import CHUNK_FILES, check_sections, load_chunks
from scripts.testset.questions import QUESTIONS, load, validate

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts/testset"


def write_files(tmp_path, questions):
    questions_file = tmp_path / "questions.jsonl"
    questions_file.write_text("".join(json.dumps(q) + "\n" for q in questions))
    chunk_files = {}
    for number, items in chunks().items():
        chunk_files[number] = tmp_path / f"set{number}.jsonl"
        chunk_files[number].write_text("".join(json.dumps(c) + "\n" for c in items))
    return questions_file, chunk_files


REVIEW_HEADER = "question_id,reviewed_by,date,action,note,pdf_page,evidence,search_terms,cleared_chunks,rejected_alternatives\n"


def run(tmp_path, questions, review_rows=("S2-002,user,2026-12-22,kept,,,,car park*,,",)):
    questions_file, chunk_files = write_files(tmp_path, questions)
    report_file = tmp_path / "report.json"
    review = tmp_path / "hand-review.csv"
    review.write_text(REVIEW_HEADER + "".join(row + "\n" for row in review_rows))
    code = main(questions_file, chunk_files, report_file, review)
    return code, json.loads(report_file.read_text()) if report_file.exists() else None


def test_valid_questions_pass_and_report_is_saved(tmp_path):
    code, report = run(tmp_path, one_of_each_type())
    assert code == 0
    assert report["counts"] == {"questions": 9, "set1": 7, "set2": 2}
    assert report["checks"]["format"] == {"passed": True, "errors": []}
    for name in ("R6_sections_exist", "R9_not_covered", "R11_no_copied_wording", "R12_distinct"):
        assert report["checks"][name]["passed"], name
    assert report["metrics"]["copied_wording"] == {"value": 0, "target": 0, "met": True}
    assert report["metrics"]["correct_sections_found"] == {"value": 1.0, "target": 1.0, "met": True}
    assert {"run_date", "git_commit", "versions", "files"} <= set(report)
    assert set(report["files"]) == {"questions_sha256", "chunks_set1_sha256", "chunks_set2_sha256"}


def test_missing_section_fails_the_run(tmp_path, capsys):
    bad = one_of_each_type() + [question("S2-003", "fact", set=2, sections=[section("gsa-telework", "4")])]
    code, report = run(tmp_path, bad)
    assert code == 1
    assert not report["checks"]["R6_sections_exist"]["passed"]
    assert report["metrics"]["correct_sections_found"]["met"] is False
    assert "S2-003" in capsys.readouterr().out


def test_format_errors_fail_and_skip_r6(tmp_path):
    code, report = run(tmp_path, [question("S1-001", "lookup")])
    assert code == 1
    assert not report["checks"]["format"]["passed"]
    assert report["checks"]["R6_sections_exist"]["skipped"]


def test_removed_id_in_hand_review_is_caught(tmp_path):
    questions_file, chunk_files = write_files(tmp_path, [question("S1-001", "fact")])
    review = tmp_path / "hand-review.csv"
    review.write_text(REVIEW_HEADER + "S1-001,user,2026-12-22,removed,duplicate,,,,,\n")
    assert main(questions_file, chunk_files, tmp_path / "report.json", review) == 1


def test_near_miss_without_search_words_fails_the_run(tmp_path):
    code, report = run(tmp_path, one_of_each_type(), review_rows=())
    assert code == 1
    assert report["checks"]["R9_not_covered"]["failures"] == [{"id": "S2-002", "reason": "no search terms"}]


def test_duplicate_text_fails_the_run(tmp_path):
    twin = question("S1-008", "fact", question="Sample question S1-001?")
    code, report = run(tmp_path, one_of_each_type()[:7] + [twin] + one_of_each_type()[7:])
    assert code == 1
    assert report["checks"]["R12_distinct"]["failures"] == [
        {"ids": ["S1-001", "S1-008"], "reason": "same question text"}
    ]


def test_missing_chunk_files_stop_with_a_clear_message(tmp_path, capsys):
    questions_file, _ = write_files(tmp_path, [])
    code = main(questions_file, {1: tmp_path / "nope.jsonl"}, tmp_path / "report.json")
    assert code == 1
    assert "policylens.ingestion" in capsys.readouterr().err


def test_real_questions_file_is_valid():
    assert validate(load(QUESTIONS)) == []


@pytest.mark.skipif(
    not all(path.exists() for path in CHUNK_FILES.values()),
    reason="chunk files not built; run `uv run python -m policylens.ingestion`",
)
def test_real_questions_match_real_chunks():
    chunks_by_set = {n: load_chunks(path) for n, path in CHUNK_FILES.items()}
    assert check_sections(load(QUESTIONS), chunks_by_set)["failures"] == []


def test_scripts_use_only_the_standard_library_and_the_project():
    allowed = set(sys.stdlib_module_names) | {"policylens", "scripts"}
    for path in SCRIPTS.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module]
            else:
                continue
            for name in names:
                assert name.split(".")[0] in allowed, f"{path.name} imports {name}"
