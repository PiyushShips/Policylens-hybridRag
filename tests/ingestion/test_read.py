"""T2: PDFs become clean blocks, without losing policy text."""

import csv
import re
from collections import Counter

import pymupdf
import pytest

from policylens.ingestion.documents import (
    DATA,
    FETCH_COMMAND,
    set1_documents,
    set2_documents,
)
from policylens.ingestion.read import (
    PAGE_NUMBER,
    PLAIN,
    Block,
    clean_text,
    find_contents,
    find_margin_text,
    restore_hyphens,
)

SET1 = [d.doc_id for d in set1_documents()]
SET2 = [d.doc_id for d in set2_documents()]
MISSED_DATES = [
    "HR-01-OLD", "HR-03", "HR-08", "HR-12", "HR-15", "IT-01",
    "IT-03-OLD", "IT-04", "IT-06-OLD", "IT-09", "IT-11",
]  # fmt: skip
MISSED_HEADINGS = {
    "HR-02": "4. Medical certificates",
    "HR-07": "5. Conflicts of interest",
    "HR-15": "6. Checks and offers",
}
# Everything GSA repeats in its margins. Anything else removed there needs a look.
GSA_MARGINS = {
    "Access Control (AC)",
    "CIO #.#B CHGE #",
    "CIO #.#R",
    "CIO-IT Security-#-#, Revision #",
    "GSA Cybersecurity Handbook",
    "Identification and Authentication (IA)",
    "U.S. General Services Administration",
}


@pytest.fixture
def result(read_results, doc_id):
    if doc_id not in read_results:
        pytest.skip(f"not in git; run: {FETCH_COMMAND}")
    return read_results[doc_id]


def words(text):
    return Counter(re.findall(r"[^\W_]+", text.lower()))


def page_words(blocks, page):
    return words(" ".join(b.text for b in blocks if b.page == page))


@pytest.mark.parametrize("doc_id", MISSED_DATES)
def test_dates_the_parser_missed_are_recovered(result, doc_id):
    with (DATA / "synthetic" / "reference" / "policies.csv").open(encoding="utf-8") as f:
        dates = {row["policy_id"]: row["effective_date"] for row in csv.DictReader(f)}
    assert f"Effective date: {dates[doc_id]}" in [b.text for b in result.blocks if b.page == 1]


@pytest.mark.parametrize("doc_id", MISSED_HEADINGS)
def test_headings_the_parser_missed_are_recovered(result, doc_id):
    assert MISSED_HEADINGS[doc_id] in [b.text for b in result.blocks if b.kind == "heading"]


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_words_are_kept(result):
    total = missing = 0
    removed = [r.block for r in result.removed]
    with pymupdf.open(result.document.path) as pdf:
        for number, page in enumerate(pdf, start=1):
            text = page.get_text(flags=PLAIN).replace("\u200b", "")
            wanted = words(text) - page_words(removed, number)
            lost = wanted - page_words(result.blocks, number)
            total += wanted.total()
            missing += lost.total()
            # A small page can lose a lot without moving the total.
            assert lost.total() <= max(10, 0.05 * wanted.total()), f"page {number}: {lost}"
    assert 1 - missing / total >= 0.99


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_repeated_text_is_gone(result):
    for block in result.blocks:
        assert "Synthetic policies for a fictional company" not in block.text
        assert "Docusign Envelope ID" not in block.text
        assert not re.search(r"Page \d+ of \d+", block.text)
        assert not PAGE_NUMBER.fullmatch(block.text)
        assert not re.search(r"\.{8}", block.text), "contents entry"
        assert not re.fullmatch("table of contents", block.text, re.I)
        assert not re.search(r"\]\(http|</?u>|<br>|\*\*", block.text), "leftover styling"


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_only_expected_text_is_removed(result, doc_id):
    for removed in result.removed:
        text = " ".join(removed.block.text.split())
        if removed.reason == "page number":
            assert PAGE_NUMBER.fullmatch(text)
        elif removed.reason == "contents":
            assert doc_id in SET2
            assert re.fullmatch("table of contents", text, re.I) or removed.block.kind == "table"
        elif doc_id in SET1:
            assert re.fullmatch(
                rf"The Company \| .+|{doc_id} v[\d.]+|Page \d+ of \d+"
                r"|Synthetic policies for a fictional company\. .+",
                text,
            )
        else:
            assert text.startswith("Docusign Envelope ID") or (
                re.sub(r"\d+", "#", text) in GSA_MARGINS
            )


def test_split_table_rows_are_repaired(read_results):
    """Each category keeps its own rules. Page 3 opens with the rest of "Privacy"."""
    blocks = read_results["gsa-it-rules-of-behavior-2019"].blocks
    rows = [r for b in blocks if b.kind == "table" for r in b.text.splitlines()]
    personal = next(r for r in rows if r.startswith("|Personal Use|"))
    assert all(f"({n})" in personal for n in (1, 2, 3))
    assert "These rules only apply to personal devices being used" in "\n".join(rows)
    assert [r[:20] for r in rows if r.startswith("||")] == ["||(2) Protect Person"]


def test_contents_pages_are_found(read_results):
    found = {
        doc_id: sorted({r.block.page for r in result.removed if r.reason == "contents"})
        for doc_id, result in read_results.items()
    }
    expected = {
        "gsa-telework": [3],
        "gsa-time-and-leave": [3, 4, 5, 6, 7],
        "gsa-maintaining-discipline": [3],
        "gsa-grievance-procedures": [3],
        "gsa-performance-appraisal": [7],
        "gsa-it-security-policy": [3, 4, 25, 26],
        "gsa-access-control": [5],
        "gsa-identification-authentication": [5],
    }
    assert {k: v for k, v in found.items() if v} == {
        k: v for k, v in expected.items() if k in read_results
    }


def block(page, text, top, kind="text"):
    return Block(page, kind, text, (72, top, 500, top + 10))


def test_margin_text_must_repeat_or_be_a_page_number():
    blocks = [
        block(1, "Policy v1", 30),
        block(1, "A one-off line in the margin", 740, "page-footer"),
        block(1, "Same words in the body", 300),
        block(1, "7", 750),
        block(2, "Policy v2", 31),
        block(2, "Same words in the body", 300),
    ]
    assert find_margin_text(blocks, [792, 792]) == {
        0: "repeated",
        3: "page number",
        4: "repeated",
    }


def test_text_after_the_contents_is_kept():
    blocks = [
        block(1, "Table of Contents", 80, "heading"),
        block(1, "|1. Purpose|4|\n|---|---|\n|2. Scope|5|", 100, "table"),
        block(1, "Note: links work only on the intranet.", 300),
        block(2, "|Leave|25|\n|---|---|\n|Sick|10|", 100, "table"),
    ]
    assert find_contents(blocks, {}) == {0: "contents", 1: "contents"}


@pytest.mark.parametrize(
    "markdown, kind, expected",
    [
        ("## **4. Booking leave** \n\n", "heading", "4. Booking leave"),
        ("- 3.4.1. Be dependable", "list", "3.4.1. Be dependable"),
        ("- Fines and penalties", "list", "- Fines and penalties"),
        ("see <u>[the order](https://example.com/a)</u>.", "text", "see the order."),
        ("[as in the [Matrix].](https://example.com/a)", "text", "as in the [Matrix]."),
        ("[14 days] after", "text", "[14 days] after"),
        ("|**UK**|a<br>b|", "table", "|UK|a b|"),
        ("use _italics_ but keep file_name_here", "text", "use italics but keep file_name_here"),
    ],
)
def test_clean_text(markdown, kind, expected):
    assert clean_text(markdown, kind) == expected


def test_hyphens_are_restored_only_where_dropped():
    page = "see AC-\n19 and re-\nsign, but resign stays"
    assert restore_hyphens("see AC19 and resign", page) == "see AC-19 and resign"
