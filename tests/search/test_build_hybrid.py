"""004 T2: the command that rebuilds and checks the Qdrant Edge index, with made-up data."""

import json
import re

import numpy as np
import pytest

from policylens.search import build_hybrid
from policylens.search.embeddings import DIMENSIONS, SavedVectors, text_hash, text_to_embed
from policylens.search.hybrid import HybridSearch


def vector_of(text):
    return np.random.default_rng(int(text_hash(text)[:12], 16)).normal(size=DIMENSIONS).astype(np.float32)


@pytest.fixture
def files(tmp_path):
    def write(name, rows):
        path = tmp_path / name
        path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        return path

    chunks = {
        n: [
            {"chunk_id": f"S{n}-{i:02}", "title": f"Title {n}", "heading": "Heading", "text": f"rule{i} leave laptop"}
            for i in range(size)
        ]
        for n, size in {1: 12, 2: 30}.items()
    }
    questions = [{"id": f"S{n}-00{i}", "set": n, "question": f"leave rule{i}"} for n in (1, 2) for i in range(3)]
    texts = [text_to_embed(c) for own in chunks.values() for c in own] + sorted({q["question"] for q in questions})
    saved = SavedVectors(tmp_path / "vectors.npz")
    saved.add(texts, np.stack([vector_of(t) for t in texts]), [1] * len(texts))
    return {
        "chunk_files": {n: write(f"set{n}.jsonl", own) for n, own in chunks.items()},
        "questions_file": write("questions.jsonl", questions),
        "vectors_file": saved.path,
        "index": tmp_path / "qdrant",
    }


def test_builds_and_passes_every_check_with_no_key_or_network(files, capsys):
    assert build_hybrid.main(**files) == 0
    out = capsys.readouterr().out
    assert "Set 1: 12 chunks indexed" in out
    assert "Set 2: 30 chunks indexed" in out
    assert "matches the exact calculation for 6 of 6" in out
    for name in ("asked twice", "after reopening", "after a rebuild"):
        assert f"the same {name} for 6 of 6" in out
    assert int(re.search(r"Set 1: (\d+) MB", out)[1]) > 10


def test_restores_a_deleted_index(files, capsys):
    import shutil

    build_hybrid.main(**files)
    shutil.rmtree(files["index"])
    assert build_hybrid.main(**files) == 0


def test_a_vector_difference_is_listed_and_fails(files, capsys, monkeypatch):
    real = HybridSearch.vector_search

    def misses_the_closest(self, number, question, k=10):
        results = real(self, number, question, k)
        return results[1:] if (number, question) == (2, "leave rule1") else results

    monkeypatch.setattr(HybridSearch, "vector_search", misses_the_closest)
    assert build_hybrid.main(**files) == 1
    out = capsys.readouterr().out
    assert "for 5 of 6" in out
    assert "S2-001: Qdrant" in out


def test_a_change_after_a_rebuild_is_named_and_fails(files, capsys, monkeypatch):
    real, builds = build_hybrid.build_index, []
    real_search = HybridSearch.hybrid_search

    def counted(*args):
        builds.append(1)
        real(*args)

    def reversed_after_the_second_build(self, number, question, k=10):
        results = real_search(self, number, question, k)
        return results[::-1] if len(builds) == 2 and question == "leave rule2" else results

    monkeypatch.setattr(build_hybrid, "build_index", counted)
    monkeypatch.setattr(HybridSearch, "hybrid_search", reversed_after_the_second_build)
    assert build_hybrid.main(**files) == 1
    out = capsys.readouterr().out
    assert "after a rebuild for 4 of 6" in out
    assert "different: S1-002, S2-002" in out


def test_a_missing_vector_stops_with_a_message(files, capsys):
    files["vectors_file"].unlink()
    assert build_hybrid.main(**files) == 1
    assert "no saved vector" in capsys.readouterr().err


def test_a_missing_chunk_file_stops(files, capsys):
    files["chunk_files"][1].unlink()
    assert build_hybrid.main(**files) == 1
    assert "policylens.ingestion" in capsys.readouterr().err


def test_no_score_is_shown(files, capsys):
    build_hybrid.main(**files)
    assert not re.search(r"recall|mrr|\bhits?\b", capsys.readouterr().out.lower())
