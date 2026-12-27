"""T7: every finished policy matches its records. Policies not written yet are skipped."""

import re

import pymupdf
import pytest

from pdf_compare import pdf_difference
from policy_check import contains, document_problems, fact_problems, flat, page_text, sections
from records import CASES, FACTS, POLICIES
from render import LABEL, SYNTHETIC, render_policy

PDF_DIR = SYNTHETIC / "pdf"
WRITTEN = [k for k in POLICIES if (PDF_DIR / f"{k}.pdf").exists()]
all_written = pytest.mark.skipif(
    len(WRITTEN) < len(POLICIES), reason=f"{len(WRITTEN)} of {len(POLICIES)} policies written"
)


def open_pdf(policy_id):
    return pymupdf.open(PDF_DIR / f"{policy_id}.pdf")


def rules_for(policy_id):
    return [f for f in FACTS if f["policy_id"] == policy_id]


@pytest.mark.parametrize("policy_id", WRITTEN)
def test_policy(policy_id):
    with open_pdf(policy_id) as doc:
        assert document_problems(doc, POLICIES[policy_id], POLICIES) == []
        assert fact_problems(doc, rules_for(policy_id)) == []


@pytest.mark.parametrize("policy_id", WRITTEN)
def test_pdf_is_up_to_date(policy_id, tmp_path):
    body = (SYNTHETIC / "source" / f"{policy_id}.html").read_text(encoding="utf-8")
    render_policy(POLICIES[policy_id], body, POLICIES, tmp_path / "new.pdf")
    difference = pdf_difference((PDF_DIR / f"{policy_id}.pdf").read_bytes(), (tmp_path / "new.pdf").read_bytes())
    assert difference is None, difference


def mentions(text, term):
    """Whole-word search. A term ending in * also matches longer words."""
    return re.search(rf"\b{re.escape(term.rstrip('*'))}" + ("" if term.endswith("*") else r"\b"), text)


@pytest.mark.parametrize("gap", [c for c in CASES if c["type"] == "gap"], ids=lambda c: c["case_id"])
def test_gap_is_not_mentioned(gap):
    for policy_id in WRITTEN:
        with open_pdf(policy_id) as doc:
            text = flat(" ".join(page_text(p) for p in doc)).lower()
        assert [t for t in gap["search_terms"].split(";") if mentions(text, t)] == [], policy_id


@all_written
def test_whole_set():
    assert {p.stem for p in PDF_DIR.glob("*.pdf")} == set(POLICIES)
    pages = tables = appendices = references = 0
    titles = {p["title"] for p in POLICIES.values()}
    for policy_id, policy in POLICIES.items():
        source = (SYNTHETIC / "source" / f"{policy_id}.html").read_text(encoding="utf-8")
        with open_pdf(policy_id) as doc:
            pages += len(doc)
            text = flat(" ".join(page_text(p, body_only=True) for p in doc))
        tables += "<table" in source
        appendices += "<h2>Appendix " in source
        references += any(t in text for t in titles - {policy["title"]})
    assert 100 <= pages <= 150
    assert tables >= 10 and appendices >= 8 and references >= 20


# The checks themselves must fail on a bad document.

BODY = "<h2>1. Rules</h2>" + "".join(f"<p>1.{n} Staff get 25 days here. {'More text. ' * 200}</p>" for n in (1, 2, 3))
POLICY = POLICIES["HR-01"]
RULE = {"rule_id": "X", "section": "1.2", "value": "25 days"}


@pytest.fixture
def sample(tmp_path):
    render_policy(POLICY, BODY, POLICIES, tmp_path / "s.pdf")
    with pymupdf.open(tmp_path / "s.pdf") as doc:
        yield doc


def test_good_sample_passes(sample):
    assert document_problems(sample, POLICY, POLICIES) == []
    assert fact_problems(sample, [RULE]) == []


@pytest.mark.parametrize("change", [{"value": "5 days"}, {"value": "26 days"}, {"section": "1.9"}])
def test_wrong_value_or_section_fails(sample, change):
    assert fact_problems(sample, [RULE | change])


@pytest.mark.parametrize("change", [{"version": "9.9"}, {"owner": "Nobody"}, {"title": "Other"}, {"effective_date": "1999-01-01"}])
def test_wrong_title_detail_fails(sample, change):
    assert document_problems(sample, POLICY | change, POLICIES)


def test_blank_page_and_missing_label_fail(sample):
    sample.new_page()
    problems = " ".join(document_problems(sample, POLICY, POLICIES))
    assert "no readable text" in problems and "synthetic label" in problems


def test_section_reader_ignores_numbers_inside_sentences(sample):
    assert set(sections(sample)) == {"1", "1.1", "1.2", "1.3"}
    assert not contains("25 days", "5 days")


def test_gap_search_matches_words_not_fragments():
    assert mentions("relocation costs", "relocat*") and mentions("a company car is", "company car")
    assert not mentions("a company card is", "company car") and not mentions("an injury", "jury")


def test_readme_has_the_synthetic_label():
    assert LABEL in (SYNTHETIC / "README.md").read_text(encoding="utf-8")
