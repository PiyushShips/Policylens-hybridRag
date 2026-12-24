"""009 T10: the report and the decision match the saved files, recounted without `score`."""

import re

import pytest

from scripts.answers.files import answer_files, read
from scripts.complete.inputs import GRADES, RESULTS, ROOT, judged_file
from scripts.testset.questions import load

REPORT = (RESULTS / "report.md").read_text(encoding="utf-8")
DECISION = (ROOT / "docs/decisions/006-complete-answers.md").read_text(encoding="utf-8")
RUNS = [answer_files(f"final-{version}", RESULTS)[n] for n in (0, 1) for version in ("005", "009")]
QUESTIONS = {q["id"]: q for q in load(ROOT / "eval/complete/questions.jsonl") if q["part"] == "final"}
COUNTED = ("**Complete answers**", "Faithfulness", "Citation accuracy", "Correct refusals", "Wrong refusals")


def details(path):
    return {line["id"]: line for line in read(path)["lines"]}, {line["id"]: line for line in read(judged_file(path))["lines"]}


def complete(verdict):
    return all(p["verdict"] == "stated" for p in verdict["needed"]) and not any(verdict["extra_contradicted"])


def recount(path, number):
    lines, judged = details(path)
    yes, no = ({i for i, q in QUESTIONS.items() if q["set"] == number and q["answerable"] is wanted} for wanted in (True, False))
    claims = [claim for i in yes | no if i in judged for claim in judged[i]["claims"]]
    citations = [citation for claim in claims for citation in claim["citations"]]
    refused = {i for i in lines if lines[i]["outcome"] == "not covered"}
    denied = {i for i in yes | no if i in judged and judged[i]["no_rule_wrongly"]}
    if "005" in path.stem[-3:]:
        denied |= refused & yes  # its refusal says that the documents don't cover the question
    old = sum(judged[i]["old_rule_as_current"] for i in yes | no if i in judged)
    shares = [
        (sum(complete(judged[i]) for i in yes if i in judged), len(yes)),
        (sum(claim["supported_by_given"] for claim in claims), len(claims)),
        (sum(citation["supports"] for citation in citations), len(citations)),
        (len(refused & no), len(no)),
        (len(refused & yes), len(yes)),
    ]
    return dict(zip(COUNTED, shares, strict=True)), {"Wrongly says there is no rule": len(denied), "Old rule given as current": old}


@pytest.mark.parametrize("number", [1, 2])
def test_every_score_in_the_report_matches_a_recount(number):
    table = REPORT.split("| Metric |")[number]
    rows = {line.split(" | ")[0].strip("| "): line.split(" | ")[2:] for line in table.splitlines() if line.startswith("| ")}
    for column, path in enumerate(RUNS):
        shares, counts = recount(path, number)
        for name, share in shares.items():
            assert tuple(map(int, re.match(r"(\d+) of (\d+)", rows[name][column]).groups())) == share, (path.name, name)
        for name, count in counts.items():
            assert int(re.match(r"\d+", rows[name][column])[0]) == count, (path.name, name)


def test_the_four_runs_are_comparable_and_the_first_ones_are_reported():
    records = [read(path) for path in RUNS]
    assert all(r["inputs"] == records[0]["inputs"] and r["run"]["git_commit"] == records[0]["run"]["git_commit"] for r in records)
    assert records[0]["settings"] == records[2]["settings"] and records[1]["settings"] == records[3]["settings"]
    assert f"**Reported runs:** `{RUNS[0].name}` (before) and `{RUNS[1].name}` (after)" in REPORT
    grades = read(RESULTS / GRADES)
    assert grades["answers_file"] == RUNS[1].name
    assert all(grades["saved"] < read(judged_file(path))["run"]["date"] for path in RUNS)


def test_the_agreement_matches_a_recount():
    _, judged = details(RUNS[1])
    claims, points = [], []
    for grade in read(RESULTS / GRADES)["grades"]:
        own = judged.get(grade["id"], {"claims": [], "needed": []})
        claims += [a == b["supported_by_cited"] for a, b in zip(grade["claims"], own["claims"], strict=True)]
        points += [a == b["verdict"] for a, b in zip(grade["needed"], own["needed"], strict=True)]
    assert f"| Claims | {sum(claims)} of {len(claims)} " in REPORT
    assert f"| Needed points | {sum(points)} of {len(points)} " in REPORT
    assert 100 * sum(claims) >= 90 * len(claims) and 100 * sum(points) < 90 * len(points)


@pytest.mark.parametrize("path, version", [(RUNS[0], "005"), (RUNS[1], "009")])
def test_every_incomplete_answer_is_listed(path, version):
    listed = REPORT.split(f"## Every incomplete answer in the reported {version} run")[1].split("\n## ")[0]
    _, judged = details(path)
    for i, question in QUESTIONS.items():
        expected = question["answerable"] and not (i in judged and complete(judged[i]))
        assert (f"| {i} |" in listed) == expected, i


def test_the_decision_follows_the_rule_in_the_spec():
    more, kept = [], []
    for number in (1, 2):
        (before, before_counts), (after, after_counts) = recount(RUNS[0], number), recount(RUNS[1], number)
        more.append(after["**Complete answers**"][0] > before["**Complete answers**"][0])
        for name, least in (("**Complete answers**", 85), ("Faithfulness", 90), ("Citation accuracy", 90), ("Correct refusals", 85)):
            was, now = (100 * share[0] >= least * share[1] for share in (before[name], after[name]))
            kept.append(now or not was)
        was, now = (100 * share[0] <= 5 * share[1] for share in (before["Wrong refusals"], after["Wrong refusals"]))
        kept.append(now or not was)
        kept += [after_counts[name] == 0 or before_counts[name] > 0 for name in before_counts]
    use = "009" if all(more) and all(kept) else "005"
    assert use == read(next(RESULTS.glob("*-compared.json")))["use"] == "005"
    assert f"**The app keeps the {use} version of answers.**" in DECISION
