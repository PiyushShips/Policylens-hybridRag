"""T2: the GSA copies match their source record."""

import subprocess
from datetime import date

import pymupdf
import pytest

from fetch_gsa import GSA_DIR, SOURCES, load_sources, page_count, sha256

ROWS = load_sources()
PUBLISH = "checked, OK to publish"
DONT_PUBLISH = "don't publish"
each_document = pytest.mark.parametrize("row", ROWS, ids=lambda r: r["doc_id"])


def read_pdf(row):
    path = GSA_DIR / f"{row['doc_id']}.pdf"
    if not path.exists() and row["publish"] == DONT_PUBLISH:
        pytest.skip("not in git; run scripts/corpus/fetch_gsa.py")
    return path.read_bytes()


def test_record_lists_the_planned_documents():
    assert len({row["doc_id"] for row in ROWS}) == len(ROWS) == 10
    assert sum(int(row["expected_pages"]) for row in ROWS) == 443
    assert [r["doc_id"] for r in ROWS if r["status"] == "superseded"] == [
        "gsa-it-rules-of-behavior-2019"
    ]


@each_document
def test_record_is_complete(row):
    assert [k for k, v in row.items() if k != "note" and not v.strip()] == []
    assert row["status"] in ("current", "superseded")
    assert row["publish"] in (PUBLISH, DONT_PUBLISH)
    assert date.fromisoformat(row["downloaded_on"]) <= date.today()
    assert row["page_url"].startswith("https://") and row["file_url"].startswith("https://")
    if row["pages"] != row["expected_pages"]:
        assert row["note"].strip(), "a page count difference needs a note"


@each_document
def test_file_matches_record(row):
    data = read_pdf(row)
    assert sha256(data) == row["sha256"]
    assert page_count(data) == int(row["pages"])


@each_document
def test_file_is_the_named_document(row):
    """The document number is on the first page, so no link led to the wrong file."""
    number = row["number"].removesuffix(" Rev 8")
    with pymupdf.open("pdf", read_pdf(row)) as doc:
        assert number in " ".join(doc[0].get_text().split())


@each_document
def test_uncleared_files_stay_out_of_git(row):
    path = f"data/gsa/{row['doc_id']}.pdf"
    root = SOURCES.parents[2]
    ignored = subprocess.run(["git", "check-ignore", "-q", path], cwd=root).returncode == 0
    tracked = subprocess.run(
        ["git", "ls-files", path], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    if row["publish"] == DONT_PUBLISH:
        assert ignored and not tracked
    else:
        assert not ignored
