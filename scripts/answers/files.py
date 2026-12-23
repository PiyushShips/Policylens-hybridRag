"""Save and read answer files, and keep out text that can't be published (R15).

Two GSA PDFs aren't cleared for publishing. If an answer repeats 20 or more words
in a row from one of them, its text is replaced before saving. The full text stays
in `data/grading/`, which isn't in git, so that the answer can still be judged.
"""

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "eval/results/005-answers"
PRIVATE = ROOT / "data/grading"
SOURCES = ROOT / "data/gsa/sources.csv"
TRACKED = ("policylens", "data", "scripts", "eval/questions.jsonl", "eval/answers", "pyproject.toml", "uv.lock")
COPIED_WORDS = 20
WITHHELD = "[withheld: repeats text from a document that isn't cleared for publishing]"


class FileProblem(Exception):
    """A file is missing, incomplete or doesn't match, so the step can't go ahead."""


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_new(record: dict, path: Path) -> Path:
    """Write a new file. An earlier one is never overwritten."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        file.write(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    return path


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def runs_of_words(text: str) -> set[tuple[str, ...]]:
    own = words(text)
    return {tuple(own[n : n + COPIED_WORDS]) for n in range(len(own) - COPIED_WORDS + 1)}


def uncleared_runs(chunks: list[dict], sources: Path = SOURCES) -> set[tuple[str, ...]]:
    """Every run of 20 words in the documents that `sources.csv` doesn't clear."""
    with sources.open(encoding="utf-8", newline="") as file:
        uncleared = {row["doc_id"] for row in csv.DictReader(file) if not row["publish"].startswith("checked")}
    texts: dict[str, list[str]] = {}
    for chunk in chunks:
        if chunk["doc_id"] in uncleared:
            texts.setdefault(chunk["doc_id"], []).append(chunk["text"])
    return set().union(*(runs_of_words("\n".join(parts)) for parts in texts.values()))


def withhold(lines: list[dict], uncleared: set[tuple[str, ...]]) -> tuple[list[dict], dict[str, dict]]:
    """The lines as they can be published, and the full text of any that were changed."""
    public, private = [], {}
    for line in lines:
        texts = [claim["text"] for claim in line["claims"]] + [line["missing"] or ""]
        copied = bool(runs_of_words(" ".join(texts)) & uncleared)
        if copied:
            private[line["id"]] = {"claims": [claim["text"] for claim in line["claims"]], "missing": line["missing"]}
            line = {
                **line,
                "claims": [{**claim, "text": WITHHELD} for claim in line["claims"]],
                "missing": WITHHELD if line["missing"] else None,
            }
        public.append({**line, "withheld": copied})
    return public, private


def private_file(answers_file: Path, private: Path = PRIVATE) -> Path:
    return private / f"{answers_file.stem}-withheld.json"


def full_lines(answers_file: Path, private: Path = PRIVATE) -> list[dict]:
    """The answers with any withheld text put back, for judging and grading on this computer."""
    lines = read(answers_file)["lines"]
    if not any(line["withheld"] for line in lines):
        return lines
    path = private_file(answers_file, private)
    if not path.exists():
        raise FileProblem(f"{path.name} is missing, so the withheld answers can't be read")
    texts, complete = read(path), []
    for line in lines:
        if line["withheld"]:
            own = texts[line["id"]]
            claims = [{**claim, "text": text} for claim, text in zip(line["claims"], own["claims"], strict=True)]
            line = {**line, "claims": claims, "missing": own["missing"]}
        complete.append(line)
    return complete


def answer_files(part: str, results: Path = RESULTS) -> list[Path]:
    """Every saved run of the tuning or final questions, oldest first."""
    return sorted(results.glob(f"*-answers-{part}.json"))


def counted_runs(part: str, results: Path = RESULTS) -> list[Path]:
    """The runs that count toward the limit. A rerun for a bug doesn't."""
    return [path for path in answer_files(part, results) if not read(path)["run"]["bug_rerun"]]
