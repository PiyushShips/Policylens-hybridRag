"""T1: the right documents are listed, and unusable files stop the run."""

import csv

import pymupdf
import pytest

from policylens.ingestion.documents import (
    DATA,
    FETCH_COMMAND,
    Document,
    DocumentError,
    check_document,
    check_documents,
    set1_documents,
    set2_documents,
)

ALL = set1_documents() + set2_documents()


def make_pdf(path, text=""):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), text)
        pdf.save(path)
    return path


def test_set1_is_the_40_policies():
    with (DATA / "synthetic" / "reference" / "policies.csv").open(encoding="utf-8") as f:
        expected = {row["policy_id"] for row in csv.DictReader(f)}
    ids = [d.doc_id for d in set1_documents()]
    assert len(ids) == 40
    assert set(ids) == expected


def test_set2_is_the_10_gsa_documents():
    ids = [d.doc_id for d in set2_documents()]
    assert len(ids) == len(set(ids)) == 10


@pytest.mark.parametrize("document", ALL, ids=lambda d: d.doc_id)
def test_real_documents_are_usable(document):
    if document.set == 2 and not document.path.exists():
        pytest.skip(f"not in git; run: {FETCH_COMMAND}")
    check_document(document)


@pytest.mark.parametrize("set_number", [1, 2])
def test_missing_file_is_named(tmp_path, set_number):
    with pytest.raises(DocumentError, match="nope.pdf is missing") as error:
        check_document(Document(set_number, "nope", tmp_path / "nope.pdf"))
    assert (FETCH_COMMAND in str(error.value)) == (set_number == 2)


@pytest.mark.parametrize("content", [b"", b"not a pdf", "cut short"], ids=str)
def test_damaged_file_is_named(tmp_path, content):
    path = tmp_path / "broken.pdf"
    if content == "cut short":
        whole = (DATA / "synthetic" / "pdf" / "HR-01.pdf").read_bytes()
        content = whole[: len(whole) // 2]
    path.write_bytes(content)
    with pytest.raises(DocumentError, match="broken.pdf is damaged"):
        check_document(Document(1, "broken", path))


def test_file_without_text_is_named(tmp_path):
    path = make_pdf(tmp_path / "scan.pdf")
    with pytest.raises(DocumentError, match="scan.pdf has no readable text"):
        check_document(Document(1, "scan", path))


def test_one_bad_file_stops_the_run(tmp_path):
    good = Document(1, "good", make_pdf(tmp_path / "good.pdf", "Some policy text"))
    check_documents([good])
    with pytest.raises(DocumentError, match="bad.pdf"):
        check_documents([good, Document(1, "bad", tmp_path / "bad.pdf")])
