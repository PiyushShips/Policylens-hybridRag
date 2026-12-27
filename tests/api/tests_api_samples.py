"""Made-up app data, shared by the API tests."""

import json

import numpy as np

from policylens.api.package import make
from policylens.search.embeddings import DIMENSIONS, text_hash


def vector_of(text):
    return np.random.default_rng(int(text_hash(text)[:12], 16)).normal(size=DIMENSIONS).astype(np.float32)


def made_folder(place, size=12):
    """An app folder with a few made-up sections that have every real field."""
    chunks = [
        {
            "chunk_id": f"HR-90:{n}:1", "set": 1, "doc_id": "HR-90", "doc_number": "HR-90", "title": "Made-up Policy",
            "version": "1.0", "effective_date": "2026-01-01", "status": "current", "chapter": "none", "section": str(n),
            "heading": f"Rule {n}", "first_page": 1, "last_page": 1, "text": f"{n}.1 This is made-up rule {n}.",
        }
        for n in range(1, size + 1)
    ]  # fmt: skip
    source = place / "set1.jsonl"
    source.write_text("".join(json.dumps(chunk) + "\n" for chunk in chunks))
    make(source, vector_of, place / "app")
    return place / "app"
