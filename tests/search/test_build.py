"""003 T3: the build command, with a stand-in for OpenAI."""

import json

import numpy as np
import pytest

from policylens.search import build
from policylens.search.baseline import BaselineSearch
from policylens.search.embeddings import DIMENSIONS, EmbeddingError, text_hash


class StandIn:
    def __init__(self, fails=False):
        self.batches, self.fails = [], fails

    def __call__(self):
        return self.call

    def call(self, texts):
        if self.fails:
            raise EmbeddingError("OpenAI rejected the key")
        self.batches.append(texts)
        return [np.random.default_rng(int(text_hash(t)[:8], 16)).normal(size=DIMENSIONS).tolist() for t in texts]


def words(texts):
    return [len(text.split()) for text in texts]


@pytest.fixture
def files(tmp_path):
    def write(name, rows):
        path = tmp_path / name
        path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        return path

    def chunk(number, n):
        return {"chunk_id": f"S{number}-{n}", "title": f"Title {number}", "heading": "Heading", "text": f"text {n}"}

    return {
        "chunk_files": {n: write(f"set{n}.jsonl", [chunk(n, i) for i in range(size)]) for n, size in {1: 12, 2: 20}.items()},
        "questions_file": write(
            "questions.jsonl", [{"id": f"S{n}-00{i}", "set": n, "question": f"ask {n} {i}"} for n in (1, 2) for i in range(3)]
        ),
        "vectors_file": tmp_path / "vectors.npz",
        "index": tmp_path / "chroma",
        "count": words,
    }


def test_builds_both_sets_and_reports_a_match(files, capsys):
    assert build.main(**files, make_call=StandIn()) == 0
    out = capsys.readouterr().out
    assert "Set 1: 12 of 12 chunks indexed" in out
    assert "Set 2: 20 of 20 chunks indexed" in out
    assert "1,536 numbers each" in out
    assert "matches the exact calculation for 6 of 6" in out


def test_one_short_text_goes_first(files):
    stand_in = StandIn()
    build.main(**files, make_call=stand_in)
    assert stand_in.batches[0] == ["ask 1 0"]
    assert "ask 1 0" not in stand_in.batches[1]


def test_all_tokens_are_reported_once_and_a_second_run_pays_nothing(files, capsys):
    stand_in = StandIn()
    build.main(**files, make_call=stand_in)
    total = sum(words([text for batch in stand_in.batches for text in batch]))
    assert f"Tokens: {total} in total, {total} paid for" in capsys.readouterr().out
    again = StandIn()
    assert build.main(**files, make_call=again) == 0
    assert again.batches == []
    assert f"Tokens: {total} in total, 0 paid for" in capsys.readouterr().out


def test_a_rejected_key_stops_with_a_message(files, capsys):
    assert build.main(**files, make_call=StandIn(fails=True)) == 1
    assert "Stopped: OpenAI rejected the key" in capsys.readouterr().err
    assert not files["index"].exists()


def test_a_missing_chunk_file_stops_before_any_call(files, capsys):
    files["chunk_files"][2].unlink()
    stand_in = StandIn()
    assert build.main(**files, make_call=stand_in) == 1
    assert "policylens.ingestion" in capsys.readouterr().err
    assert stand_in.batches == []


def test_a_difference_is_listed_and_fails(files, capsys, monkeypatch):
    real = BaselineSearch.search

    def misses_the_closest(self, number, question, k=10):
        results = real(self, number, question, k)
        return results[1:] if question == "ask 2 1" else results

    monkeypatch.setattr(BaselineSearch, "search", misses_the_closest)
    assert build.main(**files, make_call=StandIn()) == 1
    out = capsys.readouterr().out
    assert "for 5 of 6" in out
    assert "S2-001: Chroma" in out


def test_no_score_is_shown(files, capsys):
    build.main(**files, make_call=StandIn())
    out = capsys.readouterr().out.lower()
    assert not any(word in out for word in ("recall", "mrr", "hit"))


def test_the_009_questions_are_embedded_too_and_only_they_are_paid_for(files, tmp_path, capsys):
    build.main(**files, make_call=StandIn())
    more = tmp_path / "complete.jsonl"
    more.write_text("\n".join(json.dumps({"id": f"C{n}-001", "set": n, "question": f"new {n}"}) for n in (1, 2)) + "\n")
    stand_in = StandIn()
    assert build.main(**files, make_call=stand_in, more_questions=more) == 0
    assert [text for batch in stand_in.batches for text in batch] == ["new 1", "new 2"]
    assert "matches the exact calculation for 8 of 8" in capsys.readouterr().out
