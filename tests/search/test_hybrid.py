"""004 T1: the Qdrant Edge index and hybrid search, with made-up data in the real engine."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from qdrant_edge import EdgeShard, PointVectors, UpdateOperation

from policylens.search import hybrid
from policylens.search.embeddings import DIMENSIONS, EmbeddingError, SavedVectors, text_hash, text_to_embed
from policylens.search.hybrid import HybridSearch, IndexProblem, build_index, merge, saved_only
from policylens.search.ranking import ranked, unit

ROOT = Path(__file__).resolve().parents[2]
SIZES = {1: 406, 2: 766}
WORDS = [f"word{n}" for n in range(800)]


def make_chunk(number, n, text, **changes):
    return {
        "chunk_id": f"S{number}-{n:03}",
        "set": number,
        "doc_id": f"D{number}-{n}",
        "title": f"Policy{number}x{n}",
        "heading": "Heading",
        "status": "current",
        "chapter": "none",
        "section": "1",
        "first_page": 1,
        "last_page": 2,
        "text": text,
        **changes,
    }


def vector_of(text):
    """A made-up vector that is always the same for the same text."""
    return np.random.default_rng(int(text_hash(text)[:12], 16)).normal(size=DIMENSIONS).astype(np.float32)


def random_text(rng, low, high):
    return " ".join(rng.choice(WORDS, int(rng.integers(low, high))))


@pytest.fixture(scope="module")
def data():
    """Both sets at their real sizes, some repeated texts to force ties, and 150 questions."""
    rng = np.random.default_rng(1)
    chunks = {n: [make_chunk(n, i, random_text(rng, 20, 400)) for i in range(size)] for n, size in SIZES.items()}
    for number in chunks:
        for i in range(0, 40, 2):
            chunks[number][i + 1]["text"] = chunks[number][i]["text"]
    return chunks, [random_text(rng, 6, 12) for _ in range(150)]


@pytest.fixture(scope="module")
def full(data, tmp_path_factory):
    path = tmp_path_factory.mktemp("index")
    build_index(data[0], vector_of, path)
    with HybridSearch(data[0], vector_of, path) as search:
        yield search


@pytest.fixture
def small(tmp_path):
    """Build and open one small set. Each text can be given its own direction."""
    opened = []

    def make(texts, directions=None, question=(1, 0), titles=None):
        chunks = [make_chunk(1, n, text) for n, text in enumerate(texts)]
        for chunk, title in zip(chunks, titles or []):
            chunk["title"] = title
        known = {text_to_embed(c): d for c, d in zip(chunks, directions or [])}

        def look_up(text):
            if directions is None:
                return vector_of(text)
            vector = np.zeros(DIMENSIONS, dtype=np.float32)
            direction = known.get(text, question)
            vector[: len(direction)] = direction
            return vector

        path = tmp_path / f"index{len(opened)}"
        build_index({1: chunks}, look_up, path)
        opened.append(HybridSearch({1: chunks}, look_up, path))
        return opened[-1]

    yield make
    for search in opened:
        search.close()


def ids(results):
    return [chunk_id for chunk_id, _ in results]


# The index (R1, R2, R4)


@pytest.mark.parametrize("number", [1, 2])
def test_index_holds_every_chunk_once_and_unchanged(full, data, number):
    from qdrant_edge import ScrollRequest

    records, _ = full._shards[number].scroll(ScrollRequest(limit=2_000, with_payload=True))
    stored = [{key: value for key, value in r.payload.items() if key != "search_text"} for r in records]
    assert len(stored) == SIZES[number]
    assert sorted(stored, key=lambda c: c["chunk_id"]) == data[0][number]


@pytest.mark.parametrize("number", [1, 2])
def test_results_only_come_from_the_set_asked(full, data, number):
    for question in data[1]:
        for search in (full.vector_search, full.keyword_search, full.hybrid_search):
            assert all(chunk_id.startswith(f"S{number}-") for chunk_id in ids(search(number, question)))


def test_adding_chunks_to_one_set_does_not_change_the_other(full, data, tmp_path):
    chunks, questions = data
    more = {1: chunks[1], 2: chunks[2] + [make_chunk(2, 900 + n, " ".join(WORDS[:300])) for n in range(50)]}
    build_index(more, vector_of, tmp_path)
    with HybridSearch(more, vector_of, tmp_path) as search:
        assert [search.hybrid_search(1, q) for q in questions] == [full.hybrid_search(1, q) for q in questions]
        for question in questions:
            now, before = search.keyword_search(1, question), full.keyword_search(1, question)
            assert ids(now) == ids(before)
            # Keyword scores differ by about 0.000002 between builds, so one can round to the next value.
            assert [score for _, score in now] == pytest.approx([score for _, score in before], abs=1.01e-4)


def test_a_word_only_in_the_title_finds_its_chunk(small):
    search = small(["same text", "same text"], titles=["Expenses", "Parental Leave"])
    assert ids(search.keyword_search(1, "parental")) == ["S1-001"]


# Words (spec decision 2)


def test_password_finds_passwords(small):
    search = small(["Passwords must be long.", "Laptops must be locked."])
    assert ids(search.keyword_search(1, "PASSWORD")) == ["S1-000"]


def test_a_question_of_only_stopwords_finds_nothing_by_keyword(small):
    search = small(["I can do what my manager says.", "How do I ask?"])
    assert search.keyword_search(1, "How do I do my what?") == []
    assert len(search.hybrid_search(1, "How do I do my what?")) == 2  # the vector list still answers


# Merging (R6)


def test_chunks_found_by_only_one_list_both_reach_the_merged_list(small):
    # 30 chunks sit closer in meaning than chunk 30, which is the only one with the word.
    texts = [f"filler{n}" for n in range(30)] + ["zebra"]
    search = small(texts, directions=[(1, 0.01 * n) for n in range(30)] + [(-1, 0)])
    assert "S1-030" not in ids(search.vector_search(1, "zebra", k=20))
    merged = ids(search.hybrid_search(1, "zebra"))
    assert merged[:2] == ["S1-000", "S1-030"]
    assert ids(search.keyword_search(1, "zebra")) == ["S1-030"]


def test_merged_scores_and_order_worked_out_by_hand():
    # a: 1/2 + 1/4 = 0.75.  b: 1/3 + 1/2 = 0.833333.  c: 1/4.  d: 1/3
    assert merge(["a", "b", "c"], ["b", "d", "a"]) == [("b", 0.833333), ("a", 0.75), ("d", 0.333333), ("c", 0.25)]


def test_equal_merged_scores_follow_the_vector_list():
    # z and a swap places in the two lists, so both get 1/2 + 1/3
    assert ids(merge(["z", "a"], ["a", "z"])) == ["z", "a"]
    # one first place each: the chunk in the vector list wins
    assert ids(merge(["z"], ["a"])) == ["z", "a"]


def test_an_old_version_does_not_win_a_tie_by_its_name():
    assert ids(merge(["HR-01:3", "HR-01-OLD:3"], ["HR-01-OLD:3", "HR-01:3"]))[0] == "HR-01:3"


def test_merge_keeps_only_k():
    assert len(merge([f"v{n}" for n in range(20)], [f"k{n}" for n in range(20)])) == 10


def test_each_list_gives_20_to_the_merge(full, data):
    question = data[1][0]
    vector, keyword = (ids(s(2, question, 20)) for s in (full.vector_search, full.keyword_search))
    assert len(vector) == len(keyword) == 20
    assert full.hybrid_search(2, question) == merge(vector, keyword)


# The control and repeatable order (R7, R8)


@pytest.mark.parametrize("number", [1, 2])
def test_vector_search_matches_the_exact_calculation(full, data, number):
    chunks, questions = data
    vectors = unit(np.stack([vector_of(text_to_embed(chunk)) for chunk in chunks[number]]))
    for question in questions:
        scores = vectors @ unit(vector_of(question))
        # The same tie rule as the search: these made-up scores are sometimes only 0.000004 apart.
        expected = ranked([(c["chunk_id"], score) for c, score in zip(chunks[number], scores, strict=True)], 10)
        assert ids(full.vector_search(number, question)) == ids(expected)


def test_equal_scores_in_one_list_go_in_chunk_id_order(small):
    search = small(["same words here"] * 8, directions=[(1, 1)] * 8, titles=["Title"] * 8)
    expected = [f"S1-00{n}" for n in range(8)]
    assert ids(search.vector_search(1, "words")) == expected
    assert ids(search.keyword_search(1, "words")) == expected


def test_three_builds_give_the_same_results(full, data, tmp_path):
    chunks, questions = data
    first = [full.hybrid_search(number, q) for number in SIZES for q in questions]
    for name in ("second", "third"):
        build_index(chunks, vector_of, tmp_path / name)
        with HybridSearch(chunks, vector_of, tmp_path / name) as search:
            assert [search.hybrid_search(number, q) for number in SIZES for q in questions] == first


# Problems that stop the search (R14, R15)


@pytest.fixture
def built(tmp_path):
    chunks = {1: [make_chunk(1, n, f"text {n}") for n in range(4)]}
    build_index(chunks, vector_of, tmp_path)
    return chunks, tmp_path


def problem(chunks, path, look_up=vector_of):
    with pytest.raises(IndexProblem) as caught:
        HybridSearch(chunks, look_up, path)
    return str(caught.value)


def test_a_missing_index_is_named(built):
    chunks, path = built
    assert "Set 1 index is missing" in problem(chunks, path / "nowhere")


def test_an_index_that_cannot_be_read_is_named(built):
    chunks, path = built
    (path / "set1/edge_config.json").write_text("not a config")
    assert "Set 1 index can't be opened" in problem(chunks, path)


def test_an_index_in_use_is_explained(built):
    chunks, path = built
    with HybridSearch(chunks, vector_of, path):
        assert "another program" in problem(chunks, path)


def test_a_chunk_missing_from_the_index_is_named(built):
    chunks, path = built
    chunks[1].append(make_chunk(1, 9, "new"))
    assert "S1-009 is missing" in problem(chunks, path)


def test_an_extra_chunk_in_the_index_is_named(built):
    chunks, path = built
    chunks[1].pop()
    assert "S1-003 isn't in the chunk file" in problem(chunks, path)


def test_a_changed_chunk_is_named(built):
    chunks, path = built
    chunks[1][2]["last_page"] = 3
    assert "S1-002 is different" in problem(chunks, path)


def test_a_changed_vector_is_named(built):
    chunks, path = built
    shard = EdgeShard.load(str(path / "set1"))
    shard.update(UpdateOperation.update_vectors([PointVectors(id=1, vector={"dense": vector_of("other").tolist()})]))
    shard.flush()
    shard.close()
    assert "S1-001 has a different vector" in problem(chunks, path)


def test_the_index_can_be_opened_again_after_a_problem(built):
    chunks, path = built
    changed = {1: [{**chunk, "last_page": 9} for chunk in chunks[1]]}
    problem(changed, path)
    HybridSearch(chunks, vector_of, path).close()


def test_text_with_no_saved_vector_stops_and_leaves_the_index_alone(built):
    chunks, path = built
    saved = SavedVectors(path / "vectors.npz")
    with pytest.raises(EmbeddingError, match="no saved vector"):
        build_index(chunks, saved_only(saved), path)
    HybridSearch(chunks, vector_of, path).close()


def test_a_question_with_no_saved_vector_stops(built):
    chunks, path = built
    saved = SavedVectors(path / "vectors.npz")
    texts = [text_to_embed(chunk) for chunk in chunks[1]]
    saved.add(texts, np.stack([vector_of(t) for t in texts]), [1] * len(texts))
    with HybridSearch(chunks, saved_only(saved), path) as search:
        with pytest.raises(EmbeddingError, match="no saved vector"):
            search.hybrid_search(1, "a new question")


# Settings and surroundings


def test_settings_equal_the_plan():
    assert (hybrid.LIST_SIZE, hybrid.BM25_K, hybrid.BM25_B, hybrid.RRF_CONSTANT) == (20, 1.2, 0.75, 2)
    assert (hybrid.KEYWORD_DECIMALS, hybrid.MERGED_DECIMALS) == (4, 6)


def test_hybrid_search_does_not_load_chroma():
    code = "import sys, policylens.search.hybrid; sys.exit('chromadb' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0


def test_the_index_is_ignored_by_git():
    command = ["git", "-C", str(ROOT), "check-ignore", "-q", "data/qdrant/set2/edge_config.json"]
    assert subprocess.run(command).returncode == 0
