"""005 T8: the report and agreement record match the saved files, recounted without `score`."""

import re

from scripts.answers.files import RESULTS, answer_files, read
from scripts.answers.grade import GRADES
from scripts.testset.questions import load

REPORT = (RESULTS / "report.md").read_text(encoding="utf-8")
FINAL = answer_files("final")
QUESTIONS = [question for question in load() if question["part"] == "final"]
NAMES = ("Faithfulness", "Citation accuracy", "Correct refusals", "Wrong refusals", "**Correct answers**")


def recount(path, number):
    lines = {line["id"]: line for line in read(path)["lines"]}
    judged = {line["id"]: line for line in read(path.with_name(f"{path.stem}-judged.json"))["lines"]}
    own = [question for question in QUESTIONS if question["set"] == number]
    yes, no = ([q["id"] for q in own if q["answerable"] is wanted] for wanted in (True, False))
    claims = [claim for q in own if q["id"] in judged for claim in judged[q["id"]]["claims"]]
    citations = [citation for claim in claims for citation in claim["citations"]]
    refused = [i for i in lines if lines[i]["outcome"] == "not covered"]
    return [
        (sum(claim["supported_by_given"] for claim in claims), len(claims)),
        (sum(citation["supports"] for citation in citations), len(citations)),
        (len(set(refused) & set(no)), len(no)),
        (len(set(refused) & set(yes)), len(yes)),
        (sum(judged[i]["answer"] == "correct" for i in yes if i in judged), len(yes)),
    ]


def test_every_score_in_the_report_matches_a_recount():
    tables = REPORT.split("| Metric |")[1:]
    assert len(tables) == len(FINAL) == 2
    for number, table in enumerate(tables, start=1):
        first, second = (recount(path, number) for path in FINAL)
        for name, one, two in zip(NAMES, first, second, strict=True):
            row = next(line for line in table.splitlines() if line.startswith(f"| {name} |"))
            assert [(int(a), int(b)) for a, b in re.findall(r"(\d+) of (\d+)", row)] == [one, two], (number, name)


def test_both_runs_have_the_same_code_settings_and_inputs():
    one, two = (read(path) for path in FINAL)
    for key in ("settings", "inputs", "models_returned"):
        assert one[key] == two[key]
    assert one["run"]["git_commit"] == two["run"]["git_commit"]
    assert one["run"]["date"] < two["run"]["date"] and f"**Reported run:** `{FINAL[0].name}`" in REPORT


def test_the_agreement_matches_a_recount():
    judged = {line["id"]: line for line in read(FINAL[0].with_name(f"{FINAL[0].stem}-judged.json"))["lines"]}
    pairs = [
        (user, claim["supported_by_cited"])
        for grade in read(RESULTS / GRADES)["grades"]
        for user, claim in zip(grade["claims"], judged.get(grade["id"], {"claims": []})["claims"], strict=True)
    ]
    saved = read(RESULTS / "judge-agreement.json")
    assert (saved["claims"]["same"], saved["claims"]["of"]) == (sum(a == b for a, b in pairs), len(pairs))
    assert saved["judge_usable"] is (100 * saved["claims"]["same"] >= 90 * len(pairs))


def test_every_answer_not_marked_correct_is_listed():
    judged = {line["id"]: line["answer"] for line in read(FINAL[0].with_name(f"{FINAL[0].stem}-judged.json"))["lines"]}
    listed = REPORT.split("## Every answer not marked correct")[1].split("## Current-version")[0]
    for question in QUESTIONS:
        if question["answerable"]:
            assert (f"| {question['id']} |" in listed) == (judged.get(question["id"]) != "correct"), question["id"]
    current = REPORT.split("## Current-version questions")[1].split("\n## ")[0]
    assert all(f"| {q['id']} |" in current for q in QUESTIONS if q["type"] == "current-version")
