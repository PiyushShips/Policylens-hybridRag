"""Turn a document's sections into chunks that carry everything a citation needs.

A chunk is one whole section. A section over the word limit is split between
paragraphs or table rows, and a split table repeats its title and column headings.
"""

import re
from dataclasses import dataclass, replace

from .details import read_details
from .read import Block, ReadResult
from .sections import UNKNOWN, Section, find_sections

MAX_WORDS = 400

SEPARATOR = re.compile(r"\|(?:-+\|)+")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    set: int
    doc_id: str
    doc_number: str
    title: str
    version: str
    effective_date: str
    status: str
    chapter: str
    section: str
    heading: str
    first_page: int
    last_page: int
    text: str


@dataclass(frozen=True)
class Unit:
    """The smallest piece that is never split: a paragraph or a table row."""

    page: int
    text: str
    header: str = ""  # column headings, for a table row
    table: int = 0  # which table the row belongs to
    label: str = ""  # the heading directly above that table
    keep_with_next: bool = False
    keep_with_previous: bool = False


def count_words(text: str) -> int:
    lines = [line for line in text.splitlines() if not SEPARATOR.fullmatch(line)]
    return len(re.findall(r"[^\s|]+", "\n".join(lines)))


def table_units(
    block: Block, table: int, continued_header: str = "", label: str = ""
) -> list[Unit]:
    """Split a table into rows. A continued table takes its column headings from
    the page before, because the parser mistakes its first row for headings."""
    header, separator, *rows = block.text.splitlines()
    first_is_rest_of_row = False
    if continued_header:
        original = continued_header.splitlines()[0]
        if header != original:
            rows = [header, *rows]
            # A row cut by the page break carries on in lower case or an empty cell.
            first_is_rest_of_row = bool(re.match(r"\|(?:\||[a-z])", header))
        header = original
    header = f"{header}\n{separator}"
    return [
        Unit(
            block.page, row, header, table, label, keep_with_previous=first_is_rest_of_row and not i
        )
        for i, row in enumerate(rows)
    ]


def _continued_table(blocks: list[Block], index: int) -> int | None:
    """Find the table on the page before that this one carries on from, if any.

    They must be next to each other and have the same number of columns. One
    footnote between them is allowed when this table is first on its page.
    """
    here = blocks[index]
    for back in (1, 2):
        before = blocks[index - back] if index >= back else None
        if before is None or before.page != here.page - 1 or before.kind == "heading":
            return None
        if before.kind == "table":
            same_columns = before.text.splitlines()[1] == here.text.splitlines()[1]
            return index - back if same_columns else None
    return None


def reprinted_headings(blocks: list[Block]) -> list[str]:
    """Column headings that a PDF prints again where a table continues."""
    found = []
    for index, block in enumerate(blocks):
        source = _continued_table(blocks, index) if block.kind == "table" else None
        if source is not None:
            heading = block.text.splitlines()[0]
            if heading == blocks[source].text.splitlines()[0]:
                found.append(heading)
    return found


def split_units(blocks: list[Block]) -> list[Unit]:
    units, table, header, label = [], 0, "", ""
    for index, block in enumerate(blocks):
        if block.kind != "table":
            units.append(Unit(block.page, block.text, keep_with_next=block.kind == "heading"))
            continue
        source = _continued_table(blocks, index)
        if source is None:
            table += 1
            label = units[-1].text if units and units[-1].keep_with_next else ""
        rows = table_units(block, table, header if source is not None else "", label)
        if not rows:  # only column headings
            rows = [Unit(block.page, block.text)]
        elif rows[0].keep_with_previous and source == index - 2:
            units[-1] = replace(units[-1], keep_with_previous=True)  # the footnote
        header = rows[0].header or block.text
        units += rows
    return units


def join_units(units: list[Unit]) -> str:
    text, table = "", 0
    for unit in units:
        if unit.table and unit.table == table:
            text += f"\n{unit.text}"
        else:
            start = f"{unit.header}\n{unit.text}" if unit.table else unit.text
            if unit.label and not text:  # a split table says again what it is
                start = f"{unit.label}\n\n{start}"
            text += f"\n\n{start}" if text else start
        table = unit.table
    return text


def split_section(units: list[Unit]) -> list[list[Unit]]:
    """Fill each part up to the word limit, keeping headings with what follows."""
    groups: list[list[Unit]] = []
    for unit in units:
        if groups and (groups[-1][-1].keep_with_next or unit.keep_with_previous):
            groups[-1].append(unit)
        else:
            groups.append([unit])

    parts: list[list[Unit]] = []
    for group in groups:
        if parts and count_words(join_units(parts[-1] + group)) <= MAX_WORDS:
            parts[-1] += group
        else:
            parts.append(list(group))
    return parts


def _is_only_a_heading(section: Section) -> bool:
    if len(section.blocks) != 1:
        return False
    block = section.blocks[0]
    return block.kind == "heading" or block.text.rstrip(".: ").endswith(section.heading)


def _is_below(section: Section, parent: Section) -> bool:
    if section.chapter != parent.chapter:
        return False
    is_chapter_title = parent.number == UNKNOWN and parent.heading == parent.chapter
    return is_chapter_title or section.number.startswith(f"{parent.number}.")


def join_headings(sections: list[Section], document_set: int) -> list[Section]:
    """Give a heading with no text of its own to the first section below it, and
    the Set 1 title block to section 1 (spec decision 5)."""
    joined, waiting = [], []
    for index, section in enumerate(sections):
        following = sections[index + 1] if index + 1 < len(sections) else None
        is_title_block = document_set == 1 and index == 0 and section.number == UNKNOWN
        if following and (
            is_title_block or (_is_only_a_heading(section) and _is_below(following, section))
        ):
            waiting += section.blocks
        else:
            joined.append(replace(section, blocks=waiting + section.blocks))
            waiting = []
    return joined


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "-", text.lower()).strip("-")


def section_id(section: Section) -> str:
    chapter = re.match(r"Chapter \d+", section.chapter)
    parts = [chapter[0] if chapter else section.chapter] if section.chapter != "none" else []
    if section.number != UNKNOWN:
        parts.append(section.number)
    else:
        parts.append("opening" if section.heading == UNKNOWN else section.heading)
    return ":".join(_slug(part) for part in parts)


def make_chunks(result: ReadResult) -> list[Chunk]:
    document, details = result.document, read_details(result)
    chunks = []
    for section in join_headings(find_sections(result), document.set):
        for part, units in enumerate(split_section(split_units(section.blocks)), start=1):
            chunks.append(
                Chunk(
                    chunk_id=f"{document.doc_id}:{section_id(section)}:{part}",
                    set=document.set,
                    doc_id=document.doc_id,
                    **vars(details),
                    chapter=section.chapter,
                    section=section.number,
                    heading=section.heading,
                    first_page=units[0].page,
                    last_page=units[-1].page,
                    text=join_units(units),
                )
            )
    return chunks


def oversized(chunks: list[Chunk]) -> list[str]:
    """Chunks over the limit, which can only be one paragraph or row."""
    return [chunk.chunk_id for chunk in chunks if count_words(chunk.text) > MAX_WORDS]
