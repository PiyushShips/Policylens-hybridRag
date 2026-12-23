"""Hand grading: pick 36 answers, make a page to grade them on, and save the user's verdicts (R13).

Usage: uv run python -m scripts.answers.grade pick
       uv run python -m scripts.answers.grade sheet <answers file>
       uv run python -m scripts.answers.grade save <downloaded file>

All free. The page is made from the answers alone. It never shows a verdict from
the judge, and the judge can't read the final answers until the grades are saved.
"""

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from datetime import datetime
from html import escape
from pathlib import Path

from policylens.answers.answer import NOT_COVERED
from scripts.answers.files import PRIVATE, RESULTS, ROOT, FileProblem, counted_runs, full_lines, read, save_new
from scripts.eval.inputs import InputError, Inputs, load_inputs, sha256
from scripts.testset.checks import CHUNK_FILES
from scripts.testset.questions import QUESTIONS, load

SAMPLE = ROOT / "eval/answers/hand-sample.json"
GRADES = "hand-grades.json"
SIZES = {1: 24, 2: 12}  # Set 1 final and Set 2
VERDICTS = ("correct", "incomplete", "wrong")
AGREEMENT_NEEDED = 90  # percent of claims


def pick(questions: list[dict]) -> list[str]:
    """36 final questions. Each type gets its fair share and at least one, in checksum order of the IDs."""
    chosen = set()
    for number, size in SIZES.items():
        by_type = defaultdict(list)
        for question in questions:
            if (question["set"], question["part"]) == (number, "final"):
                by_type[question["type"]].append(question["id"])
        total = sum(map(len, by_type.values()))
        fair = {kind: size * len(ids) / total for kind, ids in by_type.items()}
        places = {kind: max(1, int(share)) for kind, share in fair.items()}
        while sum(places.values()) < size:
            kind = max(sorted(fair), key=lambda k: (fair[k] - places[k], len(by_type[k])))
            places[kind] += 1
        for kind, ids in by_type.items():
            chosen |= set(sorted(ids, key=lambda i: hashlib.sha256(i.encode()).hexdigest())[: places[kind]])
    return [question["id"] for question in questions if question["id"] in chosen]


def radio(name: str, options: tuple[tuple[str, str], ...]) -> str:
    return " ".join(
        f'<label><input type="radio" name="{escape(name)}" value="{value}"> {label}</label>' for value, label in options
    )


def show_answer(position: int, question: dict, line: dict, chunks: dict[str, dict]) -> str:
    parts = [f'<article data-id="{line["id"]}" data-claims="{len(line["claims"])}">']
    parts.append(f"<h2>{position}. {escape(question['question'])}</h2><p class=id>{line['id']}</p>")
    if line["outcome"] == NOT_COVERED:
        parts.append("<p class=said><b>The app said:</b> I don't know. The policy documents don't cover this.</p>")
    for number, claim in enumerate(line["claims"], start=1):
        sources = []
        for chunk_id in claim["chunk_ids"]:
            chunk = chunks[chunk_id]
            old = " <b class=old>OLD POLICY</b>" if chunk["status"] == "superseded" else ""
            title = f"{escape(chunk['title'])}, section {escape(chunk['section'])}, page {chunk['first_page']}{old}"
            sources.append(f"<details open><summary>{title}</summary><pre>{escape(chunk['text'])}</pre></details>")
        parts.append(f"<section><p class=said><b>Claim {number}:</b> {escape(claim['text'])}</p>{''.join(sources)}")
        choices = radio(f"{line['id']}-claim-{number}", (("yes", "Yes"), ("no", "No")))
        parts.append(f"<p class=ask>Does this text support everything in the claim? {choices}</p></section>")
    if line["missing"] and line["claims"]:
        parts.append(f"<p class=said><b>The app also said this isn't covered:</b> {escape(line['missing'])}</p>")
    right = question["answer"] if question["answerable"] else "The policies don't cover this. The app should say so."
    parts.append(f"<p class=right><b>Correct answer:</b> {escape(right)}</p>")
    choices = radio(f"{line['id']}-answer", tuple((verdict, verdict.capitalize()) for verdict in VERDICTS))
    parts.append(f"<p class=ask>Compared with that, the app's whole answer is: {choices}</p>")
    parts.append(f'<p><input class=note name="{line["id"]}-note" placeholder="Note (optional)"></p></article>')
    return "\n".join(parts)


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>PolicyLens hand grading</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font:16px/1.5 system-ui,sans-serif;max-width:820px;margin:0 auto;padding:16px 16px 90px;color:#1c2330;background:#f5f6f8}
article{background:#fff;border:1px solid #d9dde4;border-radius:8px;padding:16px 20px;margin:20px 0}
article.done{border-left:6px solid #2e7d4f}
h2{font-size:19px;margin:0}.id{color:#5b6472;font-size:13px;margin:0 0 8px}
section{border-top:1px solid #e6e9ee;margin-top:12px;padding-top:4px}
pre{white-space:pre-wrap;font:14px/1.5 system-ui,sans-serif;background:#f5f6f8;padding:10px;border-radius:6px;margin:6px 0}
summary{cursor:pointer;color:#41506a}.old{color:#a33a1d}.right{background:#eaf4ee;padding:8px 10px;border-radius:6px}
.ask{font-weight:600}.ask label{font-weight:400;margin-left:12px;white-space:nowrap}.note{width:100%;padding:6px;box-sizing:border-box}
footer{position:fixed;bottom:0;left:0;right:0;background:#1c2330;color:#fff;padding:12px 20px;display:flex;gap:16px;align-items:center;justify-content:center}
button{font:inherit;padding:6px 16px}
</style></head><body>
<h1>Grade 36 answers</h1>
<p>Use only the policy text shown. For each claim, choose <b>Yes</b> only if the text supports all of it. A wrong number, date, role or country means <b>No</b>. An old policy given as if it still applies also means <b>No</b>.</p>
<p>Then compare the whole answer with the correct answer. <b>Correct</b>: it agrees and leaves out nothing the question needs. <b>Incomplete</b>: what it says is right, but something needed is missing. <b>Wrong</b>: any part disagrees, it answered something the policies don't cover, or it said "I don't know" when they do.</p>
<p>Your choices are kept in this browser as you go. When all are done, press the button to download them.</p>
<form>__ANSWERS__</form>
<footer><span id="progress"></span><button id="download" disabled>Download my grades</button></footer>
<script>
const file = __FILE__, sum = __SUM__, key = "policylens-" + sum;
const form = document.querySelector("form"), articles = [...document.querySelectorAll("article")];
const value = name => (form.elements[name] || {}).value || "";
function read(article) {
  const id = article.dataset.id, claims = [];
  for (let n = 1; n <= +article.dataset.claims; n++) claims.push(value(`${id}-claim-${n}`));
  return {id, claims, answer: value(`${id}-answer`), note: value(`${id}-note`)};
}
function update() {
  let done = 0;
  for (const article of articles) {
    const grade = read(article), full = grade.answer !== "" && grade.claims.every(c => c !== "");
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
  link.download = "policylens-grades.json";
  link.click();
});
update();
</script></body></html>
"""


def make_sheet(answers_file: Path, sample: list[str], inputs: Inputs, private: Path = PRIVATE) -> str:
    questions, lines = {q["id"]: q for q in inputs.questions}, {l["id"]: l for l in full_lines(answers_file, private)}
    if set(sample) - set(lines):
        raise FileProblem(f"{answers_file.name} doesn't have all of the picked questions")
    shown = [show_answer(n, questions[i], lines[i], inputs.chunks_by_id) for n, i in enumerate(sample, start=1)]
    page = PAGE.replace("__FILE__", json.dumps(answers_file.name)).replace("__SUM__", json.dumps(sha256(answers_file)))
    return page.replace("__ANSWERS__", "\n".join(shown))


def check_grades(downloaded: dict, sample: list[str], answers_file: Path) -> dict:
    """Every picked answer and every claim has a verdict, for exactly this answer file."""
    if downloaded["answers_file"] != answers_file.name or downloaded["answers_sha256"] != sha256(answers_file):
        raise FileProblem("these grades are for another answer file")
    if [grade["id"] for grade in downloaded["grades"]] != sample:
        raise FileProblem("these grades aren't for the 36 picked answers")
    claims = {line["id"]: len(line["claims"]) for line in read(answers_file)["lines"]}
    for grade in downloaded["grades"]:
        if len(grade["claims"]) != claims[grade["id"]] or set(grade["claims"]) - {"yes", "no"}:
            raise FileProblem(f"{grade['id']}: a claim has no grade")
        if grade["answer"] not in VERDICTS:
            raise FileProblem(f"{grade['id']}: the answer has no grade")
    return {
        "graded_by": "user",
        "saved": datetime.now().astimezone().isoformat(timespec="seconds"),
        **{key: downloaded[key] for key in ("answers_file", "answers_sha256")},
        "grades": [
            {**{k: g[k] for k in ("id", "answer", "note")}, "claims": [claim == "yes" for claim in g["claims"]]}
            for g in downloaded["grades"]
        ],
    }


def check_graded(grades_file: Path, results: Path = RESULTS) -> None:
    """Stop unless the user has graded the first final run, which is the one that is reported."""
    finals = counted_runs("final", results)
    if not grades_file.exists():
        raise FileProblem("the user hasn't graded the final answers yet, so the judge has to wait")
    grades = read(grades_file)
    if not finals or grades["answers_file"] != finals[0].name or grades["answers_sha256"] != sha256(finals[0]):
        raise FileProblem("the saved grades aren't for the first final run")


def agreement(grades: dict, answers: dict, verdicts: dict, questions: list[dict]) -> dict:
    """How often the judge and the user agree. Refusals are decided by code, not by the judge."""
    if verdicts["answers"]["sha256"] != grades["answers_sha256"]:
        raise FileProblem("the grades and the verdicts are for different answer files")
    judged, lines = {line["id"]: line for line in verdicts["lines"]}, {line["id"]: line for line in answers["lines"]}
    answerable = {question["id"]: question["answerable"] for question in questions}
    claims = same_claims = same_answers = 0
    differ = []
    for grade in grades["grades"]:
        own = judged.get(grade["id"])
        if lines[grade["id"]]["outcome"] == NOT_COVERED:
            theirs, theirs_claims = "wrong" if answerable[grade["id"]] else "correct", []
        else:
            theirs, theirs_claims = own["answer"], [claim["supported_by_cited"] for claim in own["claims"]]
        for number, (user, judge) in enumerate(zip(grade["claims"], theirs_claims, strict=True), start=1):
            claims += 1
            same_claims += user == judge
            if user != judge:
                differ.append({"id": grade["id"], "claim": number, "user": user, "judge": judge})
        same_answers += grade["answer"] == theirs
        if grade["answer"] != theirs:
            differ.append({"id": grade["id"], "claim": None, "user": grade["answer"], "judge": theirs})
    return {
        "claims": {"same": same_claims, "of": claims, "percent": 1000 * same_claims // claims / 10 if claims else None},
        "answers": {"same": same_answers, "of": len(grades["grades"])},
        "judge_usable": bool(claims) and 100 * same_claims >= AGREEMENT_NEEDED * claims,
        "differences": differ,
    }


def main(
    arguments: list[str] | None = None,
    sample_file: Path = SAMPLE,
    results: Path = RESULTS,
    private: Path = PRIVATE,
    questions_file: Path = QUESTIONS,
    chunk_files: dict[int, Path] = CHUNK_FILES,
) -> int:
    parser = argparse.ArgumentParser(description="Hand grading of the final answers. Free.")
    parser.add_argument("step", choices=("pick", "sheet", "save"))
    parser.add_argument("file", nargs="?", type=Path)
    options = parser.parse_args(arguments)
    if (options.step == "pick") == bool(options.file):
        parser.error("sheet needs the answers file, save needs the downloaded file, and pick needs none")
    try:
        if options.step == "pick":
            if counted_runs("final", results):
                raise FileProblem("final answers already exist, so the picks can't be made or changed")
            chosen = pick(load(questions_file))
            content = json.dumps({"rule": "see pick() in scripts/answers/grade.py", "questions": chosen}, indent=2) + "\n"
            sample_file.write_text(content, encoding="utf-8")
            print(f"Picked {len(chosen)} questions. Saved to {sample_file}")
            return 0
        sample = read(sample_file)["questions"]
        if options.step == "sheet":
            page = make_sheet(options.file, sample, load_inputs(questions_file, chunk_files), private)
            path = private / f"{options.file.stem}-sheet.html"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(page, encoding="utf-8")
            print(f"Open this in your browser: {path}")
            return 0
        downloaded = read(options.file)
        path = save_new(check_grades(downloaded, sample, results / downloaded["answers_file"]), results / GRADES)
        print(f"Saved your grades to {path}")
        return 0
    except (OSError, KeyError, json.JSONDecodeError, InputError, FileProblem) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
