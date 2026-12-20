"""Turn the HTML policy sources into PDFs.

Usage: python scripts/corpus/render.py [policy_id ...]    (default: all)
"""

import csv
import io
import sys
from dataclasses import dataclass
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC = ROOT / "data" / "synthetic"
LAYOUT_DIR = Path(__file__).parent / "layouts"

LABEL = (
    "Synthetic policies for a fictional company. "
    "Not real HR, legal or security advice."
)

PAGE = pymupdf.paper_rect("a4")
BLOCK_GAP = 6  # space between blocks
MIN_TEXT_SPACE = 80  # don't start a heading or paragraph lower than this
HEADINGS = {"h1", "h2", "h3"}
BLOCKS = HEADINGS | {"p", "ul", "ol", "table"}


@dataclass(frozen=True)
class Layout:
    margin: int
    top: int
    details: str  # "rows", "lines" or "grid"
    font: str
    band: tuple[float, float, float] | None = None


LAYOUTS = {
    "a": Layout(margin=60, top=72, details="rows", font="helv"),
    "b": Layout(margin=80, top=85, details="lines", font="tiro"),
    "c": Layout(margin=45, top=62, details="grid", font="helv", band=(0.12, 0.36, 0.27)),
}


class _BlockSplitter(HTMLParser):
    """Split a policy body into its top-level blocks."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.blocks: list[tuple[str, str]] = []
        self._open: list[str] = []
        self._parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if not self._open and tag not in BLOCKS:
            raise ValueError(f"<{tag}> can't be a top-level block")
        self._parts.append(self.get_starttag_text())
        if tag != "br":
            self._open.append(tag)

    def handle_endtag(self, tag):
        if not self._open or self._open[-1] != tag:
            raise ValueError(f"unexpected </{tag}> at line {self.getpos()[0]}")
        self._open.pop()
        self._parts.append(f"</{tag}>")
        if not self._open:
            self.blocks.append((tag, "".join(self._parts)))
            self._parts = []

    def _text(self, text):
        if self._open:
            self._parts.append(text)
        elif text.strip():
            raise ValueError(f"text outside a block: {text.strip()[:40]!r}")

    def handle_data(self, data):
        self._text(data)

    def handle_entityref(self, name):
        self._text(f"&{name};")

    def handle_charref(self, name):
        self._text(f"&#{name};")


def split_blocks(body: str) -> list[tuple[str, str]]:
    splitter = _BlockSplitter()
    splitter.feed(body)
    splitter.close()
    if splitter._open:
        raise ValueError(f"<{splitter._open[0]}> is never closed")
    return splitter.blocks


def group_blocks(blocks: list[tuple[str, str]]) -> list[tuple[bool, str]]:
    """Join headings to the block after them. Returns (keep on one page, html)."""
    groups, pending = [], ""
    for tag, html in blocks:
        pending += html
        if tag not in HEADINGS:
            groups.append((tag == "table", pending))
            pending = ""
    if pending:
        groups.append((False, pending))
    return groups


def details(policy: dict, policies: dict[str, dict]) -> list[tuple[str, str]]:
    items = [
        ("Policy number", policy["policy_id"]),
        ("Version", policy["version"]),
        ("Effective date", policy["effective_date"]),
        ("Status", policy["status"].capitalize()),
        ("Owner", policy["owner"]),
    ]
    if policy["replaced_by"]:
        new = policies[policy["replaced_by"]]
        items.append(
            ("Replaced by", f"{new['title']}, {new['policy_id']}, version {new['version']}")
        )
    return items


def title_block(policy: dict, policies: dict[str, dict], style: str) -> str:
    items = [(escape(k), escape(v)) for k, v in details(policy, policies)]
    html = f"<h1>{escape(policy['title'])}</h1>"
    if style == "lines":
        return html + "".join(f"<p><b>{k}:</b> {v}</p>" for k, v in items)
    if style == "rows":
        rows = [f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in items]
    else:
        items += [("", "")] * (len(items) % 2)
        cells = [f"<th>{k}</th><td>{v}</td>" for k, v in items]
        rows = [f"<tr>{a}{b}</tr>" for a, b in zip(cells[::2], cells[1::2])]
    return html + f"<table>{''.join(rows)}</table>"


def _draw_body(groups: list[tuple[bool, str]], css: str, layout: Layout) -> bytes:
    """Place each group in turn, moving a table to a new page if it would split."""
    area = pymupdf.Rect(
        layout.margin, layout.top, PAGE.width - layout.margin, PAGE.height - 72
    )
    buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(buffer)
    device = writer.begin_page(PAGE)
    y = area.y0

    def new_page():
        nonlocal device, y
        writer.end_page()
        device = writer.begin_page(PAGE)
        y = area.y0

    for keep, html in groups:
        if area.y1 - y < MIN_TEXT_SPACE:
            new_page()
        story = pymupdf.Story(html=html, user_css=css)
        more, filled = story.place(pymupdf.Rect(area.x0, y, area.x1, area.y1))
        if more and keep and y > area.y0:
            new_page()
            story = pymupdf.Story(html=html, user_css=css)
            more, filled = story.place(area)
        story.draw(device)
        while more:
            new_page()
            more, filled = story.place(area)
            story.draw(device)
        y = pymupdf.Rect(filled).y1 + BLOCK_GAP

    writer.end_page()
    writer.close()
    return buffer.getvalue()


def _add_header_footer(doc: pymupdf.Document, policy: dict, layout: Layout) -> None:
    left, right = layout.margin, PAGE.width - layout.margin
    name = f"The Company | {policy['title']}"
    number = f"{policy['policy_id']} v{policy['version']}"
    color = (1, 1, 1) if layout.band else (0.25, 0.25, 0.25)

    def right_text(page, y, text, size, fill):
        width = pymupdf.get_text_length(text, fontname=layout.font, fontsize=size)
        page.insert_text(
            (right - width, y), text, fontname=layout.font, fontsize=size, color=fill
        )

    for page in doc:
        if layout.band:
            page.draw_rect(
                pymupdf.Rect(0, 0, PAGE.width, 42), color=layout.band, fill=layout.band
            )
        page.insert_text((left, 28), name, fontname=layout.font, fontsize=8, color=color)
        right_text(page, 28, number, 8, color)
        page.insert_text((left, PAGE.height - 32), LABEL, fontname=layout.font, fontsize=7)
        right_text(page, PAGE.height - 32, f"Page {page.number + 1} of {len(doc)}", 8, (0, 0, 0))


def render_policy(policy: dict, body: str, policies: dict[str, dict], out: Path) -> None:
    layout = LAYOUTS[policy["layout"]]
    css = (LAYOUT_DIR / f"{policy['layout']}.css").read_text(encoding="utf-8")
    html = title_block(policy, policies, layout.details) + body
    data = _draw_body(group_blocks(split_blocks(html)), css, layout)
    with pymupdf.open("pdf", data) as doc:
        _add_header_footer(doc, policy, layout)
        # A fixed date keeps unchanged policies from looking changed in git.
        stamp = "D:" + policy["effective_date"].replace("-", "") + "000000Z"
        doc.set_metadata(
            {
                "title": policy["title"],
                "subject": LABEL,
                "creationDate": stamp,
                "modDate": stamp,
            }
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(out, garbage=3, deflate=True, no_new_id=True)


def load_policies(path: Path) -> dict[str, dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return {row["policy_id"]: row for row in csv.DictReader(f)}


def main(wanted: list[str]) -> None:
    policies = load_policies(SYNTHETIC / "reference" / "policies.csv")
    for policy_id in wanted or policies:
        body = (SYNTHETIC / "source" / f"{policy_id}.html").read_text(encoding="utf-8")
        render_policy(policies[policy_id], body, policies, SYNTHETIC / "pdf" / f"{policy_id}.pdf")
        print(f"rendered {policy_id}")


if __name__ == "__main__":
    main(sys.argv[1:])
