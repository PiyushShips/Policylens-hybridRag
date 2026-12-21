"""Read a policy PDF into clean blocks of text, each with its page and position.

pymupdf4llm labels every block, but its labels aren't always right and it sometimes
returns an empty block where the page has text. Both are handled here. Everything
that gets removed is kept in a list, so it can be checked.
"""

import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import pymupdf
import pymupdf4llm

from .documents import Document, check_documents

WORKERS = 4
TOP_MARGIN = 62  # points from the top or bottom of the page
BOTTOM_MARGIN = 95
SAME_PLACE = 5  # how far repeated text may move between pages, in points

PLAIN = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES
KINDS = {"section-header": "heading", "title": "heading", "list-item": "list"}
PAGE_NUMBER = re.compile(r"(\d+|[ivxlc]+)", re.I)
CONTENTS_TITLE = re.compile(r"(table of )?contents", re.I)
CONTENTS_ENTRY = re.compile(r"(\d+|\b[ivxlc]+)$")
NUMBERING = r"(?:\d+(?:\.\d+)*[.)]?|\(?[A-Za-z][.)]|[A-Z]\.\d+|\(\d+\)|[ivxlc]+[.)])\s"


@dataclass(frozen=True)
class Block:
    page: int  # from 1
    kind: str  # heading, text, list, table, picture, ...
    text: str
    bbox: tuple[float, float, float, float]


@dataclass(frozen=True)
class Removed:
    block: Block
    reason: str  # "repeated", "page number" or "contents"


@dataclass(frozen=True)
class ReadResult:
    document: Document
    blocks: list[Block]
    removed: list[Removed]


def drop_links(text: str) -> str:
    """Turn [words](address) into words, even when the words contain brackets."""
    while link := re.search(r"\]\((?:https?:|mailto:)[^\s)]*\)", text):
        depth, start = 1, link.start()
        while depth and start:
            start -= 1
            depth += {"]": 1, "[": -1}.get(text[start], 0)
        before = text[: link.start()]
        if not depth:
            before = before[:start] + before[start + 1 :]
        text = before + text[link.end() :]
    return text


def restore_hyphens(text: str, page_text: str) -> str:
    """Put back hyphens the parser drops at line ends, such as "AC-19" read as "AC19"."""
    for first, second in set(re.findall(r"(\w+)[-\u2010\u2011] ?\n(\w+)", page_text)):
        joined = first + second
        if not re.search(rf"\b{joined}\b", page_text):
            text = re.sub(rf"\b{joined}\b", f"{first}-{second}", text)
    return text


def clean_text(markdown: str, kind: str) -> str:
    """Drop links and styling, but keep lists and tables as Markdown."""
    text = re.sub(r"<!--.*?-->", "", markdown)
    text = drop_links(text)
    text = re.sub(r"</?(?:u|mark|sup|sub)>", "", text)
    text = text.replace("<br>", " " if kind == "table" else "\n")
    text = text.replace("**", "").replace("\u200b", "").replace("\xa0", " ")
    text = re.sub(r"(?<!\w)_(?=[^\s_])([^_\n]*?[^\s_])_(?!\w)", r"\1", text)
    if kind == "heading":
        text = re.sub(r"^#+\s*", "", text.strip())
    # The parser puts a bullet in front of some paragraphs that have their own number.
    text = re.sub(rf"^(\s*)- (?={NUMBERING})", r"\1", text, flags=re.M)
    lines = [re.sub(r"(?<=\S)[ \t]+", " ", line).rstrip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line.strip()).strip()


def _characters(text: str) -> Counter:
    return Counter(re.sub(r"[\W_]", "", text))


def repair_table(text: str, area: pymupdf.Rect, page: pymupdf.Page) -> str:
    """Reread a table whose first cells are blank because the parser split its rows.

    PyMuPDF's own table finder follows the drawn lines. Its version is used only if
    it has the same characters and columns, and fewer blank first cells.
    """

    def blanks(table):
        return sum(line.startswith("||") for line in table.splitlines())

    lines = text.splitlines()
    if len(lines) < 3 or not blanks("\n".join(lines[2:])):
        return text
    for found in page.find_tables().tables:
        if (pymupdf.Rect(found.bbox) & area).get_area() < 0.7 * area.get_area():
            continue
        rows = [[" ".join((cell or "").split()) for cell in row] for row in found.extract()]
        reread = [f"|{'|'.join(row)}|" for row in rows]
        candidate = "\n".join([reread[0], "|" + "---|" * len(rows[0]), *reread[1:]])
        if (
            _characters(candidate) == _characters(text)
            and candidate.splitlines()[1] == lines[1]
            and blanks(candidate) < blanks(text)
        ):
            return candidate
    return text


def page_blocks(pdf: pymupdf.Document) -> list[Block]:
    blocks = []
    for number, page in enumerate(
        pymupdf4llm.to_markdown(pdf, page_chunks=True, use_ocr=False), start=1
    ):
        page_text = pdf[number - 1].get_text(flags=PLAIN).replace("\u200b", "")
        for box in page["page_boxes"]:
            kind = KINDS.get(box["class"], box["class"])
            start, end = box["pos"]
            text = clean_text(page["text"][start:end], kind)
            if not re.search(r"[^\s|\-]", text):
                area = pymupdf.Rect(box["bbox"]) + (-2, -2, 2, 2)
                text = clean_text(pdf[number - 1].get_text(clip=area, flags=PLAIN), kind)
            if text:
                text = restore_hyphens(text, page_text)
                if kind == "table":
                    text = repair_table(text, pymupdf.Rect(box["bbox"]), pdf[number - 1])
                blocks.append(Block(number, kind, text, tuple(box["bbox"])))
    return blocks


def _same_text(block: Block) -> str:
    return re.sub(r"\d+", "#", " ".join(block.text.split()))


def find_margin_text(blocks: list[Block], heights: list[float]) -> dict[int, str]:
    """Find headers, footers and page numbers. Returns {block index: reason}.

    The parser's label isn't enough: it calls one table row a footer, and some
    headers text. So a block must repeat in the margin, or be only a page number.
    """
    found, places = {}, defaultdict(list)
    for index, block in enumerate(blocks):
        height = heights[block.page - 1]
        if not (block.bbox[3] <= TOP_MARGIN or block.bbox[1] >= height - BOTTOM_MARGIN):
            continue
        if PAGE_NUMBER.fullmatch(block.text):
            found[index] = "page number"
        else:
            places[_same_text(block)].append(index)
    for indexes in places.values():
        for index in indexes:
            here = blocks[index]
            if any(
                blocks[other].page != here.page
                and abs(blocks[other].bbox[1] - here.bbox[1]) <= SAME_PLACE
                for other in indexes
            ):
                found[index] = "repeated"
    return found


def _is_contents_entries(block: Block) -> bool:
    """Most lines of a contents page end in a page number."""
    lines = [line.rstrip(" |") for line in block.text.splitlines()]
    lines = [line for line in lines if line.strip("|- ")]
    ending = sum(bool(CONTENTS_ENTRY.search(line)) for line in lines)
    return bool(lines) and ending > len(lines) / 2


def find_contents(blocks: list[Block], skip: dict[int, str]) -> dict[int, str]:
    """Find each contents title and the entries that directly follow it."""
    found, inside = {}, False
    for index, block in enumerate(blocks):
        if index in skip:
            continue
        if CONTENTS_TITLE.fullmatch(block.text):
            inside = True
        elif not (inside and block.kind != "heading" and _is_contents_entries(block)):
            inside = False
        if inside:
            found[index] = "contents"
    return found


def read_document(document: Document) -> ReadResult:
    with pymupdf.open(document.path) as pdf:
        blocks = page_blocks(pdf)
        reasons = find_margin_text(blocks, [page.rect.height for page in pdf])
    reasons |= find_contents(blocks, reasons)
    return ReadResult(
        document,
        [block for index, block in enumerate(blocks) if index not in reasons],
        [Removed(blocks[index], reasons[index]) for index in sorted(reasons)],
    )


def _hide_parser_messages() -> None:
    pymupdf.set_messages(path="/dev/null")


def read_documents(documents: list[Document]) -> list[ReadResult]:
    """Read many PDFs in parallel. Results come back in the order given."""
    check_documents(documents)
    largest_first = sorted(documents, key=lambda d: d.path.stat().st_size, reverse=True)
    with ProcessPoolExecutor(WORKERS, initializer=_hide_parser_messages) as pool:
        results = dict(zip(largest_first, pool.map(read_document, largest_first)))
    return [results[document] for document in documents]
