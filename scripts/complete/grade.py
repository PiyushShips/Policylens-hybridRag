"""Hand grading for 009: pick 30 questions, make a page to grade the answers on, and save the grades (R12).

Usage: uv run python -m scripts.complete.grade pick
       uv run python -m scripts.complete.grade sheet
       uv run python -m scripts.complete.grade save <downloaded file>
       uv run python -m scripts.complete.grade agreement

All free. The page is made from the answers alone. It never shows a verdict from the
judge, and the judge can't read the final answers until the grades are saved.
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime
from html import escape
from pathlib import Path

from policylens.answers.answer import NOT_COVERED, missing_note
from policylens.answers.settings import Wording
from scripts.answers.files import FileProblem, answer_files, full_lines, read, save_new
from scripts.answers.grade import radio
from scripts.complete.inputs import (
    GRADES, NEW, POINT_VERDICTS, VERSIONS, Places, judged_file, kind_of_run, load_inputs, reported_run,
)  # fmt: skip
from scripts.complete.questions import needed_sections
from scripts.eval.inputs import InputError, Inputs, sha256

SIZES = {1: 20, 2: 10}  # Set 1 final and Set 2
AGREEMENT_NEEDED = 90  # percent of claims, and of needed points


def pick(questions: list[dict]) -> list[str]:
    """30 answerable final questions, with the same share of questions that need several sections as in each set.

    Within that, the order of the IDs' checksums decides. Unanswerable questions aren't picked:
    a refusal has no claims or points to grade, and code already counts it.
    """
    chosen = set()
    for number, size in SIZES.items():
        own = [q for q in questions if (q["set"], q["part"], q["answerable"]) == (number, "final", True)]
        several = [q["id"] for q in own if len(needed_sections(q)) > 1]
        one = [q["id"] for q in own if q["id"] not in several]
        places = round(size * len(several) / len(own))
        for ids, count in ((several, places), (one, size - places)):
            chosen |= set(sorted(ids, key=lambda i: hashlib.sha256(i.encode()).hexdigest())[:count])
    return [question["id"] for question in questions if question["id"] in chosen]


def to_grade(line: dict, question: dict) -> int:
    """How many needed points the user grades. A refusal states none of them, so there is nothing to decide."""
    return 0 if line["outcome"] == NOT_COVERED else len(question["needed"])


def show_answer(position: int, question: dict, line: dict, chunks: dict[str, dict], wording: Wording) -> str:
    name, points = line["id"], to_grade(line, question)
    parts = [f'<article data-id="{name}" data-claims="{len(line["claims"])}" data-points="{points}">']
    parts.append(f"<h2>{position}. {escape(question['question'])}</h2><p class=id>{name}</p>")
    if line["outcome"] == NOT_COVERED:
        parts.append(f"<p class=said><b>The app said:</b> {escape(wording.not_covered)}</p>")
        parts.append("<p>There is nothing to mark here. It counts as an incomplete answer.</p>")
    for number, claim in enumerate(line["claims"], start=1):
        sources = []
        for chunk_id in claim["chunk_ids"]:
            chunk = chunks[chunk_id]
            old = " <b class=old>OLD POLICY</b>" if chunk["status"] == "superseded" else ""
            title = f"{escape(chunk['title'])}, section {escape(chunk['section'])}, page {chunk['first_page']}{old}"
            sources.append(f"<details open><summary>{title}</summary><pre>{escape(chunk['text'])}</pre></details>")
        choices = radio(f"{name}-claim-{number}", (("yes", "Yes"), ("no", "No")))
        parts.append(f"<section><p class=said><b>Claim {number}:</b> {escape(claim['text'])}</p>{''.join(sources)}")
        parts.append(f"<p class=ask>Does this text support everything in the claim? {choices}</p></section>")
    if points:
        whole = "".join(f"<li>{escape(claim['text'])}</li>" for claim in line["claims"])
        note = missing_note(line["missing"], wording)
        parts.append(f"<section class=whole><p><b>The whole answer again:</b></p><ul>{whole}</ul>")
        parts.append((f"<p>{escape(note)}</p>" if note else "") + "</section>")
    for number, point in enumerate(question["needed"][:points], start=1):
        choices = radio(
            f"{name}-point-{number}",
            tuple(zip(POINT_VERDICTS, ("Stated", "Left out, or only partly", "Contradicted"), strict=True)),
        )
        parts.append(f"<p class=right><b>Needed point {number}:</b> {escape(point['text'])}</p><p class=ask>In the answer: {choices}</p>")
    parts.append(f'<p><input class=note name="{name}-note" placeholder="Note (optional)"></p></article>')
    return "\n".join(parts)


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>PolicyLens hand grading, 009</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font:16px/1.5 system-ui,sans-serif;max-width:820px;margin:0 auto;padding:16px 16px 90px;color:#1c2330;background:#f5f6f8}
article{background:#fff;border:1px solid #d9dde4;border-radius:8px;padding:16px 20px;margin:20px 0}
article.done{border-left:6px solid #2e7d4f}
h2{font-size:19px;margin:0}.id{color:#5b6472;font-size:13px;margin:0 0 8px}
section{border-top:1px solid #e6e9ee;margin-top:12px;padding-top:4px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 system-ui,sans-serif;background:#f5f6f8;padding:10px;border-radius:6px;margin:6px 0}
summary{cursor:pointer;color:#41506a}.old{color:#a33a1d}.right{background:#eaf4ee;padding:8px 10px;border-radius:6px;margin-bottom:0}
.ask{font-weight:600;margin-top:6px}.ask label{font-weight:400;margin-left:12px;display:inline-block}.note{width:100%;padding:6px;box-sizing:border-box}
footer{position:fixed;bottom:0;left:0;right:0;background:#1c2330;color:#fff;padding:12px 20px;display:flex;gap:16px;align-items:center;justify-content:center}
button{font:inherit;padding:6px 16px}
</style></head><body>
<h1>Grade __COUNT__ answers</h1>
<p><b>Claims.</b> Use only the policy text shown. Choose <b>Yes</b> only if the text supports all of the claim. A wrong number, date, role or country means <b>No</b>. An old policy given as if it still applies also means <b>No</b>.</p>
<p><b>Needed points.</b> Read the whole answer, then mark each point. <b>Stated</b>: the answer says it in any words, with every number, date, limit and condition. <b>Left out, or only partly</b>: something in the point is missing, or is only in the line about what wasn't found. <b>Contradicted</b>: the answer says something that can't be true if the point is true.</p>
<p>Your choices are kept in this browser as you go. When all are done, press the button to download them.</p>
<form>__ANSWERS__</form>
<footer><span id="progress"></span><button id="download" disabled>Download my grades</button></footer>
<script>
const file = __FILE__, sum = __SUM__, key = "policylens-009-" + sum;
const form = document.querySelector("form"), articles = [...document.querySelectorAll("article")];
const value = name => (form.elements[name] || {}).value || "";
function read(article) {
  const id = article.dataset.id, claims = [], needed = [];
  for (let n = 1; n <= +article.dataset.claims; n++) claims.push(value(`${id}-claim-${n}`));
  for (let n = 1; n <= +article.dataset.points; n++) needed.push(value(`${id}-point-${n}`));
  return {id, claims, needed, note: value(`${id}-note`)};
}
function update() {
  let done = 0;
  for (const article of articles) {
    const grade = read(article), full = [...grade.claims, ...grade.needed].every(choice => choice !== "");
    article.classList.toggle("done", full);
    done += full;
  }
  document.getElementById("progress").textContent = `${done} of ${articles.length} graded`;
  document.getElementById("download").disabled = done < articles.length;
}
function keep() {
  try { localStorage.setItem(key, JSON.stringify([...new FormData(form)])); } catch (error) {}
  update();
}
try { for (const [name, saved] of JSON.parse(localStorage.getItem(key) || "[]")) if (form.elements[name]) form.elements[name].value = saved; } catch (error) {}
form.addEventListener("input", keep);
form.addEventListener("submit", event => event.preventDefault());
document.getElementById("download").addEventListener("click", () => {
  const content = JSON.stringify({answers_file: file, answers_sha256: sum, grades: articles.map(read)}, null, 2);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], {type: "application/json"}));
  link.download = "policylens-009-grades.json";
  link.click();
});
update();
</script></body></html>
"""


def make_sheet(answers_file: Path, sample: list[str], inputs: Inputs, private: Path) -> str:
    """The page. It reads the answers file only, so no verdict can reach it."""
    questions, lines = {q["id"]: q for q in inputs.questions}, {l["id"]: l for l in full_lines(answers_file, private)}
    wording = Wording(**read(answers_file)["settings"]["wording"])
    shown = [show_answer(n, questions[i], lines[i], inputs.chunks_by_id, wording) for n, i in enumerate(sample, start=1)]
    page = PAGE.replace("__FILE__", json.dumps(answers_file.name)).replace("__SUM__", json.dumps(sha256(answers_file)))
    return page.replace("__COUNT__", str(len(sample))).replace("__ANSWERS__", "\n".join(shown))


def check_grades(downloaded: dict, sample: list[str], answers_file: Path, questions: list[dict]) -> dict:
    """Every claim and needed point of every picked answer has a grade, for exactly this answer file."""
    if downloaded["answers_file"] != answers_file.name or downloaded["answers_sha256"] != sha256(answers_file):
        raise FileProblem("these grades are for another answer file")
    if [grade["id"] for grade in downloaded["grades"]] != sample:
        raise FileProblem(f"these grades aren't for the {len(sample)} picked answers")
    by_id, lines = {q["id"]: q for q in questions}, {line["id"]: line for line in read(answers_file)["lines"]}
    for grade in downloaded["grades"]:
        line = lines[grade["id"]]
        if len(grade["claims"]) != len(line["claims"]) or set(grade["claims"]) - {"yes", "no"}:
            raise FileProblem(f"{grade['id']}: a claim has no grade")
        if len(grade["needed"]) != to_grade(line, by_id[grade["id"]]) or set(grade["needed"]) - set(POINT_VERDICTS):
            raise FileProblem(f"{grade['id']}: a needed point has no grade")
    return {
        "graded_by": "user",
        "saved": datetime.now().astimezone().isoformat(timespec="seconds"),
        **{key: downloaded[key] for key in ("answers_file", "answers_sha256")},
        "grades": [
            {"id": g["id"], "claims": [claim == "yes" for claim in g["claims"]], "needed": g["needed"], "note": g["note"]}
            for g in downloaded["grades"]
        ],
    }


def check_graded(places: Places) -> None:
    """Stop unless the user has graded the first final run of 009, which is the one that is reported."""
    path = places.results / GRADES
    if not path.exists():
        raise FileProblem("the user hasn't graded the final answers yet, so the judge has to wait")
    grades, reported = read(path), reported_run(NEW, places.results)
    if grades["answers_file"] != reported.name or grades["answers_sha256"] != sha256(reported):
        raise FileProblem("the saved grades aren't for the first final run of 009")


def agreement(grades: dict, judged: dict) -> dict:
    """How often the judge and the user agree, on claims and on needed points. Each one needs 90%."""
    if judged["answers"]["sha256"] != grades["answers_sha256"]:
        raise FileProblem("the grades and the verdicts are for different answer files")
    verdicts, differ = {line["id"]: line for line in judged["lines"]}, []
    same, of = {"claims": 0, "needed": 0}, {"claims": 0, "needed": 0}
    for grade in grades["grades"]:
        own = verdicts.get(grade["id"], {"claims": [], "needed": []})  # refused, so there was nothing to judge
        # The page shows only the cited text, so it is compared with the judge's verdict on that text.
        theirs = {
            "claims": [claim["supported_by_cited"] for claim in own["claims"]],
            "needed": [point["verdict"] for point in own["needed"]],
        }
        for kind in same:
            for number, (user, judge) in enumerate(zip(grade[kind], theirs[kind], strict=True), start=1):
                of[kind] += 1
                same[kind] += user == judge
                if user != judge:
                    differ.append({"id": grade["id"], "kind": kind, "number": number, "user": user, "judge": judge})

    def result(kind: str) -> dict:
        count, total = same[kind], of[kind]
        usable = total > 0 and 100 * count >= AGREEMENT_NEEDED * total
        return {"same": count, "of": total, "percent": 1000 * count // total / 10 if total else None, "usable": usable}

    return {
        "claims": {**result("claims"), "covers": "faithfulness and citation accuracy"},
        "needed_points": {**result("needed"), "covers": "complete answers"},
        "needed_percent": AGREEMENT_NEEDED,
        "differences": differ,
    }


def main(arguments: list[str] | None = None, places: Places = Places()) -> int:
    parser = argparse.ArgumentParser(description="Hand grading of the 009 final answers. Free.")
    parser.add_argument("step", choices=("pick", "sheet", "save", "agreement"))
    parser.add_argument("file", nargs="?", type=Path, help="the downloaded grades, for save")
    options = parser.parse_args(arguments)
    if (options.step == "save") != bool(options.file):
        parser.error("save needs the downloaded file, and the other steps take none")
    try:
        inputs = load_inputs("final", places)
        finals = [path for version in VERSIONS for path in answer_files(kind_of_run("final", version), places.results)]
        if options.step == "pick":
            if finals:
                raise FileProblem("final answers already exist, so the picks can't be made or changed")
            chosen = pick(inputs.questions)
            content = json.dumps({"rule": "see pick() in scripts/complete/grade.py", "questions": chosen}, indent=2) + "\n"
            places.sample.write_text(content, encoding="utf-8")
            print(f"Picked {len(chosen)} questions. Saved to {places.sample}")
            return 0
        sample, answers_file = read(places.sample)["questions"], reported_run(NEW, places.results)
        if options.step == "agreement":
            result = agreement(read(places.results / GRADES), read(judged_file(answers_file)))
            path = save_new(result, places.results / f"{answers_file.stem}-agreement.json")
            print(json.dumps(result, indent=2))
            print(f"Saved to {path}")
            return 0
        if any(judged_file(path).exists() for path in finals):
            raise FileProblem("final answers have already been judged, so they can't be graded blind any more")
        if options.step == "sheet":
            path = places.private / f"{answers_file.stem}-sheet.html"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(make_sheet(answers_file, sample, inputs, places.private), encoding="utf-8")
            print(f"Open this in your browser: {path}")
            return 0
        path = save_new(check_grades(read(options.file), sample, answers_file, inputs.questions), places.results / GRADES)
        print(f"Saved your grades to {path}")
        return 0
    except (OSError, KeyError, json.JSONDecodeError, InputError, FileProblem) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
