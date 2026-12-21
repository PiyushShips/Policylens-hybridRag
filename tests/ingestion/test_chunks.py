"""T5: chunks are complete, belong to one section and keep tables readable."""

import re
from collections import Counter
from html import unescape

import pymupdf
import pytest

from policylens.ingestion.chunks import (
    MAX_WORDS,
    count_words,
    join_units,
    make_chunks,
    oversized,
    split_section,
    split_units,
)
from policylens.ingestion.documents import DATA, FETCH_COMMAND, set1_documents, set2_documents
from policylens.ingestion.read import PLAIN, Block
from policylens.ingestion.sections import UNKNOWN, find_sections, split_number

SET1 = [d.doc_id for d in set1_documents()]
SET2 = [d.doc_id for d in set2_documents()]


@pytest.fixture
def result(read_results, doc_id):
    if doc_id not in read_results:
        pytest.skip(f"not in git; run: {FETCH_COMMAND}")
    return read_results[doc_id]


@pytest.fixture
def chunks(result):
    return make_chunks(result)


def words(text):
    return re.findall(r"[^\W_]+", text.lower())


def source(doc_id):
    return (DATA / "synthetic" / "source" / f"{doc_id}.html").read_text(encoding="utf-8")


def plain(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_every_field_is_filled_in(chunks, doc_id):
    assert chunks
    for chunk in chunks:
        assert all(value not in ("", None) for value in vars(chunk).values()), chunk.chunk_id
        if doc_id in SET1:
            assert UNKNOWN not in vars(chunk).values(), chunk.chunk_id


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_chunk_ids_are_unique(chunks):
    assert [i for i, n in Counter(c.chunk_id for c in chunks).items() if n > 1] == []


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_chunks_are_within_the_limit(chunks):
    # No paragraph or row in these documents is over the limit, so nothing may be.
    assert oversized(chunks) == []


@pytest.mark.parametrize("doc_id", SET1 + SET2)
def test_no_words_are_lost_or_reordered_into_another_section(result, chunks):
    everything = Counter(words(" ".join(b.text for b in result.blocks)))
    kept = Counter(words(" ".join(c.text for c in chunks)))
    # Repeated column headings may only appear more or less often, never vanish.
    assert {w for w in everything if w not in kept} == set()
    assert (everything - kept).total() <= 0.01 * everything.total()


@pytest.mark.parametrize("doc_id", SET1)
def test_set1_sections_all_have_chunks(chunks, doc_id):
    headings = [plain(h) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", source(doc_id), re.S)]
    assert list(dict.fromkeys(f"{c.section}. {c.heading}" for c in chunks)) == headings


@pytest.mark.parametrize("doc_id", SET1)
def test_set1_chunks_have_one_section(chunks):
    for chunk in chunks:
        letter = chunk.section.removeprefix("Appendix ")
        for line in chunk.text.splitlines():
            if heading := re.match(r"(\d+|Appendix [A-Z])\. [A-Z]", line):
                assert heading[1] == chunk.section, line
            if paragraph := re.match(r"(\d+|[A-Z])\.\d+ ", line):
                assert paragraph[1] == letter, line


@pytest.mark.parametrize("doc_id", SET1)
def test_title_block_is_in_section_1(chunks):
    first = chunks[0]
    assert first.section == "1"
    assert first.text.startswith(first.title)
    assert "Owner" in first.text and first.version in first.text
    assert not any("Policy number" in c.text for c in chunks[1:])


@pytest.mark.parametrize("doc_id", SET2)
def test_set2_chunks_have_one_section(chunks):
    """Only the section's own number, or the bare heading above it, may appear."""
    for chunk in chunks:
        if not chunk.section[0].isdigit():
            continue
        for line in chunk.text.splitlines():
            found = split_number(line.strip()) if not line.startswith("|") else None
            if found and "." in found[0]:
                inside = f"{found[0]}.".startswith(f"{chunk.section}.")
                above = f"{chunk.section}.".startswith(f"{found[0]}.")
                assert inside or above, f"{chunk.chunk_id}: {line[:60]}"


@pytest.mark.parametrize("doc_id", SET1)
def test_set1_page_numbers(result, chunks):
    with pymupdf.open(result.document.path) as pdf:
        pages = [" ".join(words(page.get_text(flags=PLAIN))) for page in pdf]
    for chunk in chunks:
        text = [w for w in words(chunk.text)]
        assert 1 <= chunk.first_page <= chunk.last_page <= len(pages)
        assert " ".join(text[:4]) in pages[chunk.first_page - 1], chunk.chunk_id
        assert " ".join(text[-4:]) in pages[chunk.last_page - 1], chunk.chunk_id


@pytest.mark.parametrize("doc_id", SET1)
def test_set1_table_rows_keep_their_column_headings(chunks, doc_id):
    for table in re.findall(r"<table.*?</table>", source(doc_id), re.S):
        header, *rows = [
            [plain(cell) for cell in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)]
            for row in re.findall(r"<tr.*?</tr>", table, re.S)
        ]
        for row in rows:
            line = f"|{'|'.join(row)}|"
            homes = [c for c in chunks if line in c.text.splitlines()]
            assert homes, f"row not found: {line}"
            for chunk in homes:
                lines = chunk.text.splitlines()
                assert f"|{'|'.join(header)}|" in lines[: lines.index(line)]


def test_real_table_that_crosses_pages_keeps_its_headings(read_results):
    chunks = make_chunks(read_results["gsa-maintaining-discipline"])
    parts = [c for c in chunks if c.section == "16"]
    assert len(parts) > 1
    for part in parts:
        assert "|1st Offense|2nd Offense|3rd Offense|" in part.text
    # Page 16 starts with the last word of a row from page 15.
    home = next(c for c in parts if "\n|absence.|" in c.text)
    assert "obtaining approval for|Warning notice to removal|" in home.text


def block(text, kind="text", page=1):
    return Block(page, kind, text, (0, 0, 1, 1))


HEADER = "|Item|Limit|\n|---|---|"


def test_sample_table_across_a_page():
    units = split_units(
        [
            block(f"{HEADER}\n|Hotel|140|", "table"),
            block("|Meals|35|\n|---|---|\n|Taxi|20|", "table", page=2),
        ]
    )
    assert join_units(units) == f"{HEADER}\n|Hotel|140|\n|Meals|35|\n|Taxi|20|"
    assert [u.page for u in units] == [1, 2, 2]


def test_table_that_continues_after_a_footnote():
    footnote = block("* Set by law")
    first = block(f"{HEADER}\n|Hotel in|140|", "table")
    second = block("|the city||\n|---|---|\n|Taxi|20|", "table", page=2)
    parts = split_section(split_units([first, footnote, second]))
    assert [join_units(p) for p in parts] == [
        f"{HEADER}\n|Hotel in|140|\n\n* Set by law\n\n{HEADER}\n|the city||\n|Taxi|20|"
    ]
    # With a heading in between, or anything above it on the page, it's a new table.
    for between in (block("Taxis", "heading"), block("Taxi limits:", page=2)):
        units = split_units([first, between, second])
        assert units[-1].header == "|the city||\n|---|---|"


def test_repeated_headings_on_the_next_page_are_not_a_row():
    first, second = f"{HEADER}\n|Hotel|140|", f"{HEADER}\n|Taxi|20|"
    units = split_units([block(first, "table"), block(second, "table", page=2)])
    assert join_units(units) == f"{HEADER}\n|Hotel|140|\n|Taxi|20|"


def test_separate_tables_keep_their_own_headings():
    other = "|Role|Days|\n|---|---|\n|Intern|10|"
    units = split_units([block(f"{HEADER}\n|Hotel|140|", "table"), block(other, "table")])
    assert join_units(units) == f"{HEADER}\n|Hotel|140|\n\n{other}"


def test_long_table_repeats_its_headings():
    rows = "\n".join(f"|item {n} {'word ' * 48}|{n}|" for n in range(20))
    parts = split_section(split_units([block(f"{HEADER}\n{rows}", "table")]))
    assert len(parts) > 1
    for part in parts:
        assert join_units(part).startswith(HEADER)
        assert count_words(join_units(part)) <= MAX_WORDS


def test_long_table_repeats_the_heading_above_it():
    rows = "\n".join(f"|item {n} {'word ' * 48}|{n}|" for n in range(20))
    blocks = [block("For Guam", "heading"), block(f"{HEADER}\n{rows}", "table")]
    parts = [join_units(p) for p in split_section(split_units(blocks))]
    assert len(parts) > 1
    assert all(p.startswith(f"For Guam\n\n{HEADER}") for p in parts)
    assert all(p.count("For Guam") == 1 and count_words(p) <= MAX_WORDS for p in parts)


def test_split_holiday_table_names_its_territory(read_results):
    chunks = make_chunks(read_results["gsa-time-and-leave"])
    last = [c for c in chunks if c.section == "Appendix B"][-1]
    assert last.text.startswith("For the Virgin Islands\n\n|Date|Authority|Name|")


def test_long_section_splits_between_paragraphs():
    paragraphs = [f"{n} " + "word " * 149 for n in range(5)]
    blocks = [block(p) for p in paragraphs]
    blocks.insert(2, block("A small heading", "heading"))
    parts = [join_units(p) for p in split_section(split_units(blocks))]
    assert [p.split()[0] for p in parts] == ["0", "A", "4"]
    assert not any(p.rstrip().endswith("heading") for p in parts)


def test_a_single_long_paragraph_is_kept_whole():
    parts = split_section(split_units([block("short"), block("word " * 500), block("end")]))
    assert [count_words(join_units(p)) for p in parts] == [1, 500, 1]


def test_oversized_chunks_are_listed(read_results):
    from dataclasses import replace

    chunk = make_chunks(read_results["HR-01"])[0]
    long = replace(chunk, chunk_id="long", text="word " * (MAX_WORDS + 1))
    assert oversized([chunk, long]) == ["long"]


def test_headings_without_text_join_the_section_below(read_results):
    result = read_results["gsa-time-and-leave"]
    chunks = make_chunks(result)
    first = next(c for c in chunks if c.chapter.startswith("Chapter 1:") and c.section == "3.1")
    assert first.text.startswith("3. Responsibilities.\n\n3.1. Supervisor Responsibilities.")
    assert len({c.chapter for c in chunks}) == len({s.chapter for s in find_sections(result)})
