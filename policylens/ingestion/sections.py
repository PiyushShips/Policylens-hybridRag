"""Decide which section each block of a document belongs to.

A PDF's own outline is the best guide, so it's used when it lists numbered sections.
Otherwise numbered headings are used (Set 1), or numbers that continue in order.
See docs/decisions/001-finding-sections.md.
"""

import re
from dataclasses import dataclass, field

import pymupdf

from .read import Block, ReadResult

UNKNOWN = "unknown"
NO_CHAPTER = "none"
MAX_HEADING_WORDS = 12  # a longer opening sentence is text, not a heading

CHAPTER = re.compile(r"Chapter \d+\b")
APPENDIX = re.compile(r"(Appendix [A-Z])[.:]\s*(\S.*)")
NUMBERED = re.compile(r"(\d+(?:\.\d+)*)\.?\s+(\S.*)")
TOP_LEVEL = re.compile(r"(\d+)\.\s+([A-Z].*)")


@dataclass
class Section:
    number: str = UNKNOWN  # "3.1", "Appendix A" or "unknown"
    heading: str = UNKNOWN
    chapter: str = NO_CHAPTER
    blocks: list[Block] = field(default_factory=list)

    @property
    def reference(self) -> tuple[str, str]:
        """What identifies the section within its document."""
        return self.chapter, self.heading if self.number == UNKNOWN else self.number


@dataclass(frozen=True)
class Entry:
    """One line of a PDF's outline."""

    level: int
    title: str
    page: int
    top: float


def tidy(text: str) -> str:
    return " ".join(text.replace("\u200b", " ").split())


def split_number(title: str) -> tuple[str, str] | None:
    """Split "3.1. Overtime. It is paid..." into ("3.1", "Overtime")."""
    match = APPENDIX.match(title) or NUMBERED.match(title)
    if not match:
        return None
    # In some documents the heading runs straight into the first paragraph.
    heading = re.split(r"(?<=[a-z)])\.\s+(?=[A-Z])", match[2])[0]
    return match[1], heading.rstrip(".: ")


def short_heading(heading: str) -> str:
    return heading if len(heading.split()) <= MAX_HEADING_WORDS else UNKNOWN


def read_outline(path) -> list[Entry]:
    with pymupdf.open(path) as pdf:
        entries = [
            Entry(level, tidy(title), page, place["to"].y if "to" in place else 0)
            for level, title, page, place in pdf.get_toc(simple=False)
        ]
    return [entry for entry in entries if entry.title]


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def find_block(entry: Entry, blocks: list[Block]) -> int | None:
    """Find the block that starts with an outline entry's words, on the entry's page."""
    title = _letters(entry.title)
    matches = [
        index
        for index, block in enumerate(blocks)
        if block.page == entry.page
        and (words := _letters(block.text))
        and (words.startswith(title) or (block.kind == "heading" and title.startswith(words)))
    ]
    return min(matches, key=lambda i: abs(blocks[i].bbox[1] - entry.top), default=None)


def _first_block_at(entry: Entry, blocks: list[Block]) -> int | None:
    for index, block in enumerate(blocks):
        if (block.page, block.bbox[3]) >= (entry.page, entry.top):
            return index
    return None


def starts_from_outline(outline: list[Entry], blocks: list[Block]) -> dict[int, Section]:
    """Map the first block of each section to the section."""
    starts, chapter, used, parents = {}, NO_CHAPTER, set(), []
    for entry in outline:
        parents = [p for p in parents if p.level < entry.level] + [entry]
        if CHAPTER.match(entry.title):
            chapter = entry.title
            index = find_block(entry, blocks)
            if index is not None:
                starts[index] = Section(heading=chapter, chapter=chapter)
            continue
        found = split_number(entry.title)
        if not found:
            continue
        number, heading = found
        if number.startswith("Appendix"):
            chapter = NO_CHAPTER
        elif (chapter, number) in used:
            # Numbering has restarted, so a second document begins inside this PDF.
            part = next((p for p in reversed(parents[:-1]) if not split_number(p.title)), None)
            if part and part.title != chapter:
                chapter = part.title
                index = _first_block_at(part, blocks)
                starts.setdefault(index, Section(heading=chapter, chapter=chapter))
        used.add((chapter, number))
        index = find_block(entry, blocks)
        if index is None:
            raise ValueError(f"outline entry not found on page {entry.page}: {entry.title!r}")
        starts[index] = Section(number, heading, chapter)
    return starts


def _order(number: str) -> tuple[int, ...] | None:
    """Turn "3.10" into (3, 10), so that it sorts after 3.9."""
    return tuple(map(int, number.split("."))) if number[0].isdigit() else None


def add_missing_sections(starts: dict[int, Section], blocks: list[Block]) -> None:
    """Add numbered sections that the outline left out.

    A number only counts if it fits between the sections around it, which rules out
    ordinary numbered lists. A paragraph such as "4.1.2 Leave is..." starts a section
    only when it follows 4.1.1, because its text would otherwise be cited as 4.1.1.
    Directly under 4.1, it stays in the text of 4.1.
    """
    known = sorted(starts)
    current = None
    for index, block in enumerate(blocks):
        if index in starts:
            current = starts[index]
            continue
        found = split_number(tidy(block.text)) if block.kind != "table" else None
        if not current or not found or not (here := _order(found[0])):
            continue
        if current.number == UNKNOWN:
            previous = (0,)  # directly after a chapter title
        elif not (previous := _order(current.number)):
            continue  # inside an appendix
        after = next((starts[i] for i in known if i > index), None)
        same_chapter = after and after.chapter == current.chapter
        following = _order(after.number) if same_chapter else None
        if here <= previous or (following and here >= following):
            continue
        number, heading = found
        if block.kind != "heading":
            if len(here) == 1 or here[: len(previous)] == previous:
                continue
            heading = short_heading(heading)
        current = starts[index] = Section(number, heading, current.chapter)


def starts_from_headings(blocks: list[Block]) -> dict[int, Section]:
    """Numbered headings, as in Set 1."""
    starts = {}
    for index, block in enumerate(blocks):
        if block.kind == "heading" and (found := split_number(tidy(block.text))):
            starts[index] = Section(*found)
    return starts


def starts_from_numbers(blocks: list[Block]) -> dict[int, Section]:
    """Top-level numbers that continue in order: 1, 2, 3 and so on."""
    starts = {}
    for index, block in enumerate(blocks):
        match = TOP_LEVEL.match(tidy(block.text)) if block.kind != "table" else None
        if match and int(match[1]) == len(starts) + 1:
            number, heading = split_number(match[0])
            starts[index] = Section(number, short_heading(heading))
    return starts


def add_unlisted_chapters(starts: dict[int, Section], blocks: list[Block]) -> None:
    """Number the sections of a chapter when the outline lists only its title."""
    known = sorted(starts)
    for index, end in zip(known, [*known[1:], len(blocks)]):
        title, after = starts[index], starts.get(end)
        if title.number != UNKNOWN or (after and after.chapter == title.chapter):
            continue
        for offset, section in starts_from_numbers(blocks[index + 1 : end]).items():
            section.chapter = title.chapter
            starts[index + 1 + offset] = section


def find_sections(result: ReadResult) -> list[Section]:
    """Split a document into sections. Every block ends up in exactly one."""
    blocks = result.blocks
    if result.document.set == 1:
        starts = starts_from_headings(blocks)
    else:
        outline = read_outline(result.document.path)
        numbered = any(split_number(entry.title) for entry in outline)
        if numbered:
            starts = starts_from_outline(outline, blocks)
            add_unlisted_chapters(starts, blocks)
            add_missing_sections(starts, blocks)
        else:
            starts = starts_from_numbers(blocks)

    first = min(starts, default=len(blocks))
    if result.document.set == 2:
        # Headings such as "Purpose" on the opening pages have no number.
        for index, block in enumerate(blocks[:first]):
            if block.kind == "heading":
                starts[index] = Section(heading=tidy(block.text).rstrip(": "))

    sections = []
    for index, block in enumerate(blocks):
        if index in starts:
            sections.append(starts[index])
        elif not sections:
            sections.append(Section())
        sections[-1].blocks.append(block)
    return sections
