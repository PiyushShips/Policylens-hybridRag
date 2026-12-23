"""003 T2: the Chroma index and search, with made-up vectors."""

import numpy as np
import pytest

from policylens.search import baseline
from policylens.search.baseline import RESULTS_PER_QUESTION, BaselineSearch
from policylens.search.embeddings import DIMENSIONS, text_to_embed

SIZES = {1: 406, 2: 766}
ONE_STEP = 1.01 * 10**-baseline.SCORE_DECIMALS  # two close numbers can round to neighboring values
QUESTIONS = [f"question {n}" for n in range(150)]


def make_chunk(number, n, **changes):
    return {
        "chunk_id": f"S{number}-{n}:1:1",
        "set": number,
        "doc_id": f"S{number}-{n}",
        "doc_number": f"N-{n}",
        "title": f"Policy {n}",
        "version": "1.0",
        "effective_date": "2026-01-01",
        "status": "current",
        "chapter": "none",
        "section": "1",
        "heading": f"Heading {n}",
        "first_page": 1,
        "last_page": 2,
        "text": f"Set {number} text {n}",
        **changes,
    }


def clustered(rng, count):
    """Vectors in 40 groups, so that many are nearly as close as each other."""
    centers = np.random.default_rng(0).normal(size=(40, DIMENSIONS))
    return centers[rng.integers(0, 40, count)] + 0.7 * rng.normal(size=(count, DIMENSIONS))


@pytest.fixture(scope="module")
def full(tmp_path_factory):
    """Both sets at their real sizes, and 150 questions."""
    rng = np.random.default_rng(1)
    chunks = {number: [make_chunk(number, n) for n in range(size)] for number, size in SIZES.items()}
    texts = [text_to_embed(chunk) for number in chunks for chunk in chunks[number]] + QUESTIONS
    vectors = dict(zip(texts, clustered(rng, len(texts)).astype(np.float32), strict=True))
    path = tmp_path_factory.mktemp("chroma")
    return BaselineSearch(chunks, vectors.__getitem__, path), chunks, vectors, path


def small(tmp_path, directions, **changes):
    """One set of chunks pointing in chosen directions. The question points along the first axis."""
    chunks = [make_chunk(1, n, **changes.get(f"c{n}", {})) for n in range(len(directions))]
    vectors = {"question": np.eye(DIMENSIONS, dtype=np.float32)[0]}
    for chunk, direction in zip(chunks, directions, strict=True):
        vector = np.zeros(DIMENSIONS, dtype=np.float32)
        vector[: len(direction)] = direction
        vectors[text_to_embed(chunk)] = vector
    return BaselineSearch({1: chunks}, vectors.__getitem__, tmp_path / "chroma")


@pytest.mark.parametrize("number", [1, 2])
def test_chroma_gives_the_exact_top_10_for_every_question(full, number):
    search = full[0]
    different = [
        q
        for q in QUESTIONS
        if [r[0] for r in search.search(number, q)] != [r[0] for r in search.exact_search(number, q)]
    ]
    assert different == []


@pytest.mark.parametrize("number", [1, 2])
def test_index_holds_every_chunk_once_with_its_text_and_details(full, number):
    search, chunks = full[0], full[1]
    stored = search.client.get_collection(f"set{number}").get(include=["documents", "metadatas"])
    assert len(stored["ids"]) == len(set(stored["ids"])) == SIZES[number]
    rebuilt = {
        chunk_id: {**details, "text": text}
        for chunk_id, text, details in zip(stored["ids"], stored["documents"], stored["metadatas"], strict=True)
    }
    assert rebuilt == {chunk["chunk_id"]: chunk for chunk in chunks[number]}


@pytest.mark.parametrize("number", [1, 2])
def test_results_only_come_from_the_set_asked(full, number):
    search = full[0]
    for question in QUESTIONS:
        results = search.search(number, question)
        assert len(results) == RESULTS_PER_QUESTION
        assert all(chunk_id.startswith(f"S{number}-") for chunk_id, _ in results)


def test_scores_run_from_highest_to_lowest_and_match_the_exact_ones(full):
    search = full[0]
    for question in QUESTIONS:
        scores = [score for _, score in search.search(2, question)]
        assert scores == sorted(scores, reverse=True)
        assert scores == pytest.approx([score for _, score in search.exact_search(2, question)], abs=ONE_STEP)


def test_building_again_leaves_no_duplicates(full):
    search, chunks, vectors, path = full
    again = BaselineSearch(chunks, vectors.__getitem__, path)
    assert {n: again.client.get_collection(f"set{n}").count() for n in SIZES} == SIZES
    for question in QUESTIONS[:20]:
        assert [r[0] for r in again.search(2, question)] == [r[0] for r in again.exact_search(2, question)]


def test_rebuilding_drops_chunks_that_are_gone(tmp_path):
    small(tmp_path, [[1, 0], [0, 1], [1, 1]])
    search = small(tmp_path, [[1, 0], [0, 1]])
    assert search.client.get_collection("set1").count() == 2


def test_current_and_superseded_chunks_are_both_returned(tmp_path):
    search = small(
        tmp_path,
        [[0.1, 1], [1, 0.1], [1, 0.2], [0, 1]],
        c1={"chunk_id": "HR-01-OLD:3:1", "status": "superseded"},
        c2={"chunk_id": "HR-01:3:1"},
    )
    assert [chunk_id for chunk_id, _ in search.search(1, "question", k=2)] == ["HR-01-OLD:3:1", "HR-01:3:1"]


def test_score_is_cosine_similarity(tmp_path):
    search = small(tmp_path, [[3, 4], [2, 0], [-1, 0]])
    assert [score for _, score in search.search(1, "question")] == pytest.approx([1.0, 0.6, -1.0], abs=ONE_STEP)


def test_equal_scores_go_in_chunk_id_order(tmp_path):
    search = small(tmp_path, [[1, 1]] * 9 + [[1, 0]])
    expected = ["S1-9:1:1", "S1-0:1:1", "S1-1:1:1"]
    assert [chunk_id for chunk_id, _ in search.search(1, "question", k=3)] == expected
    assert [chunk_id for chunk_id, _ in search.exact_search(1, "question", k=3)] == expected


def test_a_set_larger_than_the_search_width_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(baseline, "SEARCH_WIDTH", 2)
    with pytest.raises(ValueError, match="SEARCH_WIDTH"):
        small(tmp_path, [[1, 0], [0, 1]])
