"""T6: the full command gives the right output, every time, without a network."""

import json
import platform
import re
import shutil
import socket
import subprocess
import sys
from types import SimpleNamespace

import pytest

from policylens.ingestion.documents import DATA, FETCH_COMMAND, set1_documents, set2_documents
from policylens.ingestion.report import ROOT, share

RUN = [sys.executable, "-m", "policylens.ingestion"]
OFFLINE = {
    "Darwin": ["sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"],
    "Linux": ["unshare", "--map-root-user", "--net"],
}.get(platform.system(), [])


def options(data, out):
    return ["--data", data, "--chunks", out / "chunks", "--reports", out / "reports"]


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    """Two full runs, side by side, both offline. The second has no answer key."""
    if any(not d.path.exists() for d in set2_documents()):
        pytest.skip(f"some GSA PDFs aren't in git; run: {FETCH_COMMAND}")
    if not OFFLINE or not shutil.which(OFFLINE[0]):
        pytest.skip("no way to switch the network off here")
    folder = tmp_path_factory.mktemp("runs")
    copy = folder / "data"
    shutil.copytree(DATA / "synthetic" / "pdf", copy / "synthetic" / "pdf")
    shutil.copytree(DATA / "gsa", copy / "gsa")
    assert not (copy / "synthetic" / "reference").exists()

    outputs = [folder / "first", folder / "second"]
    processes = [
        subprocess.Popen(
            [*OFFLINE, *RUN, *options(data, out)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for data, out in zip([DATA, copy], outputs)
    ]
    for process in processes:
        _, errors = process.communicate(timeout=300)
        assert process.returncode == 0, errors
    return outputs


@pytest.fixture(params=[1, 2])
def output(runs, request):
    number = request.param
    lines = (runs[0] / "chunks" / f"set{number}.jsonl").read_text(encoding="utf-8").splitlines()
    report = json.loads((runs[0] / "reports" / f"report-set{number}.json").read_text())
    return SimpleNamespace(set=number, chunks=[json.loads(x) for x in lines], report=report)


def test_the_network_really_is_off(runs):
    with socket.create_server(("127.0.0.1", 0)) as server:
        code = f"import socket; socket.create_connection({server.getsockname()!r}, 5)"
        assert subprocess.run([sys.executable, "-c", code]).returncode == 0
        blocked = subprocess.run([*OFFLINE, sys.executable, "-c", code], capture_output=True)
        assert blocked.returncode != 0


@pytest.mark.parametrize("name", ["set1.jsonl", "set2.jsonl"])
def test_runs_are_identical_without_the_answer_key(runs, name):
    first, second = [(out / "chunks" / name).read_bytes() for out in runs]
    assert first and first == second


def test_output_has_exactly_the_expected_documents(output):
    expected = [d.doc_id for d in (set1_documents() if output.set == 1 else set2_documents())]
    assert list(dict.fromkeys(c["doc_id"] for c in output.chunks)) == expected
    assert {c["set"] for c in output.chunks} == {output.set}
    assert output.report["documents"] == len(expected) == (40 if output.set == 1 else 10)


def test_chunks_are_complete(output):
    for chunk in output.chunks:
        assert len(chunk) == 14
        assert all(value not in ("", None) for value in chunk.values())
    if output.set == 1:
        assert output.report["chunks_with_unknown"] == {}


def test_superseded_documents(output):
    by_document = {}
    for chunk in output.chunks:
        by_document.setdefault(chunk["doc_id"], set()).add(chunk["status"])
    assert all(len(status) == 1 for status in by_document.values())
    superseded = sorted(d for d, status in by_document.items() if status == {"superseded"})
    assert superseded == output.report["superseded_documents"]
    assert len(superseded) == (5 if output.set == 1 else 1)


def test_no_repeated_page_text(output):
    for chunk in output.chunks:
        assert "Synthetic policies for a fictional company" not in chunk["text"]
        assert "Docusign Envelope ID" not in chunk["text"]
        assert not re.search(r"Page \d+ of \d+|\.{8}", chunk["text"])


def test_report_matches_the_chunks(output):
    report, chunks = output.report, output.chunks
    assert report["chunks"] == len(chunks)
    assert report["pages"] == sum(d["pages"] for d in report["by_document"].values())
    assert report["longest_chunk_words"] <= report["settings"]["max_words"] == 400
    assert report["chunks_over_limit"] == []
    for doc_id, entry in report["by_document"].items():
        own = [c for c in chunks if c["doc_id"] == doc_id]
        assert entry["chunks"] == len(own)
        unknown = sum(c["section"] == "unknown" for c in own)
        assert entry["chunks_with_unknown_section"] == unknown


def test_text_kept_meets_the_target(output):
    kept = output.report["metrics"]["text_kept"]
    assert kept["target"] == 0.99
    assert kept["met"]
    assert all(d["text_kept"] >= 0.99 for d in output.report["by_document"].values())


def test_shares_are_rounded_down():
    assert share(99_999, 100_000) == 0.9999
    assert share(1, 1) == 1


def test_a_missing_file_stops_the_command(tmp_path):
    shutil.copytree(DATA / "gsa", tmp_path / "data" / "gsa")
    out = tmp_path / "out"
    done = subprocess.run(
        [*RUN, *options(tmp_path / "data", out)], cwd=ROOT, capture_output=True, text=True
    )
    assert done.returncode == 1
    assert "HR-01.pdf is missing" in done.stderr
    assert not out.exists()
