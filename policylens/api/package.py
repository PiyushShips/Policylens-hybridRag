"""Make the one folder the app needs, `data/app/`, holding Set 1 and nothing else.

Usage: uv run python -m policylens.api.package

Free, with no key or network. Set 2 has text we can't publish, so it is kept out of
the folder that will be uploaded to a host (006 R9). Run it again after any change
to the chunks, once `policylens.search.build` has embedded them.
"""

import hashlib
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from policylens.api.settings import Settings
from policylens.search.embeddings import ROOT, SAVED_VECTORS, EmbeddingError, SavedVectors, text_to_embed
from policylens.search.hybrid import HybridSearch, IndexProblem, VectorOf, build_index, saved_only

SET = 1  # the only set the app serves
CHUNK_FILE = ROOT / "data/chunks/set1.jsonl"
CHUNKS, VECTORS, INDEX, MANIFEST = "chunks.jsonl", "vectors.npz", "index", "manifest.json"
AGAIN = "Run `uv run python -m policylens.api.package`"


class PackageProblem(Exception):
    """The app folder can't be made or used."""


@dataclass(frozen=True)
class AppData:
    chunks: list[dict]
    search: HybridSearch
    manifest: dict

    @property
    def chunks_by_id(self) -> dict[str, dict]:
        return {chunk["chunk_id"]: chunk for chunk in self.chunks}

    def close(self) -> None:
        self.search.close()


def read_chunks(path: Path) -> list[dict]:
    chunks = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if not chunks or any(chunk["set"] != SET for chunk in chunks):
        raise PackageProblem(f"{path.name} must hold Set {SET} chunks only")
    return chunks


def checksums(folder: Path) -> dict[str, str]:
    """The SHA-256 of every file except the manifest, which holds them."""
    files = sorted(path for path in folder.rglob("*") if path.is_file() and path != folder / MANIFEST)
    return {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}


def is_ours(folder: Path) -> bool:
    return (folder / MANIFEST).is_file() or not any(folder.iterdir())


def outside_index(files: dict[str, str]) -> dict[str, str]:
    return {name: value for name, value in files.items() if not name.startswith(f"{INDEX}/")}


def open_index(chunks: list[dict], folder: Path) -> HybridSearch:
    """Compares every chunk and vector in the index with the files, then lets go of the vectors."""
    return HybridSearch({SET: chunks}, saved_only(SavedVectors(folder / VECTORS)), folder / INDEX)


def make(chunk_file: Path, vector_of: VectorOf, folder: Path) -> dict:
    """Build beside the old folder and swap at the end, so a failure leaves the old one whole."""
    chunks = read_chunks(chunk_file)
    if folder.exists() and not is_ours(folder):
        raise PackageProblem(f"{folder} holds other files, so it wasn't replaced")
    unfinished = folder.with_name(folder.name + ".unfinished")
    if unfinished.exists():
        shutil.rmtree(unfinished)
    unfinished.mkdir(parents=True)
    try:
        shutil.copyfile(chunk_file, unfinished / CHUNKS)
        texts = list(dict.fromkeys(text_to_embed(chunk) for chunk in chunks))
        # The token counts are only for working out what embedding costs, so they aren't needed here.
        SavedVectors(unfinished / VECTORS).add(texts, np.stack([vector_of(text) for text in texts]), [0] * len(texts))
        build_index({SET: chunks}, vector_of, unfinished / INDEX)
        # Qdrant Edge finishes some of its own files the first time an index is opened, so open it before the checksums.
        open_index(chunks, unfinished).close()
        manifest = {"set": SET, "chunks": len(chunks), "files": checksums(unfinished)}
        (unfinished / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        load(unfinished).close()
        if folder.exists():
            shutil.rmtree(folder)
        unfinished.rename(folder)
    finally:
        shutil.rmtree(unfinished, ignore_errors=True)
    return manifest


def load(folder: Path) -> AppData:
    """Open the folder. A damaged file, chunk or vector is never used.

    The index is checked by its contents, not its checksums, because Qdrant Edge may
    rewrite its own bookkeeping files. The checksums still record what was uploaded.
    """
    try:
        manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        same = outside_index(manifest["files"]) == outside_index(checksums(folder))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise PackageProblem(f"the app folder is missing or can't be read. {AGAIN}") from None
    if not same:
        raise PackageProblem(f"the app folder's files don't match their checksums. {AGAIN}")
    chunks = read_chunks(folder / CHUNKS)
    try:
        search = open_index(chunks, folder)
    except Exception as error:  # a damaged index can fail in ways Qdrant Edge has no name for (006 T6)
        raise PackageProblem(f"the app folder's index can't be used. {AGAIN} ({error})") from error
    return AppData(chunks, search, manifest)


def main(chunk_file: Path = CHUNK_FILE, vectors_file: Path = SAVED_VECTORS, folder: Path = Settings().data) -> int:
    if not chunk_file.exists():
        print("Stopped: run `uv run python -m policylens.ingestion` first", file=sys.stderr)
        return 1
    try:
        manifest = make(chunk_file, saved_only(SavedVectors(vectors_file)), folder)
    except (PackageProblem, EmbeddingError, IndexProblem) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    print(f"{folder}: {manifest['chunks']} chunks, all from Set {SET}. The index matches the chunks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
