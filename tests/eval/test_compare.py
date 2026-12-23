"""004 T4: the before and after comparison, on made-up results worked out by hand."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts.eval.compare import CompareError, compare, main, sign_test, verdict
from scripts.eval.inputs import sha256
from scripts.eval.score import score, score_question

ROOT = Path(__file__).resolve().parents[2]
BEFORE = ROOT / "eval/results/003-baseline/2026-12-23-142442-72085e8.json"


# The verdict rule (R10)


@pytest.mark.parametrize(
    "up, down, expected",
    [
        (5, 0, "no clear difference"),
        (6, 0, "clearly better"),
        (7, 1, "no clear difference"),
        (8, 1, "clearly better"),
        (0, 6, "clearly worse"),
        (1, 8, "clearly worse"),
        (0, 0, "no clear difference"),
        (4, 4, "no clear difference"),
    ],
)
def test_verdict(up, down, expected):
    assert verdict(up, down) == expected


@pytest.mark.parametrize("up, down, value", [(5, 0, 0.0625), (6, 0, 0.03125), (7, 1, 0.0703125), (0, 0, 1), (3, 3, 1)])
def test_sign_test_against_known_values(up, down, value):
    assert sign_test(up, down) == value


# A whole example, worked out by hand


def chunk(doc_id, section, status="current"):
    return {"doc_id": doc_id, "chapter": "none", "section": section, "status": status}


CHUNKS = {
    "right": chunk("HR-01", "3"),
    "second": chunk("HR-01", "4"),
    "old": chunk("HR-01-OLD", "3", "superseded"),
    **{f"other{n}": chunk("IT-09", str(n)) for n in range(12)},
}


def question(n, number=1, part="final", kind="fact", sections=("3",)):
    return {
        "id": f"S{number}-{n:03}",
        "set": number,
        "part": part,
        "type": kind,
        "style": "normal",
        "answerable": kind != "unanswerable",
        "sections": [] if kind == "unanswerable" else [{"doc_id": "HR-01", "chapter": "none", "section": s} for s in sections],
        "also_acceptable": [],
    }


QUESTIONS = [
    question(1),
    question(2),
    question(3),
    question(4, kind="two-sections", sections=("3", "4")),
    question(5, kind="two-sections", sections=("3", "4")),
    question(6, kind="current-version"),
    question(7, kind="current-version"),
    question(8, kind="unanswerable"),
    question(9, part="tuning"),
    question(1, number=2),
]


def ranking(**places):
    """Ten results with the named chunks at the given positions, counted from 1."""
    others = iter(f"other{n}" for n in range(12))
    at = {position: name for name, position in places.items()}
    return [(at.get(n) or next(others), round(1 - n / 100, 2)) for n in range(1, 11)]


# What each question's results look like before and after.
OLD = [
    ranking(right=3),  # moves up to 1
    ranking(right=2),  # drops out of the top 10
    ranking(right=1),  # stays
    ranking(right=1),  # gains its second section
    ranking(right=1, second=2),  # loses its second section
    ranking(old=1, right=2),  # the old version stops ranking above
    ranking(right=1, old=2),  # the old version starts ranking above
    ranking(right=5),  # unanswerable, so it never counts
    ranking(right=2),  # tuning: moves up to 1
    ranking(right=8),  # Set 2: moves up to 4, which is also a new hit
]
NEW = [
    ranking(right=1),
    ranking(),
    ranking(right=1),
    ranking(right=1, second=5),
    ranking(right=1, second=6),
    ranking(right=1, old=2),
    ranking(old=1, right=2),
    ranking(right=1),
    ranking(right=1),
    ranking(right=4),
]


def record(results, search="a", commit="c"):
    lines = [score_question(q, found, CHUNKS) for q, found in zip(QUESTIONS, results, strict=True)]
    return {
        "run": {"search": search, "git_commit": commit, "uncommitted_changes": False, "reason": "a test"},
        "inputs": {
            "test_set_version": "1.0",
            "questions_sha256": "q",
            "chunks_set1_sha256": "c1",
            "chunks_set2_sha256": "c2",
            "vectors_sha256": "v",
        },
        "scores": score(QUESTIONS, lines, CHUNKS),
        "questions": lines,
    }


@pytest.fixture
def groups():
    return compare(record(OLD), record(NEW), QUESTIONS)


def test_counts_and_every_moved_question(groups):
    final = groups["set1_final"]
    assert (final["up"], final["down"], final["same"]) == (2, 2, 3)
    assert final["moved"] == [
        {"id": "S1-001", "type": "fact", "before": 3, "after": 1},
        {"id": "S1-002", "type": "fact", "before": 2, "after": 11},
        {"id": "S1-006", "type": "current-version", "before": 2, "after": 1},
        {"id": "S1-007", "type": "current-version", "before": 1, "after": 2},
    ]
    assert final["verdict"] == "no clear difference"
    assert final["sign_test"] == 1.0


def test_scores_before_and_after(groups):
    # Before: (1/3 + 1/2 + 1 + 1 + 1 + 1/2 + 1) / 7. After: (1 + 0 + 1 + 1 + 1 + 1 + 1/2) / 7. Rounded down.
    assert groups["set1_final"]["scores"] == {
        "questions": {"before": 7, "after": 7},
        "hits_at_5": {"before": 7, "after": 6},
        "recall_at_5": {"before": 1.0, "after": 0.8571},
        "mrr": {"before": 0.7619, "after": 0.7857},
    }


def test_each_set_and_part_is_separate(groups):
    assert set(groups) == {"set1_final", "set1_tuning", "set2"}
    assert groups["set1_tuning"]["moved"] == [{"id": "S1-009", "type": "fact", "before": 2, "after": 1}]
    assert groups["set2"]["moved"] == [{"id": "S2-001", "type": "fact", "before": 8, "after": 4}]
    assert groups["set2"]["scores"]["recall_at_5"] == {"before": 0.0, "after": 1.0}


def test_gains_and_losses_in_sections_and_old_versions(groups):
    final = groups["set1_final"]
    assert final["all_sections_found"] == {
        "questions": 2, "before": 1, "after": 1, "gained": ["S1-004"], "lost": ["S1-005"],
    }  # fmt: skip
    assert final["older_version_above"] == {
        "questions": 2, "before": 1, "after": 1, "fixed": ["S1-006"], "new": ["S1-007"],
    }  # fmt: skip


def test_scores_by_type(groups):
    by_type = groups["set1_final"]["by_type"]
    assert by_type["fact"]["hits_at_5"] == {"before": 3, "after": 2}
    assert sum(kind["questions"]["after"] for kind in by_type.values()) == 7


# Runs that can't be compared (R9)


@pytest.mark.parametrize("key", ["questions_sha256", "chunks_set1_sha256", "chunks_set2_sha256", "vectors_sha256"])
def test_different_inputs_are_refused(key):
    after = record(NEW)
    after["inputs"][key] = "different"
    with pytest.raises(CompareError, match=key):
        compare(record(OLD), after, QUESTIONS)


@pytest.fixture
def saved(tmp_path):
    """Two result files, and a repository where score.py is the same in both runs."""

    def git(*arguments):
        command = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.com", *arguments]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

    (tmp_path / "scripts/eval").mkdir(parents=True)
    scoring = tmp_path / "scripts/eval/score.py"
    scoring.write_text("one = 1\n")
    git("init", "-q")
    git("add", "scripts")
    git("commit", "-qm", "first")
    commit = git("rev-parse", "HEAD")
    questions = tmp_path / "questions.jsonl"
    questions.write_text("\n".join(json.dumps(q) for q in QUESTIONS) + "\n")
    files = []
    for name, results in (("before", OLD), ("after", NEW)):
        content = record(results, search=name, commit=commit)
        content["inputs"]["questions_sha256"] = sha256(questions)
        files.append(tmp_path / f"{name}.json")
        files[-1].write_text(json.dumps(content))
    return {"files": files, "scoring": scoring, "questions": questions, "repository": tmp_path, "git": git}


def run(saved):
    return main([str(path) for path in saved["files"]], saved["questions"], saved["repository"])


def comparisons(saved):
    return list(saved["repository"].glob("comparison-*.json"))


def test_command_saves_and_shows_what_got_worse(saved, capsys):
    assert run(saved) == 0
    [path] = comparisons(saved)
    assert path.name == "comparison-before-to-after.json"
    content = json.loads(path.read_text())
    assert (content["before"]["file"], content["after"]["file"]) == ("before.json", "after.json")
    assert content["groups"]["set1_final"]["down"] == 2
    assert "S1-002 (fact): 2 -> not in the top 10" in capsys.readouterr().out
    assert run(saved) == 0  # the same comparison again changes nothing


def refused(saved, capsys, message):
    assert run(saved) == 1
    assert message in capsys.readouterr().err
    assert comparisons(saved) == []


def test_changed_scoring_is_refused(saved, capsys):
    saved["scoring"].write_text("two = 2\n")
    refused(saved, capsys, "score.py has changed")


def test_scoring_that_differed_in_the_after_run_is_refused(saved, capsys):
    saved["scoring"].write_text("two = 2\n")
    saved["git"]("commit", "-qam", "second")
    after = json.loads(saved["files"][1].read_text())
    after["run"]["git_commit"] = saved["git"]("rev-parse", "HEAD")
    saved["files"][1].write_text(json.dumps(after))
    saved["scoring"].write_text("one = 1\n")
    refused(saved, capsys, "score.py has changed")


def test_unknown_commit_is_refused(saved, capsys):
    before = json.loads(saved["files"][0].read_text())
    before["run"]["git_commit"] = "0" * 40
    saved["files"][0].write_text(json.dumps(before))
    refused(saved, capsys, "git doesn't know commit")


def test_changed_questions_are_refused(saved, capsys):
    saved["questions"].write_text(saved["questions"].read_text() + "\n")
    refused(saved, capsys, "has changed since the after run")


def test_scores_that_do_not_match_their_lines_are_refused(saved, capsys):
    after = json.loads(saved["files"][1].read_text())
    after["scores"]["set2"]["mrr"] = 0.99
    saved["files"][1].write_text(json.dumps(after))
    refused(saved, capsys, "set2 mrr")


def test_an_existing_comparison_is_not_overwritten(saved, capsys):
    path = saved["repository"] / "comparison-before-to-after.json"
    path.write_text("earlier")
    assert run(saved) == 1
    assert path.read_text() == "earlier"


# The real before file


def test_the_saved_before_file_compared_with_itself_has_no_moves(tmp_path):
    files = [tmp_path / BEFORE.name, tmp_path / f"copy-{BEFORE.name}"]
    for path in files:
        path.write_bytes(BEFORE.read_bytes())
    # The run used version 1.0 of the test set, so it needs the questions from its own commit.
    commit = json.loads(BEFORE.read_text())["run"]["git_commit"]
    old = tmp_path / "questions.jsonl"
    old.write_bytes(subprocess.check_output(["git", "show", f"{commit}:eval/questions.jsonl"], cwd=ROOT))
    assert main([str(path) for path in files], questions_file=old) == 0
    [path] = tmp_path.glob("comparison-*.json")
    for name, count in (("set1_final", 72), ("set1_tuning", 30), ("set2", 25)):
        group = json.loads(path.read_text())["groups"][name]
        assert (group["up"], group["down"], group["same"]) == (0, 0, count)
        assert group["verdict"] == "no clear difference"
        assert group["moved"] == []
