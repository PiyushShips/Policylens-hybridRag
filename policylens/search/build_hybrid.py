"""Rebuild the Qdrant Edge index from the saved vectors, and check it.

Usage: uv run python -m policylens.search.build_hybrid

Needs no key and no network. It checks that the index is complete, that vector
search matches an exact calculation, and that hybrid search gives the same results
when asked twice, after reopening, and after a rebuild. It never looks at the
correct answers, so no score is seen here. Exits with 1 if a check fails.
"""

import subprocess
import sys
from pathlib import Path

import numpy as np

from policylens.search.build import CHUNK_FILES, QUESTIONS, TOP, read_lines
from policylens.search.embeddings import ROOT, SAVED_VECTORS, EmbeddingError, SavedVectors, text_to_embed
from policylens.search.hybrid import INDEX, HybridSearch, IndexProblem, VectorOf, build_index, saved_only
from policylens.search.ranking import RESULTS_PER_QUESTION, ranked, unit

# Run as its own program, so it measures only what a live app would need: Python,
# the saved vectors, the Set 1 index and the searches.
MEMORY_PROGRAM = """
import json, resource, sys
from pathlib import Path
from policylens.search.embeddings import SavedVectors
from policylens.search.hybrid import HybridSearch, saved_only
chunks, questions, vectors, index = map(Path, sys.argv[1:])
read = lambda path: [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
with HybridSearch({1: read(chunks)}, saved_only(SavedVectors(vectors)), index) as search:
    for question in read(questions):
        if question["set"] == 1:
            search.hybrid_search(1, question["question"])
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(round(peak / (2**20 if sys.platform == "darwin" else 2**10)))
"""


def exact_differences(
    search: HybridSearch, chunks: dict[int, list[dict]], questions: list[dict], vector_of: VectorOf
) -> list[dict]:
    """Questions where vector search's top 5 isn't the exact top 5."""
    vectors = {n: unit(np.stack([vector_of(text_to_embed(chunk)) for chunk in own])) for n, own in chunks.items()}
    found = []
    for question in questions:
        number, text = question["set"], question["question"]
        scores = vectors[number] @ unit(vector_of(text))
        exact = ranked([(c["chunk_id"], s) for c, s in zip(chunks[number], scores, strict=True)], TOP)
        ours = search.vector_search(number, text, TOP)
        if [r[0] for r in ours] != [r[0] for r in exact]:
            found.append({"id": question["id"], "qdrant": [r[0] for r in ours], "exact": [r[0] for r in exact]})
    return found


def all_results(search: HybridSearch, questions: list[dict]) -> dict[str, list]:
    return {q["id"]: search.hybrid_search(q["set"], q["question"], RESULTS_PER_QUESTION) for q in questions}


def peak_memory(chunk_file: Path, questions_file: Path, vectors_file: Path, index: Path) -> int:
    """In MB, for a separate program that opens the Set 1 index and searches it."""
    command = [sys.executable, "-c", MEMORY_PROGRAM, *map(str, (chunk_file, questions_file, vectors_file, index))]
    return int(subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True).stdout)


def main(
    chunk_files: dict[int, Path] = CHUNK_FILES,
    questions_file: Path = QUESTIONS,
    vectors_file: Path = SAVED_VECTORS,
    index: Path = INDEX,
) -> int:
    missing = [path for path in chunk_files.values() if not path.exists()]
    if missing:
        print("Stopped: run `uv run python -m policylens.ingestion` first", file=sys.stderr)
        return 1
    chunks = {number: read_lines(path) for number, path in chunk_files.items()}
    questions = read_lines(questions_file)
    vector_of = saved_only(SavedVectors(vectors_file))
    try:
        build_index(chunks, vector_of, index)
        # Opening the index compares every stored chunk and vector with the files.
        with HybridSearch(chunks, vector_of, index) as search:
            for number, own in chunks.items():
                print(f"Set {number}: {len(own)} chunks indexed, all equal to the chunk file")
            different = exact_differences(search, chunks, questions, vector_of)
            first = all_results(search, questions)
            repeats = {"asked twice": all_results(search, questions)}
        with HybridSearch(chunks, vector_of, index) as search:
            repeats["after reopening"] = all_results(search, questions)
        build_index(chunks, vector_of, index)
        with HybridSearch(chunks, vector_of, index) as search:
            repeats["after a rebuild"] = all_results(search, questions)
    except (EmbeddingError, IndexProblem) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1

    total = len(questions)
    print(f"Vector search's top {TOP} matches the exact calculation for {total - len(different)} of {total}")
    for item in different:
        print(f"  {item['id']}: Qdrant {item['qdrant']}, exact {item['exact']}")
    ok = not different
    for name, results in repeats.items():
        changed = [question_id for question_id in first if results[question_id] != first[question_id]]
        print(f"Hybrid top {RESULTS_PER_QUESTION} is the same {name} for {total - len(changed)} of {total}")
        if changed:
            print(f"  different: {', '.join(changed)}")
        ok = ok and not changed
    print(f"Peak memory to open and search Set 1: {peak_memory(chunk_files[1], questions_file, vectors_file, index)} MB")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
