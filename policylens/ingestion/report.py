"""Count what ingestion produced and measure how much text was kept."""

import hashlib
import json
import math
import re
import subprocess
from collections import Counter
from dataclasses import asdict
from datetime import date
from pathlib import Path

import pymupdf

from .chunks import MAX_WORDS, Chunk, count_words, oversized, reprinted_headings
from .read import PLAIN, ReadResult
from .sections import UNKNOWN

TEXT_KEPT_TARGET = 0.99
ROOT = Path(__file__).resolve().parents[2]


def chunk_lines(chunks: list[Chunk]) -> bytes:
    lines = [json.dumps(asdict(chunk), ensure_ascii=False) for chunk in chunks]
    return ("\n".join(lines) + "\n").encode()


def words(text: str) -> Counter:
    return Counter(re.findall(r"[^\W_]+", text.lower()))


def dropped_headings(result: ReadResult, chunks: list[Chunk]) -> Counter:
    """Reprinted column headings that didn't end up in a chunk (spec decision 6).

    Split tables repeat their headings, so those copies are taken off the count.
    """
    dropped = Counter()
    lines = Counter(line for chunk in chunks for line in chunk.text.splitlines())
    for heading in set(reprinted_headings(result.blocks)):
        printed = sum(
            block.kind == "table" and block.text.splitlines()[0] == heading
            for block in result.blocks
        )
        if printed > lines[heading]:
            dropped[heading] = printed - lines[heading]
    return dropped


def missing_words(result: ReadResult, chunks: list[Chunk]) -> tuple[int, int]:
    """Count the PDF's words, without repeated text and contents pages, and how many
    of them aren't in the document's chunks."""
    with pymupdf.open(result.document.path) as pdf:
        text = "\n".join(page.get_text(flags=PLAIN) for page in pdf).replace("\u200b", "")
    removed = words("\n".join(item.block.text for item in result.removed))
    for heading, copies in dropped_headings(result, chunks).items():
        removed += words(" ".join([heading] * copies))
    wanted = words(text) - removed
    missing = wanted - words("\n".join(chunk.text for chunk in chunks))
    return wanted.total(), missing.total()


def share(part: int, whole: int) -> float:
    """Rounded down, so that 99.999% is never reported as 100%."""
    return math.floor(10_000 * part / whole) / 10_000


def git_state(root: Path = ROOT, paths: tuple[str, ...] = ("policylens", "data")) -> dict:
    """The commit, and whether anything under `paths` has changed since."""

    def git(*args):
        command = ["git", "-C", str(root), *args]
        return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()

    try:
        changes = git("status", "--porcelain", "--", *paths)
        return {"git_commit": git("rev-parse", "HEAD"), "uncommitted_changes": bool(changes)}
    except (OSError, subprocess.CalledProcessError):
        return {"git_commit": UNKNOWN, "uncommitted_changes": UNKNOWN}


def page_count(result: ReadResult) -> int:
    with pymupdf.open(result.document.path) as pdf:
        return len(pdf)


def build_report(results: list[ReadResult], chunks: list[Chunk]) -> dict:
    """Report on one set."""
    documents, total, missing = {}, 0, 0
    for result in results:
        doc_id = result.document.doc_id
        own = [chunk for chunk in chunks if chunk.doc_id == doc_id]
        doc_total, doc_missing = missing_words(result, own)
        total, missing = total + doc_total, missing + doc_missing
        documents[doc_id] = {
            "pages": page_count(result),
            "chunks": len(own),
            "longest_chunk_words": max(count_words(chunk.text) for chunk in own),
            "chunks_with_unknown_section": sum(chunk.section == UNKNOWN for chunk in own),
            "reprinted_headings_dropped": dropped_headings(result, own).total(),
            "text_kept": share(doc_total - doc_missing, doc_total),
        }
    fields = [name for name in vars(chunks[0]) if name != "text"]
    lowest = min(entry["text_kept"] for entry in documents.values())
    return {
        "feature": "001-ingestion",
        "set": results[0].document.set,
        "run_date": date.today().isoformat(),
        **git_state(),
        "settings": {
            "max_words": MAX_WORDS,
            "pymupdf": pymupdf.__version__,
        },
        "chunk_file_sha256": hashlib.sha256(chunk_lines(chunks)).hexdigest(),
        "documents": len(documents),
        "superseded_documents": sorted({c.doc_id for c in chunks if c.status == "superseded"}),
        "pages": sum(entry["pages"] for entry in documents.values()),
        "chunks": len(chunks),
        "longest_chunk_words": max(entry["longest_chunk_words"] for entry in documents.values()),
        "chunks_over_limit": oversized(chunks),
        "chunks_with_unknown": {
            name: count
            for name in fields
            if (count := sum(getattr(chunk, name) == UNKNOWN for chunk in chunks))
        },
        "removed_blocks": dict(Counter(r.reason for result in results for r in result.removed)),
        "reprinted_headings_dropped": sum(
            entry["reprinted_headings_dropped"] for entry in documents.values()
        ),
        "metrics": {
            "text_kept": {
                "value": share(total - missing, total),
                "lowest_document": lowest,
                "target": TEXT_KEPT_TARGET,
                "met": lowest >= TEXT_KEPT_TARGET,
                "words": total,
                "missing_words": missing,
            }
        },
        "by_document": documents,
    }
