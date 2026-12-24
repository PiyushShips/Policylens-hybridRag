"""009 T7: a whole run, from questions to grades, verdicts and comparison, with made-up answers.

The questions are the real, frozen ones. The chunks and every answer are made up, so
no real score is made, and nothing is paid for.
"""

import json
import re
from collections import Counter

import pytest
from test_run_command import git, write_lines

from policylens.answers.answer import AnswerError, ModelReply, Usage
from policylens.answers.settings import AnswerSettings, CompleteSettings
from policylens.answers.split import SplitReply
from scripts.answers.files import WITHHELD, answer_files, read
from scripts.complete import grade, judge, run, score
from scripts.complete.inputs import Places, judged_file, load_inputs, reported_run
from scripts.complete.questions import section_key
from scripts.eval.inputs import InputError
from scripts.testset import questions as old_format

REAL = Places()
SECTION_TEXT = "SECTION-TEXT-that-must-not-be-saved"
LONG = " ".join(f"word{n}" for n in range(30))
NEW = {q["id"]: q for q in old_format.load(REAL.questions)}
POINTS = old_format.load(REAL.old_points)


def made_up_chunks(folder):
    """One chunk for each section that a point names, and 20 others in each set."""
    files = {}
    named = [(q["set"], point) for q in NEW.values() for point in q["needed"] + q["extra"]]
    named += [(1, point) for record in POINTS for point in record["needed"] + record["extra"]]
    for number in (1, 2):
        keys = sorted({section_key(point) for own, point in named if own == number})
        keys += [("other", "none", str(n)) for n in range(20)]
        files[number] = folder / f"set{number}.jsonl"
        write_lines(files[number], [
            {"chunk_id": f"set{number}:{n}", "doc_id": doc, "chapter": chapter, "section": section, "status": "current",
             "title": "Title", "heading": "Heading", "doc_number": doc, "effective_date": "2026-01-01",
             "first_page": 1, "last_page": 1, "text": LONG if doc == "gsa-access-control" else SECTION_TEXT}
            for n, (doc, chapter, section) in enumerate(keys)
        ])  # fmt: skip
    return files


class World:
    """Made-up chunks, search, models and judge, in a clean repository."""

    def __init__(self, folder):
        repository = folder / "repo"
        (repository / "scripts").mkdir(parents=True)
        (repository / "scripts/code.py").write_text("one = 1\n")
        git(repository, "init", "-q")
        self.places = Places(
            chunks=made_up_chunks(folder), sample=folder / "hand-sample.json", results=folder / "results",
            private=folder / "private", spending=folder / "results/spending.json", repository=repository,
        )  # fmt: skip
        self.commit()
        self.asked, self.searched, self.split, self.judged = [], [], [], []
        self.replies, self.left_out, self.closed = {}, {}, 0
        everything = [q for part in ("tuning", "final") for q in load_inputs(part, self.places).questions]
        self.by_text = {q["question"]: q for q in everything}
        self.by_id = {q["id"]: q for q in everything}

    def commit(self):
        git(self.places.repository, "add", ".")
        git(self.places.repository, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x", "--allow-empty")

    def find(self, inputs, spending, split):
        def search(number, text, k):
            self.searched.append(text)
            question = self.by_text.get(text, {"needed": []})
            wanted = [section_key(point) for point in question["needed"]]
            own = sorted(inputs.chunks_by_set[number], key=lambda chunk: section_key(chunk) not in wanted)
            return [(chunk["chunk_id"], 0.5) for chunk in own[:k]]

        def close():
            self.closed += 1

        return run.OpenSearch(search, "vectors", lambda texts: 0.0, close)

    def asks(self, spending, settings):
        def ask(messages, check):
            question = self.by_text[messages[1].content.split("<question>\n")[1].split("\n</question>")[0]]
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

        def ask_to_split(messages, check):
            self.split.append(messages[1].content)
            return SplitReply(searches=["a made-up search"]), Usage(10, 2, 0.00001, 1, "made-up")

        return ask, ask_to_split if run.splits(settings) else None

    def judge(self, spending):
        def ask(messages, check):
            shown = json.loads(messages[1].content.split("</sections>\n\n")[1])
            self.judged.append(shown)
            left_out = self.left_out.get(self.by_text[shown["question"]]["id"])
            reply = judge.JudgeReply(
                claims=[
                    {"claim": c["claim"], "reason": "r", "supported_by_cited": True, "supported_by_given": True,
                     "citations": [{"section": s, "supports": True} for s in c["cites"]]}
                    for c in shown["claims"]
                ],
                needed=[
                    {"point": p["point"], "reason": LONG, "verdict": "left out" if p["point"] == left_out else "stated"}
                    for p in shown["needed"]
                ],
                extra=[{"point": p["point"], "contradicted": False} for p in shown["extra"]],
                whole_answer_reason="r", no_rule_wrongly=False, old_rule_as_current=False,
            )  # fmt: skip
            check(reply)
            return reply, Usage(100, 20, 0.0001, 1, "made-up")

        return ask

    def run(self, part, version, *options):
        return run.main([part, "--version", version, "--reason", "a test", *options], self.find, self.asks, len, self.places)

    def judge_passes(self, usable=True):
        record = {"settings": judge.judge_settings(), "result": {"usable": usable}}
        (self.places.results / "1-judge-test.json").write_text(json.dumps(record))

    def verdicts(self, path):
        return judge.main([str(path), "--reason", "a test"], self.judge, places=self.places, count=len)

    def grade(self, *arguments):
        return grade.main([str(argument) for argument in arguments], self.places)

    def score(self, *arguments):
        return score.main([str(argument) for argument in arguments], self.places)

    def saved(self, kind):
        return answer_files(kind, self.places.results)

    def sheet(self):
        path = reported_run("009", self.places.results)
        return (self.places.private / f"{path.stem}-sheet.html").read_text()

    def downloaded(self):
        """What the page would download if the user chose Yes and Stated everywhere."""
        page = self.sheet()
        name, checksum = (json.loads(x) for x in re.search(r'const file = (".*?"), sum = (".*?"),', page).groups())
        found = re.findall(r'<article data-id="(.*?)" data-claims="(\d+)" data-points="(\d+)">', page)
        grades = [{"id": i, "claims": ["yes"] * int(c), "needed": ["stated"] * int(p), "note": ""} for i, c, p in found]
        return {"answers_file": name, "answers_sha256": checksum, "grades": grades}

    def save_grades(self, grades):
        path = self.places.private / "downloaded.json"
        path.write_text(json.dumps(grades))
        return self.grade("save", path)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


@pytest.fixture
def tuned(world):
    """The picks are made, and both versions have a tuning run."""
    assert world.grade("pick") == 0
    assert world.run("tuning", "005") == world.run("tuning", "009") == 0
    return world


@pytest.fixture
def answered(tuned):
    for version in ("005", "009", "009", "005"):
        assert tuned.run("final", version) == 0
    tuned.judge_passes()
    return tuned


@pytest.fixture
def graded(answered):
    assert answered.grade("sheet") == 0
    assert answered.save_grades(answered.downloaded()) == 0
    return answered


def refused(world, capsys, message, *arguments):
    before, asked = sorted(world.places.results.glob("*")), len(world.asked)
    assert world.run(*arguments) == 1
    assert message in capsys.readouterr().err
    assert sorted(world.places.results.glob("*")) == before and len(world.asked) == asked


# Answering


def test_a_tuning_run_never_reads_a_final_question(world):
    assert world.run("tuning", "009") == 0
    assert Counter(i[:2] for i in world.asked) == {"C1": 20, "S1": 35}
    assert {world.by_id[i]["part"] for i in world.asked} == {"tuning"}
    assert {world.by_text[text]["part"] for text in world.searched} == {"tuning"}
    assert world.closed == 1


def test_a_final_run_asks_the_60_and_records_everything(tuned):
    tuned.asked.clear()
    assert tuned.run("final", "009") == 0
    assert Counter(i[:2] for i in tuned.asked) == {"C1": 40, "C2": 20}
    [path] = tuned.saved("final-009")
    text, record = path.read_text(), read(path)
    assert SECTION_TEXT not in text
    assert (record["run"]["part"], record["run"]["version"], record["run"]["uncommitted_changes"]) == ("final", "009", False)
    assert record["settings"]["instructions"] == CompleteSettings().instructions
    assert record["inputs"]["test_set_version"] == "2.0"
    assert {"questions_and_points_sha256", "old_questions_sha256", "chunks_set1_sha256", "chunks_set2_sha256", "vectors_sha256"} < set(record["inputs"])  # fmt: skip
    assert record["counts"]["set1_final"]["correct_refusals"]["of"] == 8 and record["counts"]["set2"]["questions"] == 20


def test_each_version_uses_its_own_settings(tuned):
    old, new = (read(tuned.saved(f"tuning-{version}")[0])["settings"] for version in ("005", "009"))
    assert old["instructions"] == AnswerSettings().instructions and "wording" not in old
    assert new["wording"]["not_covered"].startswith("I don't know. I didn't find")


def test_tuning_options_reach_the_model_and_the_file(world):
    assert world.run("tuning", "009", "--sections", "16", "--split") == 0
    record = read(world.saved("tuning-009")[0])
    assert (record["settings"]["sections"], record["settings"]["split"]) == (16, True)
    assert record["settings"]["splitting"]["reasoning"] == "low"
    assert len(record["lines"][0]["sections_used"]) == 16
    assert len(world.split) == 55 and record["lines"][0]["usage"]["split"]["searches"] == ["a made-up search"]


@pytest.mark.parametrize(
    "arguments", [("final", "009", "--sections", "16"), ("final", "009", "--split"), ("tuning", "005", "--split"), ("tuning", "009", "--sections", "9"), ("tuning", "009", "--bug-rerun", " ")]  # fmt: skip
)
def test_only_a_009_tuning_run_can_change_settings(world, arguments):
    with pytest.raises(SystemExit):
        world.run(*arguments)


def test_an_error_saves_no_result_but_its_cost_is_kept(world, capsys):
    world.replies["C1-001"] = AnswerError("timed out")
    assert world.run("tuning", "009") == 1
    assert "C1-001: timed out" in capsys.readouterr().err
    assert world.saved("tuning-009") == [] and read(world.places.spending)["total_usd"] > 0 and world.closed == 1


def test_uncleared_text_is_withheld_but_can_still_be_judged(tuned):
    asked = next(i for i, q in NEW.items() if any(p["doc_id"] == "gsa-access-control" for p in q["needed"]))
    tuned.replies[asked] = ModelReply(claims=[{"text": LONG, "sections": [1]}], missing=None)
    tuned.run("final", "009")
    path = tuned.saved("final-009")[0]
    [line] = [line for line in read(path)["lines"] if line["id"] == asked]
    assert LONG not in path.read_text() and line["claims"][0]["text"] == WITHHELD
    tuned.grade("sheet")
    assert tuned.save_grades(tuned.downloaded()) == 0
    tuned.judge_passes()
    assert tuned.verdicts(path) == 0
    assert any(shown["claims"][0]["text"] == LONG for shown in tuned.judged)
    assert LONG not in judged_file(path).read_text()


# Runs that are refused


def test_uncommitted_code_is_refused(world, capsys):
    (world.places.repository / "scripts/code.py").write_text("two = 2\n")
    refused(world, capsys, "uncommitted changes", "tuning", "009")


def test_a_final_run_needs_the_picks_and_settings_that_were_tuned(world, capsys):
    refused(world, capsys, "haven't been picked", "final", "009")
    world.grade("pick")
    refused(world, capsys, "don't match any saved tuning run", "final", "009")
    world.run("tuning", "009", "--sections", "8")
    refused(world, capsys, "don't match any saved tuning run", "final", "009")
    world.run("tuning", "009")
    refused(world, capsys, "don't match any saved tuning run", "final", "005")
    assert world.run("final", "009") == 0


def test_a_third_final_run_of_a_version_is_refused(answered, capsys):
    for version in ("005", "009"):
        refused(answered, capsys, "that is the limit", "final", version)
    assert answered.run("final", "009", "--bug-rerun", "fixed the page numbers") == 0


def test_a_seventh_round_is_refused(world, capsys):
    options = [("005",), ("009",), *(("009", "--sections", n) for n in ("8", "12"))]
    options += [("009", "--split"), ("009", "--sections", "12", "--split")]
    for version, *rest in options:
        assert world.run("tuning", version, *rest) == 0
    refused(world, capsys, "6 is the limit", "tuning", "009", "--sections", "8", "--split")
    assert world.run("tuning", "009", "--bug-rerun", "a named bug") == 0


def test_the_same_settings_cant_be_tried_twice(tuned, capsys):
    refused(tuned, capsys, "already been run", "tuning", "009")


def test_no_tuning_after_a_final_answer(tuned, capsys):
    tuned.run("final", "005")
    refused(tuned, capsys, "can't be tuned any more", "tuning", "009", "--sections", "12")


def test_all_final_runs_must_use_one_commit(tuned, capsys):
    tuned.run("final", "005")
    tuned.commit()
    refused(tuned, capsys, "another commit", "final", "009")


def test_questions_that_arent_the_frozen_ones_are_refused(world, tmp_path):
    changed = tmp_path / "questions.jsonl"
    changed.write_text(REAL.questions.read_text(encoding="utf-8").replace("?", " ?", 1), encoding="utf-8")
    with pytest.raises(InputError, match="aren't the frozen ones"):
        load_inputs("tuning", Places(questions=changed, chunks=world.places.chunks))


# Picking and grading


def test_the_picks_are_the_same_each_time_and_follow_the_rule(world):
    questions = load_inputs("final", world.places).questions
    chosen = grade.pick(questions)
    assert chosen == grade.pick(questions) and set(chosen) == set(grade.pick(questions[::-1]))
    picked = [world.by_id[i] for i in chosen]
    assert Counter(q["set"] for q in picked) == {1: 20, 2: 10} and all(q["answerable"] for q in picked)
    several = Counter(q["set"] for q in picked if len({section_key(p) for p in q["needed"]}) > 1)
    assert several == {1: round(20 * 21 / 32), 2: round(10 * 9 / 16)}


def test_the_picks_cant_change_after_a_final_run(answered, capsys):
    assert answered.grade("pick") == 1
    assert "can't be made or changed" in capsys.readouterr().err


def test_the_page_asks_about_every_claim_and_point_and_shows_no_verdict(answered):
    answered.grade("sheet")
    page, sample = answered.sheet(), read(answered.places.sample)["questions"]
    assert re.findall(r'<article data-id="(.*?)"', page) == sample
    for i in sample:
        needed = answered.by_id[i]["needed"]
        assert page.count(f'name="{i}-claim-1"') == 2
        for number in range(1, len(needed) + 1):
            assert page.count(f'name="{i}-point-{number}"') == 3
        assert f'name="{i}-point-{len(needed) + 1}"' not in page
    assert "judge" not in page.lower() and "__" not in page and "checked" not in page


def test_a_refusal_has_nothing_to_grade(tuned):
    first = read(tuned.places.sample)["questions"][0]
    tuned.replies[first] = ModelReply(claims=[], missing="the limit")
    tuned.run("final", "009")
    tuned.grade("sheet")
    assert f'<article data-id="{first}" data-claims="0" data-points="0">' in tuned.sheet()
    assert tuned.save_grades(tuned.downloaded()) == 0


def test_page_text_is_escaped_and_shows_the_note(tuned):
    first = read(tuned.places.sample)["questions"][0]
    tuned.replies[first] = ModelReply(claims=[{"text": "<script>bad</script>", "sections": [1]}], missing="the limit")
    tuned.run("final", "009")
    tuned.grade("sheet")
    assert "<script>bad" not in tuned.sheet() and "I didn&#x27;t find this part: the limit." in tuned.sheet()


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d["grades"][0]["claims"].__setitem__(0, ""), "a claim has no grade"),
        (lambda d: d["grades"][0]["needed"].pop(), "a needed point has no grade"),
        (lambda d: d["grades"][0]["needed"].__setitem__(0, "maybe"), "a needed point has no grade"),
        (lambda d: d["grades"].pop(), "aren't for the 30 picked"),
        (lambda d: d.update(answers_sha256="x"), "another answer file"),
    ],
)
def test_incomplete_or_wrong_grades_are_refused(answered, capsys, change, message):
    answered.grade("sheet")
    grades = answered.downloaded()
    change(grades)
    assert answered.save_grades(grades) == 1
    assert message in capsys.readouterr().err


# Judging


def test_final_answers_cant_be_judged_before_they_are_graded(answered, capsys):
    for kind in ("final-005", "final-009"):
        assert answered.verdicts(answered.saved(kind)[0]) == 1
        assert "hasn't graded" in capsys.readouterr().err
    assert answered.judged == []


def test_answers_cant_be_graded_after_judging(graded, capsys):
    graded.verdicts(graded.saved("final-005")[0])
    assert graded.grade("sheet") == 1
    assert "can't be graded blind" in capsys.readouterr().err


def test_a_judge_that_hasnt_passed_is_refused(tuned, capsys):
    path = tuned.saved("tuning-009")[0]
    assert tuned.verdicts(path) == 1
    tuned.judge_passes(usable=False)
    assert tuned.verdicts(path) == 1
    assert capsys.readouterr().err.count("hasn't passed its test") == 2


def test_the_judge_reads_the_note_in_the_words_of_each_version(tuned):
    tuned.judge_passes()
    asked = "C1-001"
    tuned.replies[asked] = ModelReply(claims=[{"text": "Yes.", "sections": [1]}], missing="the limit")
    for version, note in (("005", "Not covered by the policy documents: the limit"), ("009", "I didn't find this part: the limit.")):
        tuned.run("tuning", version, "--bug-rerun", "a test")
        tuned.judged.clear()
        assert tuned.verdicts(tuned.saved(f"tuning-{version}")[-1]) == 0
        [shown] = [shown for shown in tuned.judged if shown["question"] == tuned.by_id[asked]["question"]]
        assert shown["note"].startswith(note)


def test_a_file_is_judged_once_and_the_scores_are_saved(tuned, capsys):
    tuned.judge_passes()
    path = tuned.saved("tuning-009")[0]
    assert tuned.verdicts(path) == 0
    record = read(judged_file(path))
    assert record["scores"]["set1_tuning"]["complete_answers"]["of"] == 46
    assert len(record["lines"]) == 46 and SECTION_TEXT not in judged_file(path).read_text()
    assert tuned.verdicts(path) == 1
    assert "already exists" in capsys.readouterr().err


# Choosing and comparing


def test_the_winner_needs_every_round_to_be_judged(tuned, capsys):
    tuned.judge_passes()
    tuned.verdicts(tuned.saved("tuning-005")[0])
    assert tuned.score("winner") == 1
    assert "hasn't been judged" in capsys.readouterr().err
    tuned.verdicts(tuned.saved("tuning-009")[0])
    assert tuned.score("winner") == 0
    [choice] = [read(path) for path in tuned.places.results.glob("*-tuning-choice.json")]
    assert choice["winner"] == tuned.saved("tuning-009")[0].name  # the 005 round isn't a candidate
    assert [r["version"] for r in choice["rounds"]] == ["005", "009"]


def judge_all(world):
    for kind in ("final-005", "final-009"):
        for path in world.saved(kind):
            assert world.verdicts(path) == 0


def test_before_and_after_are_compared_by_the_specs_rule(graded):
    answerable = {number: [i for i, q in NEW.items() if q["part"] == "final" and q["set"] == number and q["answerable"]] for number in (1, 2)}
    graded.left_out = {i: 1 for own in answerable.values() for i in own[:6]}
    for path in graded.saved("final-005"):
        graded.verdicts(path)
    graded.left_out = {answerable[1][0]: 1}
    for path in graded.saved("final-009"):
        graded.verdicts(path)
    before, after = graded.saved("final-005")[0], graded.saved("final-009")[0]
    assert graded.score("compare", before, after) == 0
    result = read(graded.places.results / f"{after.stem}-compared.json")
    assert result["use"] == "009"
    assert result["groups"]["set1_final"]["newly_complete"] == sorted(answerable[1][1:6])
    assert result["groups"]["set1_final"]["verdict"] == "no clear difference"  # 5 up isn't enough
    assert result["groups"]["set2"]["verdict"] == "clearly better"  # 6 up is


def test_no_gain_keeps_the_005_version(graded):
    judge_all(graded)
    before, after = graded.saved("final-005")[0], graded.saved("final-009")[0]
    assert graded.score("compare", before, after) == 0
    assert read(graded.places.results / f"{after.stem}-compared.json")["use"] == "005"


def test_only_the_first_runs_are_compared(graded, capsys):
    judge_all(graded)
    first, second = graded.saved("final-009")
    before = graded.saved("final-005")[0]
    for files in ((before, second), (first, before)):
        assert graded.score("compare", *files) == 1
        assert "only the first final run" in capsys.readouterr().err


@pytest.mark.parametrize("group, key", [("inputs", "vectors_sha256"), ("inputs", "chunks_set1_sha256"), ("run", "git_commit")])
def test_runs_with_different_inputs_cant_be_compared(graded, capsys, group, key):
    judge_all(graded)
    before, after = graded.saved("final-005")[0], graded.saved("final-009")[0]
    record, judged = read(after), read(judged_file(after))
    record[group][key] = "different"
    after.write_text(json.dumps(record))
    judged["answers"]["sha256"] = score.sha256(after)
    judged_file(after).write_text(json.dumps(judged))
    assert graded.score("compare", before, after) == 1
    assert key in capsys.readouterr().err
    assert list(graded.places.results.glob("*-compared.json")) == []


def test_changed_answers_or_scores_are_noticed(graded, capsys):
    judge_all(graded)
    before, after = graded.saved("final-005")[0], graded.saved("final-009")[0]
    judged = read(judged_file(after))
    judged["scores"]["set2"]["complete_answers"]["count"] += 1
    judged_file(after).write_text(json.dumps(judged))
    assert graded.score("compare", before, after) == 1
    assert "don't match its verdicts" in capsys.readouterr().err
    before.write_text(before.read_text() + " ")
    assert graded.score("compare", before, after) == 1
    assert "changed after it was judged" in capsys.readouterr().err


def test_the_difference_between_two_runs_is_saved(graded):
    changed = next(i for i, q in NEW.items() if q["part"] == "final" and q["answerable"])
    first, second = graded.saved("final-009")
    graded.verdicts(first)
    graded.left_out = {changed: 1}
    graded.verdicts(second)
    assert graded.score("repeat", first, second) == 0
    result = read(graded.places.results / f"{second.stem}-repeat.json")
    assert (result["complete_only_in_first"], result["complete_only_in_second"]) == ([changed], [])
    assert result["outcome_changed"] == []


def test_agreement_is_worked_out_for_claims_and_points(answered):
    answered.grade("sheet")
    grades = answered.downloaded()
    grades["grades"][0]["claims"][0] = "no"
    for own in grades["grades"][:10]:
        own["needed"][0] = "left out"
    assert answered.save_grades(grades) == 0
    path = answered.saved("final-009")[0]
    answered.verdicts(path)
    assert answered.grade("agreement") == 0
    result, points = read(answered.places.results / f"{path.stem}-agreement.json"), sum(len(g["needed"]) for g in grades["grades"])
    assert (result["claims"]["same"], result["claims"]["of"], result["claims"]["usable"]) == (29, 30, True)
    assert (result["needed_points"]["same"], result["needed_points"]["of"]) == (points - 10, points)
    assert result["needed_points"]["usable"] is (100 * (points - 10) >= 90 * points)
    assert result["differences"][0] == {
        "id": grades["grades"][0]["id"], "kind": "claims", "number": 1, "user": False, "judge": True,
    }  # fmt: skip


def test_no_key_is_needed_until_the_real_model_is_asked(world, capsys):
    assert run.main(["tuning", "--version", "009", "--reason", "t"], world.find, count=len, places=world.places) == 1
    assert "OPENAI_API_KEY isn't set" in capsys.readouterr().err
    assert world.saved("tuning-009") == []


def test_the_saved_picks_follow_the_rule():
    questions = [q for q in NEW.values() if q["part"] == "final"]
    assert read(REAL.sample)["questions"] == grade.pick(questions)


# The settings chosen in T8


def test_the_settings_in_the_code_are_the_ones_that_won():
    """The saved choice, worked out again from the saved verdicts, and what a final run would use."""
    saved = read(sorted(REAL.results.glob("*-tuning-choice.json"))[-1])
    again = score.tuning_choice(REAL) if all(path.exists() for path in REAL.chunks.values()) else saved
    assert again["winner"] == saved["winner"] and again["rounds"] == saved["rounds"]
    assert read(REAL.results / saved["winner"])["settings"] == run.full_settings(CompleteSettings())


def test_every_made_up_case_passed_with_the_chosen_settings():
    runs = [read(path) for path in REAL.results.glob("*-probes.json")]
    chosen = [r for r in runs if r["settings"]["instructions"] == CompleteSettings().instructions]
    assert any(r["passed"] == r["cases"] == 20 and r["tries_for_each_case"] >= 5 for r in chosen)
