"""T6: the text-kept measure excludes reprinted headings and nothing else."""

from dataclasses import replace

from policylens.ingestion.chunks import make_chunks, reprinted_headings
from policylens.ingestion.read import Block
from policylens.ingestion.report import dropped_headings, missing_words

ROW = "|Hotel|140|"
HEADING = "|Item|Limit|"


def table(page, *rows):
    return Block(page, "table", "\n".join([rows[0], "|---|---|", *rows[1:]]), (0, 0, 1, 1))


def test_only_headings_printed_again_on_the_next_page_count():
    assert reprinted_headings([table(1, HEADING, ROW), table(2, HEADING, ROW)]) == [HEADING]
    assert reprinted_headings([table(1, HEADING, ROW), table(2, "|Taxi|20|", ROW)]) == []
    assert reprinted_headings([table(1, HEADING, ROW), table(1, HEADING, ROW)]) == []


def test_dropped_headings_are_counted_exactly(read_results):
    result = read_results["gsa-it-rules-of-behavior"]
    chunks = make_chunks(result)
    heading = "|Category|Rules of Behavior|"
    printed = sum(b.text.startswith(heading) for b in result.blocks)
    in_chunks = sum(c.text.count(heading) for c in chunks)
    assert dict(dropped_headings(result, chunks)) == {heading: printed - in_chunks}


def test_other_missing_text_still_counts(read_results):
    """Losing real text must show, even in the document with dropped headings."""
    result = read_results["gsa-it-rules-of-behavior"]
    chunks = make_chunks(result)
    _, before = missing_words(result, chunks)
    lost = "Safety"
    where = next(i for i, c in enumerate(chunks) if lost in c.text)
    chunks[where] = replace(chunks[where], text=chunks[where].text.replace(lost, "", 1))
    _, after = missing_words(result, chunks)
    assert after == before + 1
