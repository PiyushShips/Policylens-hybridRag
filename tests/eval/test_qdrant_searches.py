"""004 T3: both Qdrant searches in the eval script, on made-up chunks and vectors.

The questions are the real ones, but the chunks hold no real policy text and the
vectors are random, so no real score is made.
"""

import json
from functools import partial

import numpy as np
import pytest
from test_run_command import MARKER, run, setup  # noqa: F401  (setup is a fixture)

from policylens.search.embeddings import DIMENSIONS, SavedVectors, text_hash
from policylens.search.hybrid import build_index
from scripts.eval import run as run_module
from scripts.eval.inputs import load_inputs
from scripts.eval.run import SEARCHES, all_texts, prepare_baseline, prepare_qdrant, qdrant_settings

SHARED = {
    "embedding_model": "text-embedding-3-small",
    "embedding_dimensions": 1536,
    "chunk_text_embedded": "title, heading unless unknown, blank line, chunk text",
    "question_text_embedded": "as written",
    "closeness": "cosine similarity",
    "results_per_question": 10,
    "recall_top": 5,
    "mrr_top": 10,
    "score_decimals": 5,
    "database": "Qdrant Edge",
    "vector_search": "exact",
    "reranking": False,
    "question_rewriting": False,
    "status_filter": False,
}


def vector_of(text):
    return np.random.default_rng(int(text_hash(text)[:12], 16)).normal(size=DIMENSIONS).astype(np.float32)


@pytest.fixture
def ready(setup, tmp_path):  # noqa: F811
    """Saved vectors and a built index for the made-up chunks."""
    inputs = load_inputs(setup["questions_file"], setup["chunk_files"])
    texts = list(dict.fromkeys(all_texts(inputs)))
    saved = SavedVectors(tmp_path / "vectors.npz")
    saved.add(texts, np.stack([vector_of(t) for t in texts]), [2] * len(texts))
    build_index(inputs.chunks_by_set, saved.vector, tmp_path / "qdrant")
    places = {"vectors_file": saved.path, "index": tmp_path / "qdrant"}
    searches = {
        "qdrant-vector": partial(prepare_qdrant, keywords=False, **places),
        "hybrid": partial(prepare_qdrant, keywords=True, **places),
        "baseline": partial(prepare_baseline, vectors_file=saved.path, index=tmp_path / "chroma"),
    }
    return setup, searches, places


def go(ready, name):
    setup, searches, _ = ready
    return run_module.main([name, "--reason", "a test"], searches=searches, **setup)


def files(ready, folder="004-hybrid"):
    return sorted((ready[0]["results"] / folder).glob("*.json"))


@pytest.mark.parametrize("name", ["qdrant-vector", "hybrid"])
def test_runs_from_start_to_finish(ready, name):
    assert go(ready, name) == 0
    [path] = files(ready)
    assert path.stem.endswith(f"-{name}")
    text = path.read_text()
    record = json.loads(text)
    assert record["run"]["search"] == name
    assert record["database"] == {"name": "Qdrant Edge", "version": "0.10.0"}
    assert record["tokens"]["paid_in_this_run"] == 0
    assert len(record["questions"]) == 150
    assert [record["scores"][g]["questions"] for g in ("set1_final", "set1_tuning", "set2")] == [72, 30, 25]
    assert MARKER not in text


def test_the_two_searches_and_the_baseline_use_the_same_vectors(ready):
    for name in ("qdrant-vector", "hybrid", "baseline"):
        assert go(ready, name) == 0
    records = [json.loads(p.read_text()) for p in files(ready) + files(ready, "003-baseline")]
    assert len({r["inputs"]["vectors_sha256"] for r in records}) == 1
    assert len({r["tokens"]["all_vectors"] for r in records}) == 1


def test_the_control_gives_the_same_results_as_the_baseline(ready):
    go(ready, "qdrant-vector")
    go(ready, "baseline")
    control, baseline = (json.loads(files(ready, f)[0].read_text()) for f in ("004-hybrid", "003-baseline"))
    top_5 = [[[r[0] for r in line["results"][:5]] for line in record["questions"]] for record in (control, baseline)]
    assert top_5[0] == top_5[1]
    assert control["scores"] == baseline["scores"]
    assert baseline["database"]["name"] == "Chroma"
    assert baseline["exact_check"]["scores_match"] is True


def test_hybrid_uses_keywords_and_the_control_does_not(ready):
    go(ready, "qdrant-vector")
    go(ready, "hybrid")
    records = {r["run"]["search"]: r for r in (json.loads(p.read_text()) for p in files(ready))}
    assert records["hybrid"]["questions"] != records["qdrant-vector"]["questions"]


def test_settings_equal_the_plan():
    assert qdrant_settings(keywords=False) == {**SHARED, "keyword_search": False, "equal_scores": "chunk ID order"}
    assert qdrant_settings(keywords=True) == {
        **SHARED,
        "keyword_search": True,
        "keyword_text": "same text as embedded",
        "keyword_ranking": "BM25",
        "bm25_k": 1.2,
        "bm25_b": 0.75,
        "word_handling": "lowercase, split into words, English stemming, English stopwords removed",
        "keyword_score_decimals": 4,
        "list_size": 20,
        "merge": "reciprocal rank fusion, equal weights",
        "rrf_constant": 2,
        "merged_score_decimals": 6,
        "equal_scores": "vector list order, then chunk ID order",
    }


def test_the_command_offers_all_three_searches():
    assert set(SEARCHES) == {"baseline", "qdrant-vector", "hybrid"}
    assert SEARCHES["qdrant-vector"].keywords == {"keywords": False}
    assert SEARCHES["hybrid"].keywords == {"keywords": True}


# Problems that stop the run and save nothing (R14, R15)


def stops(ready, capsys, message):
    assert go(ready, "hybrid") == 1
    assert message in capsys.readouterr().err
    assert files(ready) == []


def edit_chunks(ready, change):
    path = ready[0]["chunk_files"][1]
    chunks = [json.loads(line) for line in path.read_text().splitlines()]
    change(chunks)
    path.write_text("\n".join(json.dumps(chunk) for chunk in chunks) + "\n")


def test_a_missing_index_stops(ready, capsys):
    import shutil

    shutil.rmtree(ready[2]["index"])
    stops(ready, capsys, "Set 1 index is missing")


def test_a_chunk_missing_from_the_index_stops(ready, capsys):
    # The same text as chunk 0, so it has a saved vector but isn't in the index.
    edit_chunks(ready, lambda chunks: chunks.append({**chunks[0], "chunk_id": "set1-new"}))
    stops(ready, capsys, "set1-new is missing")


def test_a_changed_chunk_stops(ready, capsys):
    edit_chunks(ready, lambda chunks: chunks[4].update(status="superseded"))
    stops(ready, capsys, "set1-chunk4 is different")


@pytest.mark.parametrize("kind", ["chunk", "question"])
def test_text_with_no_saved_vector_stops_without_calling_openai(ready, capsys, monkeypatch, kind):
    def called(*args):
        raise AssertionError("OpenAI was called")

    monkeypatch.setattr("policylens.search.embeddings.openai_call", called)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-made-up")
    if kind == "chunk":
        edit_chunks(ready, lambda chunks: chunks[0].update(text="new text"))
    else:
        path = ready[0]["questions_file"]
        questions = [json.loads(line) for line in path.read_text().splitlines()]
        questions[0]["question"] = "A new question?"
        path.write_text("\n".join(json.dumps(q) for q in questions) + "\n")
    stops(ready, capsys, "no saved vector")


def test_the_index_is_closed_after_a_run_so_it_can_run_again(ready):
    assert go(ready, "hybrid") == 0
    assert go(ready, "hybrid") == 0
    first, second = (json.loads(path.read_text())["questions"] for path in files(ready))
    assert first == second
