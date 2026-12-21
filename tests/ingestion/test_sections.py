"""T3: every block belongs to the right section."""

import re
from collections import Counter, defaultdict
from html import unescape
from pathlib import Path

import pytest

from policylens.ingestion.documents import (
    DATA,
    FETCH_COMMAND,
    Document,
    set1_documents,
    set2_documents,
)
from policylens.ingestion.read import Block, ReadResult
from policylens.ingestion.sections import (
    UNKNOWN,
    Entry,
    Section,
    add_missing_sections,
    find_sections,
    read_outline,
    split_number,
    starts_from_numbers,
    starts_from_outline,
)

SET1 = [d.doc_id for d in set1_documents()]
SET2 = [d.doc_id for d in set2_documents()]
NO_OUTLINE = "gsa-it-rules-of-behavior-2019"


@pytest.fixture
def result(read_results, doc_id):
    if doc_id not in read_results:
        pytest.skip(f"not in git; run: {FETCH_COMMAND}")
    return read_results[doc_id]


@pytest.fixture
def sections(result):
    return find_sections(result)


def parts(number):
    return tuple(map(int, number.split("."))) if number[0].isdigit() else None


@pytest.mark.parametrize("doc_id", SET1)
def test_set1_sections_match_the_source(sections, doc_id):
    source = (DATA / "synthetic" / "source" / f"{doc_id}.html").read_text(encoding="utf-8")
    headings = re.findall(r"<h2[^>]*>(.*?)</h2>", source, re.S)
    expected = [" ".join(unescape(re.sub("<[^>]+>", "", h)).split()) for h in headings]
    assert [f"{s.number}. {s.heading}" for s in sections if s.number != UNKNOWN] == expected
    # Only the title block comes before section 1.
    assert [s.number for s in sections].index("1") == len(sections) - len(expected) == 1


@pytest.mark.parametrize("doc_id", [d for d in SET2 if d != NO_OUTLINE])
def test_every_numbered_outline_entry_is_found(result, sections):
    wanted = Counter(n for e in read_outline(result.document.path) if (n := split_number(e.title)))
    assert wanted
    assert not wanted - Counter((s.number, s.heading) for s in sections)


def test_document_without_an_outline(read_results):
    numbers = [s.number for s in find_sections(read_results[NO_OUTLINE])]
    assert [n for n in numbers if n != UNKNOWN] == [str(n) for n in range(1, 12)]


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_references_are_unique(sections):
    assert [r for r, n in Counter(s.reference for s in sections).items() if n > 1] == []


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_no_block_is_lost_or_moved(result, sections):
    assert [b for s in sections for b in s.blocks] == result.blocks


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_no_number_is_skipped(sections):
    siblings = defaultdict(list)
    for section in sections:
        if number := parts(section.number):
            siblings[section.chapter, number[:-1]].append(number[-1])
    for place, numbers in siblings.items():
        assert numbers == list(range(numbers[0], numbers[-1] + 1)), place


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_no_text_sits_under_another_sections_number(sections):
    for section in sections:
        here = parts(section.number)
        for block in section.blocks if here else []:
            for line in block.text.splitlines() if block.kind != "table" else []:
                found = split_number(line.strip())
                number = parts(found[0]) if found else None
                if number and len(number) > 1:
                    assert number[: len(here)] == here, f"{section.reference}: {line[:60]}"


def test_time_and_leave_names_its_chapters(read_results):
    sections = find_sections(read_results["gsa-time-and-leave"])
    numbered = [s for s in sections if parts(s.number)]
    assert all(re.match(r"Chapter \d+: ", s.chapter) for s in numbered)
    assert len({s.chapter for s in numbered}) == 24


def test_chapter_whose_sections_are_missing_from_the_outline(read_results):
    sections = find_sections(read_results["gsa-time-and-leave"])
    chapter = [s for s in sections if s.chapter.startswith("Chapter 14:")]
    assert [s.number for s in chapter] == [UNKNOWN, "1", "2", "3"]
    assert "management has the discretion" in chapter[2].blocks[0].text


def test_handbook_inside_the_security_policy_is_separate(read_results):
    sections = find_sections(read_results["gsa-it-security-policy"])
    for section in sections:
        in_handbook = "Cybersecurity Handbook" in section.chapter
        assert {b.page >= 24 for b in section.blocks} == {in_handbook}


@pytest.mark.parametrize(
    "title, expected",
    [
        ("4. Booking leave", ("4", "Booking leave")),
        ("3.10. Mixed Tours.", ("3.10", "Mixed Tours")),
        ("1.2 Scope", ("1.2", "Scope")),
        ("Appendix B: References", ("Appendix B", "References")),
        ("1. Purpose. This Order sets out", ("1", "Purpose")),
        ("Purpose:", None),
        ("25 days of leave are allowed", ("25", "days of leave are allowed")),
    ],
)
def test_split_number(title, expected):
    assert split_number(title) == expected


def block(text, kind="text", page=1, top=100):
    return Block(page, kind, text, (72, top, 500, top + 10))


def test_only_numbers_that_fit_are_added():
    blocks = [
        block("4.1 Leave", "heading"),
        block("4.1.1 A paragraph directly under 4.1"),
        block("4.1.2 Training", "heading"),
        block("4.1.3 A paragraph that has moved past 4.1.2"),
        block("2. A list item that looks like a heading", "heading"),
        block("6. Another numbered list item"),
        block("5 Pay", "heading"),
    ]
    starts = {0: Section("4.1", "Leave"), 6: Section("5", "Pay")}
    add_missing_sections(starts, blocks)
    assert {i: s.number for i, s in starts.items()} == {0: "4.1", 2: "4.1.2", 3: "4.1.3", 6: "5"}


def test_outline_entry_that_cannot_be_found_stops_the_run():
    with pytest.raises(ValueError, match="page 1: '2. Missing'"):
        starts_from_outline([Entry(1, "2. Missing", 1, 100)], [block("1. Present", "heading")])


def test_numbers_must_continue_in_order():
    blocks = [block("1. Purpose. Text"), block("3. Skipped"), block("2. Scope. Text")]
    assert {i: s.heading for i, s in starts_from_numbers(blocks).items()} == {
        0: "Purpose",
        2: "Scope",
    }


def test_text_without_a_section_is_kept_as_unknown():
    document = Document(1, "sample", Path("sample.pdf"))
    blocks = [block("An opening line"), block("1. Purpose", "heading"), block("1.1 Text")]
    sections = find_sections(ReadResult(document, blocks, []))
    assert [(s.number, s.heading, len(s.blocks)) for s in sections] == [
        (UNKNOWN, UNKNOWN, 1),
        ("1", "Purpose", 2),
    ]
