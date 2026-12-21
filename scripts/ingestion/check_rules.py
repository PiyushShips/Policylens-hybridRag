"""Check that every fact sheet rule is in a chunk for the right section.

Usage: python -m scripts.ingestion.check_rules

Run it after `python -m policylens.ingestion`. It adds the result to the Set 1
report. It's separate because ingestion itself must never read the answer key.
"""

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

from policylens.ingestion.report import share

ROOT = Path(__file__).resolve().parents[2]
FACTS = ROOT / "data/synthetic/reference/facts.csv"
CHUNKS = ROOT / "data/chunks/set1.jsonl"
REPORT = ROOT / "eval/results/001-ingestion/report-set1.json"
TARGET = 1.0


def contains(text: str, value: str) -> bool:
    """Whole-value match, so "5 days" isn't found inside "25 days"."""
    flat = " ".join(text.split())
    return re.search(rf"(?<![\w.]){re.escape(value)}(?!\w)", flat, re.I) is not None


def paragraph(text: str, number: str) -> str:
    """The text of one numbered paragraph, such as 4.2, up to the next one."""
    match = re.search(
        rf"^{re.escape(number)} .*?(?=^(?:\d+|[A-Z])\.\d+ |\Z)", text, re.S | re.M
    )
    return match[0] if match else ""


def check_rules(rules: list[dict], chunks: list[dict]) -> dict:
    missing, only_elsewhere = [], []
    for rule in rules:
        section = rule["section"].split(".")[0]
        texts = [
            chunk["text"]
            for chunk in chunks
            if chunk["doc_id"] == rule["policy_id"] and chunk["section"] == section
        ]
        if not any(contains(text, rule["value"]) for text in texts):
            missing.append(
                {key: rule[key] for key in ("rule_id", "policy_id", "section", "value")}
            )
        elif not any(contains(paragraph(t, rule["section"]), rule["value"]) for t in texts):
            only_elsewhere.append(rule["rule_id"])
    found = len(rules) - len(missing)
    return {
        "value": share(found, len(rules)),
        "target": TARGET,
        "met": not missing,
        "rules": len(rules),
        "rules_found": found,
        "missing": missing,
        # Extra detail: right section, but not in the paragraph the fact sheet names.
        "not_in_exact_paragraph": only_elsewhere,
    }


def main(facts: Path = FACTS, chunk_file: Path = CHUNKS, report_file: Path = REPORT) -> int:
    if not chunk_file.exists() or not report_file.exists():
        print("Stopped: run `uv run python -m policylens.ingestion` first", file=sys.stderr)
        return 1
    data = chunk_file.read_bytes()
    report = json.loads(report_file.read_text(encoding="utf-8"))
    if hashlib.sha256(data).hexdigest() != report["chunk_file_sha256"]:
        print("Stopped: the chunk file and the report are from different runs", file=sys.stderr)
        return 1
    with facts.open(newline="", encoding="utf-8") as f:
        rules = list(csv.DictReader(f))
    result = check_rules(rules, [json.loads(line) for line in data.decode().splitlines()])
    report["metrics"]["rules_in_right_chunk"] = result
    report_file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"Rules in the right chunk: {result['rules_found']} of {result['rules']}, "
        f"{result['value']:.2%} (target {TARGET:.0%}). "
        f"Not in the exact paragraph: {len(result['not_in_exact_paragraph'])}"
    )
    for miss in result["missing"]:
        print(f"  missing: {miss['rule_id']}, section {miss['section']}, {miss['value']!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
