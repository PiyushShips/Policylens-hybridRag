"""Download the GSA PDFs listed in data/gsa/sources.csv and record each copy.

Usage: python scripts/corpus/fetch_gsa.py

Files we already have are never replaced, because GSA can change a file without
changing its link. To take a new copy on purpose, delete the old PDF first.
"""

import csv
import hashlib
import subprocess
from datetime import date
from pathlib import Path

import pymupdf

GSA_DIR = Path(__file__).resolve().parents[2] / "data" / "gsa"
SOURCES = GSA_DIR / "sources.csv"


def load_sources() -> list[dict]:
    with SOURCES.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save_sources(rows: list[dict]) -> None:
    with SOURCES.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def download(url: str) -> bytes:
    # curl uses the system's certificates; python.org builds of Python have none by default.
    command = ["curl", "--fail", "--silent", "--show-error", "--location", "--max-time", "120", url]
    return subprocess.run(command, check=True, capture_output=True).stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def page_count(data: bytes) -> int:
    if not data.startswith(b"%PDF"):
        raise ValueError("the link didn't return a PDF")
    with pymupdf.open("pdf", data) as doc:
        return len(doc)


def main() -> None:
    rows = load_sources()
    for row in rows:
        path = GSA_DIR / f"{row['doc_id']}.pdf"
        if path.exists():
            print(f"kept       {row['doc_id']}")
            continue
        data = download(row["file_url"])
        pages = page_count(data)
        if row["sha256"] and row["sha256"] != sha256(data):
            print(f"CHANGED    {row['doc_id']}: not the file we recorded before")
        path.write_bytes(data)
        row.update(downloaded_on=date.today().isoformat(), pages=pages, sha256=sha256(data))
        save_sources(rows)
        flag = "" if pages == int(row["expected_pages"]) else f"  (expected {row['expected_pages']})"
        print(f"downloaded {row['doc_id']}: {pages} pages{flag}")


if __name__ == "__main__":
    main()
