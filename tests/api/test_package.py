"""006 T1: the app folder holds Set 1 only, is complete, and is all the app needs."""

import json
import shutil
import subprocess
import sys

import numpy as np
import pytest

from policylens.api import package
from policylens.api.package import CHUNK_FILE, INDEX, MANIFEST, VECTORS, PackageProblem, checksums, load, main, make
from policylens.search.embeddings import DIMENSIONS, ROOT, SAVED_VECTORS, SavedVectors, text_hash, text_to_embed

needs_chunks = pytest.mark.skipif(
    not (CHUNK_FILE.exists() and SAVED_VECTORS.exists()), reason="chunk files or saved vectors not built"
)


def vector_of(text):
    return np.random.default_rng(int(text_hash(text)[:12], 16)).normal(size=DIMENSIONS).astype(np.float32)


def chunk(n, number=1):
    return {"chunk_id": f"S{number}-{n}", "set": number, "title": "Title", "heading": "Heading", "text": f"rule {n}"}


def write(path, chunks):
    path.write_text("".join(json.dumps(one) + "\n" for one in chunks))
    return path


@pytest.fixture
def made(tmp_path):
    source = write(tmp_path / "set1.jsonl", [chunk(n) for n in range(6)])
    make(source, vector_of, tmp_path / "app")
    return source, tmp_path / "app"


def test_the_folder_holds_what_the_app_needs_and_matches_its_checksums(made):
    source, folder = made
    assert {path.name for path in folder.iterdir()} == {"chunks.jsonl", VECTORS, INDEX, MANIFEST}
    assert (folder / "chunks.jsonl").read_bytes() == source.read_bytes()
    manifest = json.loads((folder / MANIFEST).read_text())
    assert (manifest["set"], manifest["chunks"]) == (1, 6)
    assert manifest["files"] == checksums(folder)
    assert not folder.with_name("app.unfinished").exists()


def test_it_opens_and_finds_the_closest_section(made):
    data = load(made[1])
    try:
        data.search.vector_of = vector_of
        assert data.search.vector_search(1, text_to_embed(chunk(4)), 1)[0][0] == "S1-4"
        assert len(data.chunks_by_id) == 6
    finally:
        data.close()


def test_a_set_2_chunk_stops_it_and_leaves_the_old_folder(made, tmp_path):
    folder = made[1]
    before = checksums(folder)
    with pytest.raises(PackageProblem, match="Set 1 chunks only"):
        make(write(tmp_path / "mixed.jsonl", [chunk(1), chunk(2, number=2)]), vector_of, folder)
    assert checksums(folder) == before


def test_a_failure_halfway_leaves_the_old_folder(made, monkeypatch):
    source, folder = made
    before = checksums(folder)
    monkeypatch.setattr(package, "build_index", lambda *_: (_ for _ in ()).throw(RuntimeError("stopped")))
    with pytest.raises(RuntimeError):
        make(source, vector_of, folder)
    assert checksums(folder) == before
    assert not folder.with_name("app.unfinished").exists()


def test_a_folder_with_other_files_is_never_replaced(made, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "mine.txt").write_text("keep")
    with pytest.raises(PackageProblem, match="other files"):
        make(made[0], vector_of, other)
    assert (other / "mine.txt").read_text() == "keep"


@pytest.mark.parametrize("damage", ["changed", "missing", "extra", "no manifest"])
def test_a_damaged_folder_is_never_used(made, damage):
    folder = made[1]
    if damage == "changed":
        (folder / "chunks.jsonl").write_text(json.dumps(chunk(9)) + "\n")
    elif damage == "missing":
        shutil.rmtree(folder / INDEX)
    elif damage == "extra":
        (folder / "set2.jsonl").write_text("{}")
    else:
        (folder / MANIFEST).unlink()
    with pytest.raises(PackageProblem, match="policylens.api.package"):
        load(folder)


def test_an_index_that_differs_from_the_chunks_is_never_used(made, tmp_path):
    changed = [{**chunk(n), "text": "another rule"} if n == 3 else chunk(n) for n in range(6)]
    make(write(tmp_path / "changed.jsonl", changed), vector_of, tmp_path / "other")
    shutil.rmtree(made[1] / INDEX)
    shutil.copytree(tmp_path / "other" / INDEX, made[1] / INDEX)
    with pytest.raises(PackageProblem, match="S1-3"):
        load(made[1])


def test_opening_and_searching_does_not_change_the_checksums(made):
    before = checksums(made[1])
    data = load(made[1])
    data.search.vector_of = vector_of
    data.search.vector_search(1, "anything", 3)
    data.close()
    assert checksums(made[1]) == before


def test_the_command_says_what_to_run_first(tmp_path, capsys):
    assert main(tmp_path / "none.jsonl", tmp_path / "none.npz", tmp_path / "app") == 1
    assert "policylens.ingestion" in capsys.readouterr().err


@needs_chunks
def test_the_real_folder_holds_406_chunks_and_nothing_from_set_2(tmp_path):
    folder = tmp_path / "app"
    assert main(folder=folder) == 0
    chunks = [json.loads(line) for line in (folder / "chunks.jsonl").read_text().splitlines()]
    assert len(chunks) == 406
    assert {one["set"] for one in chunks} == {1}
    own = {text_hash(text_to_embed(one)) for one in chunks}
    with np.load(folder / VECTORS) as file:
        assert set(file["hashes"]) == own
        assert file["vectors"].shape == (len(own), DIMENSIONS)
    assert [path.name for path in (folder / INDEX).iterdir()] == ["set1"]
    # Opening it compares every stored chunk with the 406, and finds any that shouldn't be there.
    load(folder).close()
    # No Set 2 document ID or long piece of its text appears in any file.
    set2 = [json.loads(line) for line in (CHUNK_FILE.parent / "set2.jsonl").read_text().splitlines()]
    marks = {one["doc_id"].encode() for one in set2} | {one["text"][:60].encode() for one in set2 if len(one["text"]) >= 60}
    set1_text = CHUNK_FILE.read_bytes()
    marks = {mark for mark in marks if mark not in set1_text}
    assert len(marks) > 100
    for path in folder.rglob("*"):
        if path.is_file():
            content = path.read_bytes().rstrip(b"\0")
            assert not [mark for mark in marks if mark in content], path.name


OPEN_ALONE = """
import sys
from pathlib import Path
folder, private = Path(sys.argv[1]), sys.argv[2]
def watch(event, arguments):
    if event in ("open", "os.listdir", "os.scandir") and str(arguments[0]).startswith(private):
        raise RuntimeError(f"opened {arguments[0]}")
sys.addaudithook(watch)
from policylens.api.package import load
data = load(folder)
print(len(data.chunks))
data.close()
"""


def test_the_app_folder_opens_with_every_other_data_folder_out_of_reach(made):
    command = [sys.executable, "-c", OPEN_ALONE, str(made[1]), str(ROOT / "data")]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    assert (done.returncode, done.stdout.strip()) == (0, "6"), done.stderr


def test_the_folder_stays_out_of_git():
    command = ["git", "-C", str(ROOT), "check-ignore", "-q", "data/app/manifest.json"]
    assert subprocess.run(command).returncode == 0
