"""T10: freezing version 1.0 (R15), the frozen-file checks (R13, R14, R16), and R17 (no paid service)."""

import csv
import json
import shutil
import socket
from pathlib import Path

import pytest

from testset_samples import question
from scripts.testset.check import main
from scripts.testset.checks import CHUNK_FILES
from scripts.testset.freeze import changelog_versions, check_frozen, check_review, frozen_only

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "eval/questions.jsonl"
CHANGELOG = ROOT / "eval/questions-changelog.md"
RESULTS = ROOT / "eval/results/002-test-set"


def versioned(version, count=2):
    return [question(f"S1-{n:03d}", "fact", version=version) for n in range(1, count + 1)]


# --- check_frozen ---------------------------------------------------------------------


def test_first_freeze_with_a_changelog_entry_passes_and_is_recorded():
    result, record = check_frozen(versioned("1.0"), "aaa", None, ["1.0"])
    assert result["passed"] and result["frozen"]
    assert record == {"version": "1.0", "questions_sha256": "aaa"}


def test_frozen_version_needs_a_changelog_entry():
    result, record = check_frozen(versioned("1.0"), "aaa", None, [])
    assert result["failures"] == ["the changelog has no entry for version 1.0"]
    assert record is None


def test_unchanged_frozen_file_passes():
    previous = {"version": "1.0", "questions_sha256": "aaa"}
    result, record = check_frozen(versioned("1.0"), "aaa", previous, ["1.0"])
    assert result["passed"] and record == previous


def test_changed_file_with_the_same_version_fails_and_keeps_the_old_record():
    previous = {"version": "1.0", "questions_sha256": "aaa"}
    result, record = check_frozen(versioned("1.0"), "bbb", previous, ["1.0"])
    assert not result["passed"]
    assert "changed since version 1.0" in result["failures"][0]
    assert record == previous


def test_changed_file_with_a_newer_version_but_no_entry_fails():
    previous = {"version": "1.0", "questions_sha256": "aaa"}
    result, record = check_frozen(versioned("1.1"), "bbb", previous, ["1.0"])
    assert result["failures"] == ["the changelog has no entry for version 1.1"]
    assert record == previous


def test_changed_file_with_a_newer_version_and_entry_passes():
    previous = {"version": "1.0", "questions_sha256": "aaa"}
    result, record = check_frozen(versioned("1.1"), "bbb", previous, ["1.1", "1.0"])
    assert result["passed"]
    assert record == {"version": "1.1", "questions_sha256": "bbb"}


def test_lower_version_fails():
    previous = {"version": "1.1", "questions_sha256": "aaa"}
    result, _ = check_frozen(versioned("1.0"), "bbb", previous, ["1.1", "1.0"])
    assert not result["passed"]


def test_going_back_to_draft_fails():
    result, _ = check_frozen(versioned("draft"), "bbb", {"version": "1.0", "questions_sha256": "aaa"}, ["1.0"])
    assert result["failures"] == ["the file was frozen at version 1.0 but is now marked draft"]


def test_draft_before_any_freeze_passes_unfrozen():
    result, record = check_frozen(versioned("draft"), "aaa", None, [])
    assert result["passed"] and not result["frozen"] and record is None


@pytest.mark.parametrize(
    "questions, message",
    [
        ([question("S1-001", "fact", version="1.0"), question("S1-002", "fact", version="1.1")], "different versions"),
        (versioned("v1"), "isn't a number like 1.0"),
    ],
)
def test_bad_versions_fail(questions, message):
    result, _ = check_frozen(questions, "aaa", None, ["1.0", "1.1"])
    assert any(message in failure for failure in result["failures"])


def test_changelog_versions_are_read_from_headings(tmp_path):
    path = tmp_path / "changelog.md"
    path.write_text("# Log\n\n## 1.1 (2027-01-05)\n\nFix.\n\n## 1.0 (2026-12-22)\n\nFirst.\n")
    assert changelog_versions(path) == ["1.1", "1.0"]
    assert changelog_versions(tmp_path / "missing.md") == []


# --- R16 and the frozen-only rule -------------------------------------------------------


def test_review_needs_reviewer_and_date():
    questions = versioned("1.0", 3)
    review = {"S1-001": {"reviewed_by": "user", "date": "2026-12-22"}, "S1-002": {"reviewed_by": "user", "date": ""}}
    result = check_review(questions, review)
    assert result["reviewed"] == 1
    assert [f["id"] for f in result["failures"]] == ["S1-002", "S1-003"]


def test_frozen_only_enforces_after_freezing():
    failing = {"failures": ["x"]}
    assert frozen_only(failing, frozen=True)["passed"] is False
    draft = frozen_only(failing, frozen=False)
    assert draft["passed"] is True and draft["would_pass"] is False and draft["enforced"] is False


# --- The real, frozen file ----------------------------------------------------------------


def test_real_file_is_version_1_1_with_a_changelog_entry():
    versions = {json.loads(line)["version"] for line in QUESTIONS.open(encoding="utf-8")}
    assert versions == {"1.1"}
    assert "1.1" in changelog_versions(CHANGELOG)


def test_saved_report_shows_the_frozen_test_set():
    report = json.loads((RESULTS / "report.json").read_text(encoding="utf-8"))
    assert report["versions"] == ["1.1"]
    assert report["frozen"]["version"] == "1.1"
    for name, check in report["checks"].items():
        assert check["passed"], name
        assert check.get("enforced", True), name
    for name, metric in report["metrics"].items():
        assert metric["met"], name
    assert {"correct_sections_found", "answer_key_agreement_set1", "hand_review", "copied_wording"} <= set(report["metrics"])
    assert report["R17_no_paid_service"]["api_key_needed"] is False


def test_every_question_has_a_review_row():
    rows = {row["question_id"]: row for row in csv.DictReader((RESULTS / "hand-review.csv").open(encoding="utf-8"))}
    for line in QUESTIONS.open(encoding="utf-8"):
        row = rows[json.loads(line)["id"]]
        assert row["reviewed_by"] and row["date"]


needs_chunks = pytest.mark.skipif(
    not all(path.exists() for path in CHUNK_FILES.values()),
    reason="chunk files not built; run `uv run python -m policylens.ingestion`",
)


@pytest.fixture
def frozen_copy(tmp_path):
    """Copies of the real questions, review, report and changelog, so the real files are never touched."""
    paths = {
        "questions": tmp_path / "questions.jsonl",
        "review": tmp_path / "hand-review.csv",
        "report": tmp_path / "report.json",
        "changelog": tmp_path / "changelog.md",
    }
    shutil.copy(QUESTIONS, paths["questions"])
    shutil.copy(RESULTS / "hand-review.csv", paths["review"])
    shutil.copy(RESULTS / "report.json", paths["report"])
    shutil.copy(CHANGELOG, paths["changelog"])
    return paths


def run(paths):
    return main(paths["questions"], CHUNK_FILES, paths["report"], paths["review"], paths["changelog"])


def report_of(paths):
    return json.loads(paths["report"].read_text(encoding="utf-8"))


@needs_chunks
def test_one_changed_character_fails_until_version_and_changelog_are_updated(frozen_copy):
    assert run(frozen_copy) == 0

    text = frozen_copy["questions"].read_text(encoding="utf-8")
    index = text.index('"answer": "') + len('"answer": "')
    frozen_copy["questions"].write_text(text[:index] + "X" + text[index:], encoding="utf-8")
    assert run(frozen_copy) == 1
    assert not report_of(frozen_copy)["checks"]["R15_frozen"]["passed"]
    assert run(frozen_copy) == 1, "a second run must not accept the change"

    bumped = frozen_copy["questions"].read_text(encoding="utf-8").replace('"version": "1.1"', '"version": "1.2"')
    frozen_copy["questions"].write_text(bumped, encoding="utf-8")
    assert run(frozen_copy) == 1
    assert report_of(frozen_copy)["checks"]["R15_frozen"]["failures"] == ["the changelog has no entry for version 1.2"]

    log = frozen_copy["changelog"].read_text(encoding="utf-8")
    frozen_copy["changelog"].write_text(log.replace("## 1.1", "## 1.2 (2026-12-24)\n\nTest change.\n\n## 1.1", 1), encoding="utf-8")
    assert run(frozen_copy) == 0
    assert report_of(frozen_copy)["frozen"]["version"] == "1.2"


@needs_chunks
def test_frozen_file_fails_when_a_review_row_is_missing(frozen_copy):
    lines = frozen_copy["review"].read_text(encoding="utf-8").splitlines(keepends=True)
    frozen_copy["review"].write_text("".join(line for line in lines if not line.startswith("S1-050,")), encoding="utf-8")
    assert run(frozen_copy) == 1
    failures = report_of(frozen_copy)["checks"]["R16_hand_review"]["failures"]
    assert failures == [{"id": "S1-050", "reason": "no reviewer and date in hand-review.csv"}]


@needs_chunks
def test_frozen_file_fails_when_the_split_is_edited(frozen_copy):
    text = frozen_copy["questions"].read_text(encoding="utf-8")
    frozen_copy["questions"].write_text(text.replace('"part": "final"', '"part": "tuning"', 1), encoding="utf-8")
    assert run(frozen_copy) == 1
    assert not report_of(frozen_copy)["checks"]["R13_R14_split"]["passed"]


@needs_chunks
def test_check_runs_with_no_api_key_and_the_network_off(frozen_copy, monkeypatch):
    for name in ("OPENAI_API_KEY", "COHERE_API_KEY", "ANTHROPIC_API_KEY", "QDRANT_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    def blocked(*args, **kwargs):
        raise OSError("network is off in this test")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    assert run(frozen_copy) == 0
