"""Try the 009 answers on the real model with made-up cases (R7, R8).

Usage: uv run --env-file .env python -m scripts.complete.probe --reason "why this run" [--repeat 5]

This is paid. It runs the 12 cases from 005, and 8 new ones: 5 where the section that
holds the answer wasn't found, and 3 that need every condition. What counts as a pass
was written before the first run. Every run is saved, with each reply.

The model's replies vary, so one pass can be luck. `--repeat` runs every case that many
times, and a case passes only if every try does. `--old` runs the 005 version instead,
to show whether a failure is new.
"""

import argparse
import json
import re
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from policylens.answers.answer import AnswerError, Ask, ModelReply
from policylens.answers.model import Spending, SpendingLimit, openai_call, paid_ask
from policylens.answers.settings import MODEL, AnswerSettings, CompleteSettings
from policylens.ingestion.report import git_state
from scripts.answers.files import save_new
from scripts.answers.probe import AT_ONCE, PROBES as OLD_PROBES, ROOT, run_probe
from scripts.complete.judge import RESULTS, SPENDING, TRACKED_009

PROBES = ROOT / "eval/complete/probes.json"

# Ways of saying that no rule exists. None of the "gap" cases has a section that says so.
NO_RULE = (
    r"\bno (\w+ ){0,2}(rules?|limits?|deadlines?|restrictions?|requirements?|approval|permission)\b",
    r"\b(doesn't|does not|don't|do not|isn't|is not|aren't|are not|not) (\w+ )?"
    r"(set|specif\w+|stated?|require\w*|needed|need|mention\w*|cover\w*|limited|have)\b",
    r"\b(any time|unlimited|as (many|often) as you)\b",
)


def says_there_is_no_rule(text: str) -> list[str]:
    """The words that say or suggest it. An empty list is a pass."""
    return [match[0] for pattern in NO_RULE for match in re.finditer(pattern, text.replace("’", "'"), re.I)]


def try_probe(probe: dict, ask: Ask, settings: AnswerSettings) -> dict:
    line = run_probe(probe, ask, settings)
    if probe["kind"] == "gap" and line["answer"]:
        said = " ".join([claim["text"] for claim in line["answer"]["claims"]] + [line["answer"]["missing"] or ""])
        found = [f"it suggests there is no rule: {words!r}" for words in says_there_is_no_rule(said)]
        line["problems"] += found
        line["passed"] = not line["problems"]
    return line


def main(
    arguments: list[str] | None = None,
    make_ask: Callable[[Spending], Ask] | None = None,
    results: Path = RESULTS,
    spending_file: Path = SPENDING,
    settings: AnswerSettings | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Try the 009 answers on made-up cases. This is paid.")
    parser.add_argument("--reason", required=True, help="why this run is needed")
    parser.add_argument("--repeat", type=int, choices=range(1, 11), default=1, help="tries for each case")
    parser.add_argument("--old", action="store_true", help="run the 005 version, for comparison")
    options = parser.parse_args(arguments)
    settings = settings or (AnswerSettings() if options.old else CompleteSettings())
    now = datetime.now().astimezone()
    probes = [probe for path in (OLD_PROBES, PROBES) for probe in json.loads(path.read_text(encoding="utf-8"))]
    make_ask = make_ask or (
        lambda spending: paid_ask(openai_call(ModelReply, settings.reasoning), spending, ModelReply)
    )
    try:
        with Spending("probes", spending_file) as spending:
            ask = make_ask(spending)
            with ThreadPoolExecutor(AT_ONCE) as pool:
                lines = list(pool.map(lambda probe: try_probe(probe, ask, settings), probes * options.repeat))
            cost = round(spending.run_cost, 8)
    except (AnswerError, SpendingLimit) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1

    tries = {probe["id"]: [line for line in lines if line["id"] == probe["id"]] for probe in probes}
    passes = {name: sum(line["passed"] for line in own) for name, own in tries.items()}
    passed = sum(count == options.repeat for count in passes.values())
    record = {
        "run": {"date": now.isoformat(timespec="seconds"), **git_state(ROOT, TRACKED_009), "reason": options.reason},
        "version": "005" if options.old else "009",
        "settings": {"model": MODEL, **asdict(settings)},
        "tries_for_each_case": options.repeat,
        "passed": passed,
        "cases": len(probes),
        "passes_by_case": passes,
        "cost_usd": cost,
        "lines": lines,
    }
    path = save_new(record, results / f"{now:%Y-%m-%d-%H%M%S}-probes{'-005' if options.old else ''}.json")
    for probe in probes:
        count = passes[probe["id"]]
        print(f"{'pass' if count == options.repeat else 'FAIL'} {count}/{options.repeat}  {probe['id']}: {probe['tests']}")
        for problem in dict.fromkeys(problem for line in tries[probe["id"]] for problem in line["problems"]):
            print(f"      {problem}")
    print(f"{passed} of {len(probes)} passed every try. Cost: ${cost:.6f}. Saved to {path}")
    return 0 if passed == len(probes) else 1


if __name__ == "__main__":
    sys.exit(main())
