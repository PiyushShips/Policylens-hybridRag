"""T1: each layout gives a complete PDF that reads back correctly."""

import re
from pathlib import Path

import pymupdf
import pymupdf4llm
import pytest

from render import LABEL, LAYOUTS, render_policy, split_blocks

SAMPLE = (Path(__file__).parent / "samples" / "sample.html").read_text(encoding="utf-8")
# Read joined letters such as "ff" as separate letters, as pymupdf4llm does.
PLAIN = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES
HEADINGS = re.findall(r"<h2>(.*?)</h2>", SAMPLE)


def make_policies(layout):
    new = {
        "policy_id": "SAMPLE-01",
        "title": "Sample Layout Document",
        "version": "2.0",
        "effective_date": "2026-01-15",
        "status": "current",
        "owner": "Sample Owner",
        "replaced_by": "",
        "layout": layout,
    }
    old = new | {
        "policy_id": "SAMPLE-01-OLD",
        "version": "1.0",
        "effective_date": "2024-01-15",
        "status": "superseded",
        "replaced_by": "SAMPLE-01",
    }
    return {p["policy_id"]: p for p in (new, old)}


def render(policy_id, layout, folder, body=SAMPLE):
    policies = make_policies(layout)
    out = folder / f"{policy_id}-{layout}.pdf"
    render_policy(policies[policy_id], body, policies, out)
    return out


@pytest.fixture(scope="module", params=sorted(LAYOUTS))
def sample_pdf(request, tmp_path_factory):
    return render("SAMPLE-01", request.param, tmp_path_factory.mktemp("pdf"))


def flat(text):
    return " ".join(text.split())


def table_rows(markdown):
    rows = []
    for line in markdown.splitlines():
        if line.startswith("|") and not re.fullmatch(r"[|\-: ]+", line):
            rows.append([c.strip(" *") for c in line.strip().strip("|").split("|")])
    return rows


def test_every_page_has_text_header_footer_and_number(sample_pdf):
    with pymupdf.open(sample_pdf) as doc:
        assert len(doc) >= 2
        for page in doc:
            text = flat(page.get_text(flags=PLAIN))
            middle = pymupdf.Rect(0, 45, page.rect.width, page.rect.height - 70)
            body = flat(page.get_text(flags=PLAIN, clip=middle))
            assert len(body) > 50
            assert "The Company | Sample Layout Document" in text
            assert "SAMPLE-01 v2.0" in text
            assert LABEL in text
            assert f"Page {page.number + 1} of {len(doc)}" in text


def test_first_page_has_title_details(sample_pdf):
    with pymupdf.open(sample_pdf) as doc:
        text = flat(doc[0].get_text(flags=PLAIN))
    for expected in (
        "Sample Layout Document", "Policy number", "SAMPLE-01", "Version", "2.0",
        "Effective date", "2026-01-15", "Status", "Current", "Owner", "Sample Owner",
    ):
        assert expected in text
    assert "Replaced by" not in text


@pytest.mark.parametrize("layout", sorted(LAYOUTS))
def test_superseded_names_its_replacement(layout, tmp_path):
    with pymupdf.open(render("SAMPLE-01-OLD", layout, tmp_path)) as doc:
        text = flat(doc[0].get_text(flags=PLAIN))
    assert "Superseded" in text
    assert "Replaced by" in text
    assert "Sample Layout Document, SAMPLE-01, version 2.0" in text


def test_parser_returns_headings_and_tables(sample_pdf):
    markdown = pymupdf4llm.to_markdown(str(sample_pdf))
    found = [line.strip("#* ") for line in markdown.splitlines() if line.startswith("#")]
    for heading in HEADINGS:
        assert heading in found
    rows = table_rows(markdown)
    for n in (3, 5, 7):
        start = rows.index([f"Item {n}-1", "Group 1", f"{n * 10 + 1} units"])
        assert rows[start - 1] == ["Item", "Group", "Limit"]
        assert rows[start : start + 7] == [
            [f"Item {n}-{i}", f"Group {i}", f"{n * 10 + i} units"] for i in range(1, 8)
        ]


@pytest.mark.parametrize("layout", sorted(LAYOUTS))
def test_short_tables_never_split(layout, tmp_path):
    table = SAMPLE[SAMPLE.index("<h3>Sample table 3") : SAMPLE.index("</table>") + 8]
    started_on = set()
    for lines in range(10, 50):
        out = render("SAMPLE-01", layout, tmp_path, "<p>Filler line.</p>" * lines + table)
        with pymupdf.open(out) as doc:
            pages = [p.number for p in doc if "Item 3-" in p.get_text(flags=PLAIN)]
            assert len(pages) == 1, f"table split after {lines} lines"
            assert "Sample table 3" in doc[pages[0]].get_text(flags=PLAIN)
            started_on.add(pages[0])
    assert len(started_on) > 1  # the sweep really did cross a page boundary


def test_rendering_is_repeatable(tmp_path):
    first = render("SAMPLE-01", "a", tmp_path).read_bytes()
    assert render("SAMPLE-01", "a", tmp_path).read_bytes() == first


@pytest.mark.parametrize("body", ["<p>Open", "<div>x</div>", "loose text", "<p><b>x</p></b>"])
def test_broken_source_is_rejected(body):
    with pytest.raises(ValueError):
        split_blocks(body)
