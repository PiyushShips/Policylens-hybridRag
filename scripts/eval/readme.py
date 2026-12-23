"""Rewrite the results table in README.md from saved result files.

Usage: uv run python -m scripts.eval.readme

Only the part of README.md between the two markers changes. Every number is read
from a file in `eval/results/`, and each row links to its file. If the files don't
allow a fair table, it stops and leaves README.md as it was.
"""

import json
import sys
from decimal import ROUND_DOWN, Decimal
from pathlib import Path

from scripts.eval.compare import MUST_MATCH

ROOT = Path(__file__).resolve().parents[2]
START = "<!-- results:start (written by scripts.eval.readme, don't edit by hand) -->"
END = "<!-- results:end -->"

# The rows, in order. The status follows docs/decisions/004-search-for-answers.md. Nothing is live yet.
ROWS = (
    ("baseline", "003-baseline", "Chroma, vector search", "Baseline"),
    ("qdrant-vector", "004-hybrid", "Qdrant Edge, vector search", "**Chosen for the app**, not live yet"),
    ("hybrid", "004-hybrid", "Qdrant Edge, hybrid search (vector + BM25)", "Experiment, not used"),
)
TABLES = (
    ("set1_final", "Set 1, final questions: synthetic policies"),
    ("set2", "Set 2: real GSA policies"),
)


class ReadmeError(Exception):
    """The saved files don't allow a fair table."""


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def choose_run(folder: Path, search: str) -> tuple[Path, dict]:
    """The newest run of one search, whatever it scored. Its repeats must have the same scores.

    Repeats have the same code, settings and inputs. The first of them is the one shown.
    """
    runs = [(path, read(path)) for path in folder.glob("[0-9]*.json")]
    runs = [(path, run) for path, run in runs if run["run"]["search"] == search and not run["run"]["uncommitted_changes"]]
    if not runs:
        raise ReadmeError(f"no saved run of {search} on committed code in {folder.name}")
    newest = max(runs, key=lambda item: item[1]["run"]["date"])[1]

    def same_version(run: dict) -> bool:
        return (run["run"]["git_commit"], run["settings"], run["inputs"]) == (
            newest["run"]["git_commit"],
            newest["settings"],
            newest["inputs"],
        )

    repeats = [(path, run) for path, run in runs if same_version(run)]
    if any(run["scores"] != newest["scores"] for _, run in repeats):
        raise ReadmeError(f"repeated runs of {search} have different scores")
    return min(repeats, key=lambda item: (item[1]["run"]["date"], len(item[0].name)))


def find_comparison(before: Path, after: Path, after_run: dict, before_run: dict) -> dict:
    """The saved comparison of these two files, checked against their scores."""
    path = after.parent / f"comparison-{before_run['run']['search']}-to-{after.name}"
    if not path.exists():
        raise ReadmeError(f"{after.name} hasn't been compared with {before.name}: run scripts.eval.compare first")
    comparison = read(path)
    if (comparison["before"]["file"], comparison["after"]["file"]) != (before.name, after.name):
        raise ReadmeError(f"{path.name} compares other files")
    for name, _ in TABLES:
        for key, values in comparison["groups"][name]["scores"].items():
            if (values["before"], values["after"]) != (before_run["scores"][name][key], after_run["scores"][name][key]):
                raise ReadmeError(f"{path.name} doesn't match the scores in the result files")
    return comparison


def percent(share: float) -> str:
    """0.9861 as 98.6%, rounded down like every saved score."""
    return f"{(Decimal(str(share)) * 100).quantize(Decimal('0.1'), ROUND_DOWN)}%"


def results_section(results: Path) -> str:
    chosen = [(*row, *choose_run(results / row[1], row[0])) for row in ROWS]
    base_path, base = chosen[0][4:]
    for search, *_, run in chosen:
        different = [key for key in MUST_MATCH if run["inputs"][key] != base["inputs"][key]]
        if different:
            raise ReadmeError(f"{search} used different inputs from the baseline: {', '.join(different)}")

    lines = [START]
    for name, title in TABLES:
        count = base["scores"][name]["questions"]
        lines += ["", f"**{title}** ({count} answerable questions)", ""]
        lines += ["| Search | Recall@5 | MRR | Compared with the baseline | Status |", "|---|---|---|---|---|"]
        for _, folder, label, status, path, run in chosen:
            scores = run["scores"][name]
            change = "-"
            if path != base_path:
                group = find_comparison(base_path, path, run, base)["groups"][name]
                change = f"{group['verdict'].capitalize()} ({group['up']} up, {group['down']} down)"
            recall = f"{percent(scores['recall_at_5'])} ({scores['hits_at_5']} of {scores['questions']})"
            link = f"[{label}](eval/results/{folder}/{path.name})"
            lines.append(f"| {link} | {recall} | {scores['mrr']} | {change} | {status} |")
    lines += ["", f"Test set version {base['inputs']['test_set_version']}. Scores are rounded down.", "", END]
    return "\n".join(lines)


def main(readme: Path = ROOT / "README.md", results: Path = ROOT / "eval/results") -> int:
    try:
        text = readme.read_text(encoding="utf-8")
        if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
            raise ReadmeError(f"{readme.name} needs one start marker and one end marker, in that order")
        section = results_section(results)
    except (OSError, json.JSONDecodeError, KeyError, ReadmeError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    updated = text[: text.index(START)] + section + text[text.index(END) + len(END) :]
    if updated == text:
        print("No change")
        return 0
    readme.write_text(updated, encoding="utf-8")
    print(section)
    print(f"Updated {readme.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
