"""005 T5: a whole run, from questions to grades to verdicts, with made-up answers.

The questions are the real ones. The chunks and every answer are made up, so no
real score is made.
"""

import json
import re
from collections import Counter

import pytest
from test_judge import fake as fake_judge_test
from test_run_command import git, setup, write_lines  # noqa: F401  (setup is a fixture)

from policylens.answers.answer import AnswerError, ModelReply, Usage
from policylens.answers.settings import AnswerSettings
from scripts.answers import grade as grade_module
from scripts.answers import judge as judge_module
from scripts.answers import run as run_module
from scripts.answers.files import WITHHELD, answer_files, read
from scripts.answers.grade import SAMPLE, agreement, pick
from scripts.answers.judge import JudgeReply
from scripts.answers.run import OpenSearch
from scripts.testset.checks import section_key
from scripts.testset.questions import QUESTIONS, load

ALL = {question["id"]: question for question in load(QUESTIONS)}
BY_TEXT = {question["question"]: question for question in ALL.values()}
SECTION_TEXT = "SECTION-TEXT-that-must-not-be-saved"
LONG = " ".join(f"word{n}" for n in range(30))


class World:
    """Made-up chunks, search, answer model and judge, in a clean repository."""

    def __init__(self, places, folder):
        self.results, self.private, self.repository = places["results"], folder / "private", places["repository"]
        self.files = {"questions_file": places["questions_file"], "chunk_files": places["chunk_files"]}
        self.spending = self.results / "spending.json"
        self.asked, self.judged, self.replies, self.closed = [], [], {}, 0
        for path in places["chunk_files"].values():
            chunks = [json.loads(line) for line in path.read_text().splitlines()]
            for chunk in chunks:
                uncleared = chunk["doc_id"] == "gsa-access-control"
                chunk |= {"doc_number": chunk["doc_id"], "effective_date": "2026-01-01", "first_page": 1, "last_page": 1,
                          "title": "Title", "heading": "Heading", "text": LONG if uncleared else SECTION_TEXT}  # fmt: skip
            write_lines(path, chunks)

    def find(self, inputs):
        def search(number, text, k):
            keys = [section_key(section) for section in BY_TEXT[text]["sections"]]
            own = inputs.chunks_by_set[number]
            own = sorted(own, key=lambda c: (c["doc_id"], c["chapter"], c["section"]) not in keys)
            return [(chunk["chunk_id"], 0.5) for chunk in own[:k]]

        def close():
            self.closed += 1

        return OpenSearch(search, "vectors", close)

    def ask(self, spending, settings):
        def ask(messages, check):
            text = messages[1].content.split("<question>\n")[1].split("\n</question>")[0]
            question = BY_TEXT[text]
            self.asked.append(question["id"])
            spending.reserve(0.0001)
            reply = self.replies.get(question["id"])
            if isinstance(reply, Exception):
                raise reply
            if reply is None:
                claims = [{"text": "A made-up claim.", "sections": [1]}] if question["answerable"] else []
                reply = ModelReply(claims=claims, missing=None if claims else "Nothing.")
            check(reply)
            return reply, Usage(100, 20, 0.0001, 1, "made-up")

        return ask

    def judge(self, spending):
        def ask(messages, check):
            shown = json.loads(messages[1].content.split("</sections>\n\n")[1])
            self.judged.append(shown)
            claims = [
                {"claim": c["claim"], "reason": "r", "supported_by_cited": True, "supported_by_given": True,
                 "citations": [{"section": s, "supports": True} for s in c["cites"]]}
                for c in shown["claims"]
            ]  # fmt: skip
            reply = JudgeReply(claims=claims, answer_reason=LONG, answer="correct", old_rule_as_current=False)
            check(reply)
            return reply, Usage(100, 20, 0.0001, 1, "made-up")

        return ask

    def run(self, part, *options, reason="a test"):
        return run_module.main(
            [part, "--reason", reason, *options], self.find, self.ask, len, **self.files, results=self.results,
            private=self.private, spending_file=self.spending, repository=self.repository,
        )  # fmt: skip

    def test_judge(self):
        judge_module.main(["--test", "--reason", "t"], lambda s: fake_judge_test(), self.results, self.spending)

    def verdicts(self, path, *options):
        return judge_module.main(
            [str(path), "--reason", "a test", *options], self.judge, self.results, self.spending, self.private, **self.files,
            count=len, repository=self.repository,
        )  # fmt: skip

    def grade(self, step, path):
        return grade_module.main([step, str(path)], SAMPLE, self.results, self.private, **self.files)

    def saved(self, part):
        return answer_files(part, self.results)


@pytest.fixture
def world(setup, tmp_path):  # noqa: F811
    return World(setup, tmp_path)


def refused(world, capsys, message, *arguments, **options):
    before = sorted(world.results.glob("*-answers-*"))
    asked = len(world.asked)
    assert world.run(*arguments, **options) == 1
    assert message in capsys.readouterr().err
    assert sorted(world.results.glob("*-answers-*")) == before
    assert len(world.asked) == asked


# Answering


def test_a_tuning_run_never_asks_a_final_question(world):
    assert world.run("tuning") == 0
    assert len(world.asked) == 35
    assert {(ALL[i]["set"], ALL[i]["part"]) for i in world.asked} == {(1, "tuning")}
    assert world.closed == 1


def test_a_final_run_asks_both_sets_and_records_everything(world):
    world.run("tuning")
    world.asked.clear()
    assert world.run("final", reason="the result") == 0
    assert Counter(ALL[i]["set"] for i in world.asked) == {1: 85, 2: 30}
    [path] = world.saved("final")
    text, record = path.read_text(), read(path)
    assert SECTION_TEXT not in text
    assert list(record) == ["run", "settings", "prices_per_million_usd", "models_returned", "inputs", "counts", "cost_usd", "lines"]
    assert record["run"]["reason"] == "the result" and record["run"]["uncommitted_changes"] is False
    assert record["settings"]["instructions"] == AnswerSettings().instructions
    assert set(record["inputs"]) == {
        "test_set_version", "questions_sha256", "chunks_set1_sha256", "chunks_set2_sha256", "vectors_sha256",
    }  # fmt: skip
    assert record["counts"]["set1_final"]["correct_refusals"]["count"] == 13
    assert record["counts"]["set2"]["wrong_refusals"]["count"] == 0


def test_tuning_settings_are_recorded(world):
    assert world.run("tuning", "--sections", "8", "--reasoning", "none") == 0
    record = read(world.saved("tuning")[0])
    assert (record["settings"]["sections"], record["settings"]["reasoning"]) == (8, "none")
    assert len(record["lines"][0]["sections_used"]) == 8


def test_an_error_saves_no_result_but_its_cost_is_kept(world, capsys):
    world.replies["S1-029"] = AnswerError("timed out")
    assert world.run("tuning") == 1
    assert "S1-029: timed out" in capsys.readouterr().err
    assert world.saved("tuning") == []
    assert read(world.spending)["total_usd"] > 0
    assert world.closed == 1


# Runs that are refused (R8-R10, R17)


def test_uncommitted_code_is_refused(world, capsys):
    (world.repository / "scripts/code.py").write_text("two = 2\n")
    refused(world, capsys, "uncommitted changes", "tuning")


def test_a_final_run_needs_settings_that_were_tuned(world, capsys):
    refused(world, capsys, "don't match any saved tuning run", "final")
    world.run("tuning", "--sections", "8")
    refused(world, capsys, "don't match any saved tuning run", "final")


def copies(world, part, count):
    """Save the same run several times, as if it had been run on other days."""
    path = world.saved(part)[0]
    for n in range(1, count):
        (world.results / f"2030-01-0{n}-000000-abc1234-answers-{part}.json").write_text(path.read_text())


def test_a_seventh_tuning_run_is_refused_unless_a_bug_is_named(world, capsys):
    world.run("tuning")
    copies(world, "tuning", 6)
    refused(world, capsys, "6 tuning runs are saved, and 6 is the limit", "tuning")
    assert world.run("tuning", "--bug-rerun", "fixed the page numbers") == 0
    reasons = [read(path)["run"]["bug_rerun"] for path in world.saved("tuning")]
    assert reasons.count("fixed the page numbers") == 1
    refused(world, capsys, "6 is the limit", "tuning")


def test_a_third_final_run_is_refused(world, capsys):
    world.run("tuning")
    world.run("final")
    copies(world, "final", 2)
    refused(world, capsys, "2 final runs are saved, and 2 is the limit", "final")


def test_no_tuning_after_a_final_run(world, capsys):
    world.run("tuning")
    world.run("final")
    refused(world, capsys, "can't be tuned any more", "tuning")


@pytest.mark.parametrize(
    "arguments", [["tuning"], ["tuning", "--reason", " "], ["tuning", "--reason", "x", "--bug-rerun", ""],
                  ["final", "--reason", "x", "--sections", "8"]]
)  # fmt: skip
def test_missing_reasons_and_final_changes_are_refused(world, arguments):
    with pytest.raises(SystemExit):
        run_module.main(arguments)


# Withheld text (R15)


def test_a_long_copy_from_an_uncleared_pdf_is_withheld(world):
    copied = next(i for i, q in ALL.items() if q["set"] == 2 and any(s["doc_id"] == "gsa-access-control" for s in q["sections"]))
    short = next(i for i, q in ALL.items() if q["set"] == 2 and q["answerable"] and i != copied)
    words = LONG.split()
    world.replies[copied] = ModelReply(claims=[{"text": " ".join(words[:20]), "sections": [1]}], missing=None)
    world.replies[short] = ModelReply(claims=[{"text": " ".join(words[:19]), "sections": [1]}], missing=None)
    world.run("tuning")
    assert world.run("final") == 0
    [path] = world.saved("final")
    lines = {line["id"]: line for line in read(path)["lines"]}
    assert lines[copied]["withheld"] and lines[copied]["claims"][0]["text"] == WITHHELD
    assert lines[copied]["claims"][0]["chunk_ids"]
    assert not lines[short]["withheld"]
    assert " ".join(words[:20]) not in path.read_text()
    [private] = world.private.glob("*-withheld.json")
    assert read(private)[copied]["claims"] == [" ".join(words[:20])]


# Hand grading (R13), then judging


def test_the_picks_cover_every_type_and_never_change():
    questions = list(ALL.values())
    chosen = pick(questions)
    assert chosen == pick(questions) == json.loads(SAMPLE.read_text())["questions"]
    assert Counter(ALL[i]["set"] for i in chosen) == {1: 24, 2: 12}
    assert {ALL[i]["part"] for i in chosen} == {"final"}
    for number in (1, 2):
        kinds = {q["type"] for q in questions if (q["set"], q["part"]) == (number, "final")}
        assert {ALL[i]["type"] for i in chosen if ALL[i]["set"] == number} == kinds


def download(world, path, change=lambda grades: None):
    """What the page would download if the user chose Yes and Correct everywhere."""
    page = (world.private / f"{path.stem}-sheet.html").read_text()
    name, checksum = (json.loads(x) for x in re.search(r'const file = (".*?"), sum = (".*?"),', page).groups())
    grades = [
        {"id": i, "claims": ["yes"] * int(n), "answer": "correct", "note": ""}
        for i, n in re.findall(r'<article data-id="(.*?)" data-claims="(\d+)">', page)
    ]
    change(grades)
    file = world.private / "download.json"
    file.write_text(json.dumps({"answers_file": name, "answers_sha256": checksum, "grades": grades}))
    return file


def final(world):
    world.test_judge()
    world.run("tuning")
    world.run("final")
    [path] = world.saved("final")
    assert world.grade("sheet", path) == 0
    return path


def test_from_questions_to_scores(world, capsys):
    path = final(world)
    page = (world.private / f"{path.stem}-sheet.html").read_text()
    assert page.count("<article ") == 36 and SECTION_TEXT in page
    assert "judge" not in page.lower() and "__" not in page

    # The judge has to wait for the user.
    assert world.verdicts(path) == 1
    assert "hasn't graded the final answers yet" in capsys.readouterr().err
    assert world.judged == []

    def one_no(grades):
        next(g for g in grades if g["claims"])["claims"][0] = "no"

    assert world.grade("save", download(world, path, one_no)) == 0
    assert SECTION_TEXT not in (world.results / "hand-grades.json").read_text()
    assert world.verdicts(path) == 0
    judged = read(path.with_name(f"{path.stem}-judged.json"))
    assert len(judged["lines"]) == len(world.judged) == 97
    assert judged["scores"]["set1_final"]["correct_answers"]["count"] == 72
    assert judged["scores"]["set2"]["faithfulness"]["percent"] == 100.0
    assert judged["lines"][0]["reason"] == WITHHELD  # a reason can't repeat uncleared text either

    result = agreement(read(world.results / "hand-grades.json"), read(path), judged, list(ALL.values()))
    assert result["claims"] == {"same": 29, "of": 30, "percent": 96.6}
    assert result["answers"] == {"same": 36, "of": 36}
    assert result["judge_usable"] is True and len(result["differences"]) == 1

    assert world.verdicts(path) == 1  # verdicts are never overwritten
    assert "already exists" in capsys.readouterr().err


def test_low_agreement_makes_the_judge_unusable(world):
    path = final(world)

    def four_no(grades):
        for grade in [g for g in grades if g["claims"]][:4]:
            grade["claims"][0] = "no"

    world.grade("save", download(world, path, four_no))
    world.verdicts(path)
    judged = read(path.with_name(f"{path.stem}-judged.json"))
    result = agreement(read(world.results / "hand-grades.json"), read(path), judged, list(ALL.values()))
    assert result["claims"]["percent"] == 86.6 and result["judge_usable"] is False


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda grades: grades.pop(), "aren't for the 36 picked answers"),
        (lambda grades: next(g for g in grades if g["claims"])["claims"].pop(), "a claim has no grade"),
        (lambda grades: next(g for g in grades if g["claims"]).update(claims=[""]), "a claim has no grade"),
        (lambda grades: grades[0].update(answer=""), "the answer has no grade"),
    ],
)
def test_incomplete_grades_are_refused(world, capsys, change, message):
    path = final(world)
    assert world.grade("save", download(world, path, change)) == 1
    assert message in capsys.readouterr().err
    assert not (world.results / "hand-grades.json").exists()


def test_the_judge_must_pass_its_test_first(world, capsys):
    world.run("tuning")
    assert world.verdicts(world.saved("tuning")[0]) == 1
    assert "hasn't passed its test" in capsys.readouterr().err
    world.test_judge()
    assert world.verdicts(world.saved("tuning")[0]) == 0  # tuning answers need no grading


def test_picks_cannot_change_once_final_answers_exist(world, tmp_path, capsys):
    final(world)
    assert grade_module.main(["pick"], tmp_path / "sample.json", world.results) == 1
    assert "can't be made or changed" in capsys.readouterr().err


# Judging a tuning run again after expected answers were corrected (plan, proposed change 1)


def commit(world):
    git(world.repository, "add", ".")
    git(world.repository, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "change")


def correct(world, change, version="9.9"):
    questions = load(world.files["questions_file"])
    change(questions)
    for question in questions:
        question["version"] = version
    write_lines(world.files["questions_file"], questions)
    commit(world)


def new_answer(questions):
    next(q for q in questions if q["id"] == "S1-017")["answer"] = "A corrected answer."


@pytest.fixture
def tuned(world):
    """A judged tuning run, with the questions file kept in the repository like the real one."""
    (world.repository / "eval").mkdir()
    path = world.repository / "eval/questions.jsonl"
    path.write_bytes(world.files["questions_file"].read_bytes())
    world.files["questions_file"] = path
    commit(world)
    world.test_judge()
    assert world.run("tuning") == 0
    [world.answers] = world.saved("tuning")
    assert world.verdicts(world.answers) == 0
    world.judged.clear()
    return world


def refuses(world, capsys, message, path=None):
    before = {file: file.read_bytes() for file in world.results.glob("*-judged*")}
    capsys.readouterr()
    assert world.verdicts(path or world.answers, "--corrected-answers") == 1
    assert message in capsys.readouterr().err
    assert world.judged == []
    assert {file: file.read_bytes() for file in world.results.glob("*-judged*")} == before


def test_corrected_answers_are_judged_and_the_first_verdicts_kept(tuned, capsys):
    first = tuned.answers.with_name(f"{tuned.answers.stem}-judged.json")
    before = first.read_bytes()
    correct(tuned, new_answer)
    assert tuned.verdicts(tuned.answers) == 1  # without the option, it is still refused
    assert tuned.judged == []
    assert tuned.verdicts(tuned.answers, "--corrected-answers") == 0
    assert "A corrected answer." in [shown["correct_answer"] for shown in tuned.judged]
    again = read(tuned.answers.with_name(f"{tuned.answers.stem}-judged-9.9.json"))
    assert again["test_set"]["version"] == "9.9"
    assert again["test_set"]["questions_sha256"] != read(tuned.answers)["inputs"]["questions_sha256"]
    assert again["answers"] == read(first)["answers"] and again["settings"] == read(first)["settings"]
    assert first.read_bytes() == before
    assert len(tuned.saved("tuning")) == 1  # it doesn't count as another tuning run
    tuned.judged.clear()
    refuses(tuned, capsys, "already exists")


def swap(field, value):
    def change(questions):
        new_answer(questions)
        questions[0][field] = value

    return change


@pytest.mark.parametrize(
    "change",
    [
        swap("question", "Another question?"),
        swap("type", "process"),
        swap("part", "final"),
        swap("also_acceptable", [{"doc_id": "HR-01", "chapter": "none", "section": "3"}]),
        lambda questions: questions[0].update(sections=questions[1]["sections"]),
        lambda questions: questions.pop(),
    ],
    ids=["question", "type", "split", "also acceptable", "section", "removed"],
)
def test_any_other_change_to_the_questions_is_refused(tuned, capsys, change):
    correct(tuned, change)
    refuses(tuned, capsys, "more than the expected answers changed")


def test_changed_chunks_are_refused(tuned, capsys):
    correct(tuned, new_answer)
    path = tuned.files["chunk_files"][1]
    path.write_text(path.read_text().replace(SECTION_TEXT, "Other text", 1))
    refuses(tuned, capsys, "made from other files")


def test_nothing_to_correct_is_refused(tuned, capsys):
    tuned.answers.with_name(f"{tuned.answers.stem}-judged.json").unlink()
    refuses(tuned, capsys, "hasn't changed")


def test_questions_that_do_not_match_the_saved_checksum_are_refused(tuned, capsys):
    correct(tuned, new_answer)
    record = read(tuned.answers)
    record["inputs"]["questions_sha256"] = "0" * 64
    tuned.answers.write_text(json.dumps(record))
    refuses(tuned, capsys, "aren't the ones these answers were made from")
    record["run"]["git_commit"] = "0" * 40
    tuned.answers.write_text(json.dumps(record))
    refuses(tuned, capsys, "can't be read from git")


def test_final_answers_are_never_judged_again(tuned, capsys):
    assert tuned.run("final") == 0
    [path] = tuned.saved("final")
    tuned.grade("sheet", path)
    tuned.grade("save", download(tuned, path))
    correct(tuned, new_answer)
    refuses(tuned, capsys, "only tuning answers", path)
