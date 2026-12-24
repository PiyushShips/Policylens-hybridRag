"""Work out the 009 scores, pick the tuning winner, and compare before with after. All free.

Usage: uv run python -m scripts.complete.score winner
       uv run python -m scripts.complete.score compare <005 answers file> <009 answers file>
       uv run python -m scripts.complete.score repeat <first answers file> <second answers file>

Every step needs the answers to have been judged. Set 1 and Set 2 are never combined.
The rules were fixed in the 009 spec and plan before any score was seen.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from policylens.answers.answer import NOT_COVERED
from scripts.answers.files import FileProblem, answer_files, read, save_new
from scripts.answers.score import COSTS_MORE, count_outcomes, groups_in, share
from scripts.complete.inputs import NEW, OLD, STATED, Places, judged_file, kind_of_run, load_inputs, reported_run
from scripts.complete.questions import needed_sections, section_key
from scripts.eval.compare import CLEAR_BELOW, sign_test, verdict
from scripts.eval.inputs import InputError, Inputs, sha256

FAITHFUL_ENOUGH = 90  # percent. A tuning round below this is out
CLEARLY_MORE_HANDLED = 2  # questions a more expensive round has to win by
# Cost and time aren't here: the spec gives cost as "about $1", and time is only reported.
TARGETS = (
    "complete_answers", "all_needed_sections_given", "no_rule_wrongly", "faithfulness", "citation_accuracy",
    "correct_refusals", "wrong_refusals", "old_rule_as_current",
)  # fmt: skip


def at_least(count: int, of: int, target: int) -> dict:
    return {**share(count, of), "target": f"{target}% or more", "met": 100 * count >= target * of if of else None}


def none_of(ids: list[str]) -> dict:
    return {"count": len(ids), "target": "0", "met": not ids, "ids": ids}


def score(questions: list[dict], lines: list[dict], verdicts: list[dict], chunks: dict[str, dict], version: str) -> dict:
    """All the scores of one run. `verdicts` has one line for each question that wasn't refused."""
    judged = {verdict["id"]: verdict for verdict in verdicts}
    expected = {line["id"] for line in lines if line["outcome"] != NOT_COVERED}
    if set(judged) != expected or len(judged) != len(verdicts):
        raise ValueError("the verdicts don't match the answers")
    scores = count_outcomes(questions, lines)
    for name, own in groups_in(questions, lines).items():
        own_verdicts = [judged[line["id"]] for _, line in own if line["id"] in judged]
        claims = [claim for verdict in own_verdicts for claim in verdict["claims"]]
        citations = [citation for claim in claims for citation in claim["citations"]]
        answerable = [(question, line) for question, line in own if question["answerable"]]

        incomplete, sections_missing = [], []
        for question, line in answerable:
            given = {section_key(chunks[chunk_id]) for chunk_id in line["sections_used"]}
            not_given = [key for key in needed_sections(question) if key not in given]
            if not_given:
                sections_missing.append({"id": question["id"], "sections": [list(key) for key in not_given]})
            own_verdict = judged.get(question["id"])
            if own_verdict and own_verdict["complete"]:
                continue
            points = [
                {"point": point["text"], "verdict": result["verdict"], "section_given": section_key(point) in given}
                for point, result in zip(question["needed"], own_verdict["needed"], strict=True)
                if result["verdict"] != STATED
            ] if own_verdict else []  # fmt: skip
            extra = own_verdict["extra_contradicted"] if own_verdict else []
            incomplete.append(
                {
                    "id": question["id"],
                    "refused": own_verdict is None,
                    "points": points,
                    "extra_contradicted": [
                        point["text"] for point, wrong in zip(question["extra"], extra, strict=bool(extra)) if wrong
                    ],
                }
            )

        # 005 refuses with "The policy documents I have don't cover this". When they do cover it, that is
        # the same false statement the judge counts in a note, but no judge sees a refusal. 009 doesn't say it.
        denied = [q["id"] for q, line in answerable if line["outcome"] == NOT_COVERED] if version == OLD else []
        said = [verdict["id"] for verdict in own_verdicts if verdict["no_rule_wrongly"]]
        scores[name] |= {
            "complete_answers": at_least(len(answerable) - len(incomplete), len(answerable), 85),
            "all_needed_sections_given": at_least(len(answerable) - len(sections_missing), len(answerable), 90),
            "no_rule_wrongly": {**none_of(sorted(said + denied)), "in_wrong_refusals": len(denied)},
            "faithfulness": at_least(sum(c["supported_by_given"] for c in claims), len(claims), 90),
            "supported_by_cited": share(sum(c["supported_by_cited"] for c in claims), len(claims)),
            "citation_accuracy": at_least(sum(c["supports"] for c in citations), len(citations), 90),
            "old_rule_as_current": none_of([v["id"] for v in own_verdicts if v["old_rule_as_current"]]),
            "incomplete": incomplete,
            "sections_missing": sections_missing,
            "answered_but_not_covered": [q["id"] for q, line in own if not q["answerable"] and line["outcome"] != NOT_COVERED],
        }
    return scores


# Choosing the settings


def handled(run: dict) -> int:
    return run["complete_answers"]["count"] + run["correct_refusals"]["count"]


def why_out(run: dict) -> list[str]:
    """Step 1 of the rule. An empty list means the round can win."""
    reasons = [name for name in ("faithfulness", "citation_accuracy") if 100 * run[name]["count"] < FAITHFUL_ENOUGH * run[name]["of"]]
    return reasons + ["old_rule_as_current"] * (run["old_rule_as_current"]["count"] > 0)


def pick_winner(runs: list[dict]) -> dict | None:
    """The rule in the plan. `runs` are scores of the tuning questions. None means that every round is out.

    Rounds are taken from cheapest to most expensive, as in 005. One that costs over 10% more
    than the best so far must wrongly deny a rule less often, or handle 2 more questions.
    """

    def rank(run: dict) -> tuple:
        faithful = run["faithfulness"]
        return -run["no_rule_wrongly"]["count"], handled(run), faithful["count"] / faithful["of"] if faithful["of"] else 0

    allowed = sorted((run for run in runs if not why_out(run)), key=lambda run: run["cost_per_1000_usd"])
    if not allowed:
        return None
    best, *others = allowed
    for run in others:
        if run["cost_per_1000_usd"] > COSTS_MORE * best["cost_per_1000_usd"]:
            (denials, more, _), (best_denials, best_more, _) = rank(run), rank(best)
            better = denials > best_denials or (denials == best_denials and more >= best_more + CLEARLY_MORE_HANDLED)
        else:
            better = rank(run) > rank(best)
        if better:
            best = run
    return best


# Reading judged runs


def load_run(answers_file: Path, inputs: Inputs) -> tuple[dict, dict]:
    """A saved run and its verdicts. The scores are worked out again, so old scoring code can't slip in."""
    judged_path = judged_file(answers_file)
    if not judged_path.exists():
        raise FileProblem(f"{answers_file.name} hasn't been judged")
    answers, judged = read(answers_file), read(judged_path)
    if judged["answers"]["sha256"] != sha256(answers_file):
        raise FileProblem(f"{answers_file.name} changed after it was judged")
    different = [key for key, value in inputs.checksums.items() if answers["inputs"][key] != value]
    if different:
        raise FileProblem(f"{answers_file.name} was made from other files: {', '.join(different)}")
    again = score(inputs.questions, answers["lines"], judged["lines"], inputs.chunks_by_id, answers["run"]["version"])
    if again != judged["scores"]:
        raise FileProblem(f"the saved scores of {answers_file.name} don't match its verdicts")
    return answers, judged


def check_same(first: tuple[dict, dict], second: tuple[dict, dict]) -> None:
    """R9: the same questions, chunks, vectors, code commit and judge."""
    (one, one_judged), (two, two_judged) = first, second
    different = [key for key in sorted({*one["inputs"], *two["inputs"]}) if one["inputs"].get(key) != two["inputs"].get(key)]
    different += ["part"] * (one["run"]["part"] != two["run"]["part"])
    different += ["git_commit"] * (one["run"]["git_commit"] != two["run"]["git_commit"])
    different += ["judge"] * (one_judged["settings"] != two_judged["settings"])
    if different:
        raise FileProblem(f"the two runs can't be compared, because these differ: {', '.join(different)}")


def complete_ids(judged: dict) -> set[str]:
    return {line["id"] for line in judged["lines"] if line["complete"]}


# The three steps


def tuning_choice(places: Places) -> dict:
    """Every 009 round, and the winner. The 005 round is shown for comparison, and isn't a candidate."""
    inputs, rounds, latest = load_inputs("tuning", places), [], {}
    for version in (OLD, NEW):
        for path in answer_files(kind_of_run("tuning", version), places.results):
            answers, judged = load_run(path, inputs)
            run = {"file": path.name, "version": version, "settings": answers["settings"], **judged["scores"]["set1_tuning"]}
            rounds.append(run)
            if version == NEW:  # a rerun for a bug replaces the round with the same settings
                latest[json.dumps(answers["settings"], sort_keys=True)] = run
    if not latest:
        raise FileProblem("no 009 tuning round has been judged")
    winner = pick_winner(list(latest.values()))
    shown = ("complete_answers", "correct_refusals", "faithfulness", "citation_accuracy", "all_needed_sections_given")
    return {
        "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "rule": "see plan.md of 009, 'How the winner is picked'",
        "winner": winner and winner["file"],
        "winner_settings": winner and {key: winner["settings"][key] for key in ("sections", "split", "instructions_sha256")},
        "rounds": [
            {
                **{key: run[key] for key in ("file", "version")},
                "sections": run["settings"]["sections"],
                "split": run["settings"].get("split", False),
                "out_because": why_out(run),
                "no_rule_wrongly": run["no_rule_wrongly"]["count"],
                "handled": handled(run),
                **{key: f"{run[key]['count']} of {run[key]['of']}" for key in shown},
                "old_rule_as_current": run["old_rule_as_current"]["count"],
                "cost_per_1000_usd": run["cost_per_1000_usd"],
                "seconds": run["seconds"],
            }
            for run in rounds
        ],
    }


def compare_group(before: dict, after: dict, was_complete: set[str], now_complete: set[str], ids: set[str]) -> dict:
    gained, lost = sorted((now_complete - was_complete) & ids), sorted((was_complete - now_complete) & ids)
    return {
        "metrics": {name: {"before": before[name], "after": after[name]} for name in TARGETS},
        "cost_per_1000_usd": {"before": before["cost_per_1000_usd"], "after": after["cost_per_1000_usd"]},
        "seconds": {"before": before["seconds"], "after": after["seconds"]},
        "newly_complete": gained,
        "no_longer_complete": lost,
        "sign_test": round(sign_test(len(gained), len(lost)), 4),
        "verdict": verdict(len(gained), len(lost)),
        "more_complete_answers": after["complete_answers"]["count"] > before["complete_answers"]["count"],
        "targets_met_before_but_not_after": [n for n in TARGETS if before[n]["met"] and not after[n]["met"]],
    }


def compare(before_file: Path, after_file: Path, places: Places) -> dict:
    """Before against after on the final questions, and which version the spec's rule picks."""
    if [before_file.name, after_file.name] != [reported_run(version, places.results).name for version in (OLD, NEW)]:
        raise FileProblem("only the first final run of 005 and the first of 009 are compared, in that order (R13)")
    inputs = load_inputs("final", places)
    before, after = load_run(before_file, inputs), load_run(after_file, inputs)
    check_same(before, after)
    groups = {
        name: compare_group(
            before[1]["scores"][name], own, complete_ids(before[1]), complete_ids(after[1]),
            {q["id"] for q, _ in groups_in(inputs.questions, after[0]["lines"])[name] if q["answerable"]},
        )
        for name, own in after[1]["scores"].items()
    }  # fmt: skip
    use_new = all(g["more_complete_answers"] and not g["targets_met_before_but_not_after"] for g in groups.values())
    return {
        "before": before_file.name,
        "after": after_file.name,
        "rule": "009 is used if it gives more complete answers in both sets, and misses no target that 005 meets",
        "clear": f"clearly better or worse only if a two-sided sign test gives less than {CLEAR_BELOW}",
        "use": NEW if use_new else OLD,
        "groups": groups,
    }


def repeat(first_file: Path, second_file: Path, places: Places) -> dict:
    """How much two final runs of the same version differ (R13)."""
    inputs = load_inputs("final", places)
    first, second = load_run(first_file, inputs), load_run(second_file, inputs)
    check_same(first, second)
    if first_file.name == second_file.name or first[0]["settings"] != second[0]["settings"]:
        raise FileProblem("these aren't two runs of the same version")
    outcomes = [{line["id"]: line["outcome"] for line in answers["lines"]} for answers, _ in (first, second)]
    one, two = complete_ids(first[1]), complete_ids(second[1])
    return {
        "first": first_file.name,
        "second": second_file.name,
        "complete_only_in_first": sorted(one - two),
        "complete_only_in_second": sorted(two - one),
        "outcome_changed": sorted(i for i, outcome in outcomes[0].items() if outcomes[1][i] != outcome),
        "metrics": {
            name: {
                metric: {"first": first[1]["scores"][name][metric], "second": own[metric]} for metric in TARGETS
            }
            for name, own in second[1]["scores"].items()
        },
    }


def main(arguments: list[str] | None = None, places: Places = Places()) -> int:
    parser = argparse.ArgumentParser(description="Pick the tuning winner, or compare judged runs. Free.")
    parser.add_argument("step", choices=("winner", "compare", "repeat"))
    parser.add_argument("files", nargs="*", type=Path, help="two answers files, for compare and repeat")
    options = parser.parse_args(arguments)
    if len(options.files) != (0 if options.step == "winner" else 2):
        parser.error("winner takes no files, and compare and repeat take two")
    try:
        if options.step == "winner":
            result = tuning_choice(places)
            path = places.results / f"{datetime.now():%Y-%m-%d-%H%M%S}-tuning-choice.json"
        else:
            result = {"compare": compare, "repeat": repeat}[options.step](*options.files, places)
            ending = {"compare": "compared", "repeat": "repeat"}[options.step]
            path = places.results / f"{options.files[1].stem}-{ending}.json"
        save_new(result, path)
    except (OSError, KeyError, json.JSONDecodeError, InputError, FileProblem, ValueError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"Saved to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
