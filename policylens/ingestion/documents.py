"""The documents we expect to ingest, and clear errors when a file is unusable."""

import csv
from dataclasses import dataclass
from pathlib import Path

import pymupdf

DATA = Path(__file__).resolve().parents[2] / "data"

# Listed here because ingestion must never read the answer key in
# data/synthetic/reference/, and a missing file has to be noticed.
SET1_IDS = tuple(
    sorted(
        [f"HR-{n:02}" for n in range(1, 19)]
        + [f"IT-{n:02}" for n in range(1, 18)]
        + ["HR-01-OLD", "HR-04-OLD", "HR-13-OLD", "IT-03-OLD", "IT-06-OLD"]
    )
)

RENDER_COMMAND = "uv run python scripts/corpus/render.py"
FETCH_COMMAND = "uv run python scripts/corpus/fetch_gsa.py"


class DocumentError(Exception):
    """A PDF that can't be ingested. The message names the file."""


@dataclass(frozen=True)
class Document:
    set: int
    doc_id: str
    path: Path


def set1_documents(data: Path = DATA) -> list[Document]:
    folder = data / "synthetic" / "pdf"
    return [Document(1, doc_id, folder / f"{doc_id}.pdf") for doc_id in SET1_IDS]


def set2_documents(data: Path = DATA) -> list[Document]:
    folder = data / "gsa"
    with (folder / "sources.csv").open(newline="", encoding="utf-8") as f:
        ids = [row["doc_id"] for row in csv.DictReader(f)]
    return [Document(2, doc_id, folder / f"{doc_id}.pdf") for doc_id in ids]


def check_document(document: Document) -> None:
    """Raise DocumentError if the PDF is missing, damaged or has no text."""
    path = document.path
    if not path.is_file():
        command = RENDER_COMMAND if document.set == 1 else FETCH_COMMAND
        raise DocumentError(f"{path} is missing. To get it, run: {command}")
    try:
        with pymupdf.open(path, filetype="pdf") as pdf:
            # PyMuPDF quietly repairs some broken files, which can lose pages.
            damaged = pdf.is_repaired or len(pdf) == 0
            has_text = any(page.get_text().strip() for page in pdf)
    except (pymupdf.FileDataError, pymupdf.mupdf.FzErrorBase) as error:
        raise DocumentError(f"{path} is damaged and can't be read: {error}") from error
    if damaged:
        raise DocumentError(f"{path} is damaged: it has no pages or needed repair to open")
    if not has_text:
        raise DocumentError(f"{path} has no readable text. Scanned PDFs aren't supported")


def check_documents(documents: list[Document]) -> None:
    for document in documents:
        check_document(document)
