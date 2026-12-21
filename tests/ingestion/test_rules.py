"""T7: fact sheet rules are in the right chunks, and the check notices if not."""

import csv
import hashlib
import json
from dataclasses import asdict

import pytest

from check_rules import FACTS, check_rules, contains, main
from policylens.ingestion.chunks import make_chunks
from policylens.ingestion.documents import set1_documents

RULE = {"rule_id": "R1", "policy_id": "HR-01", "section": "4.2", "value": "5 days"}


def chunk(section, text, doc_id="HR-01"):
    return {"doc_id": doc_id, "section": section, "text": text}


def test_every_rule_is_in_the_right_chunk(read_results):
    with FACTS.open(newline="", encoding="utf-8") as f:
        rules = list(csv.DictReader(f))
    chunks = [
        asdict(chunk) for d in set1_documents() for chunk in make_chunks(read_results[d.doc_id])
    ]
    result = check_rules(rules, chunks)
    assert result["rules"] == 323
    assert result["missing"] == []
    assert result["met"] and result["value"] == 1


def test_right_section_passes():
    result = check_rules([RULE], [chunk("4", "4. Leave\n\n4.2 Carry over 5\ndays.")])
    assert result["met"]
    assert result["not_in_exact_paragraph"] == []


@pytest.mark.parametrize(
    "wrong",
    [
        chunk("5", "4.2 Carry over 5 days."),  # another section
        chunk("4", "4.2 Carry over 5 days.", doc_id="HR-01-OLD"),  # another document
        chunk("4", "4.2 Carry over 25 days."),  # another value
    ],
)
def test_a_value_in_the_wrong_place_fails(wrong):
    result = check_rules([RULE], [wrong])
    assert not result["met"]
    assert result["value"] == 0
    assert [miss["rule_id"] for miss in result["missing"]] == ["R1"]


def test_a_value_in_a_neighboring_paragraph_is_noted():
    result = check_rules([RULE], [chunk("4", "4.1 Take 5 days.\n\n4.2 Carry over some.")])
    assert result["met"]
    assert result["not_in_exact_paragraph"] == ["R1"]


def test_whole_values_only():
    assert contains("up to GBP 140 a night", "GBP 140")
    assert not contains("up to GBP 1400 a night", "GBP 140")


def test_result_is_saved_only_for_a_matching_report(tmp_path):
    facts, chunks, report = tmp_path / "f.csv", tmp_path / "c.jsonl", tmp_path / "r.json"
    facts.write_text("rule_id,policy_id,section,value\nR1,HR-01,4.2,5 days\n")
    chunks.write_text(json.dumps(chunk("4", "4.2 Carry over 5 days.")) + "\n")
    assert main(facts, chunks, report) == 1  # no report yet

    good = hashlib.sha256(chunks.read_bytes()).hexdigest()
    report.write_text(json.dumps({"chunk_file_sha256": "old", "metrics": {}}))
    assert main(facts, chunks, report) == 1
    report.write_text(json.dumps({"chunk_file_sha256": good, "metrics": {"text_kept": 1}}))
    assert main(facts, chunks, report) == 0
    metrics = json.loads(report.read_text())["metrics"]
    assert metrics["text_kept"] == 1
    assert metrics["rules_in_right_chunk"]["met"]
