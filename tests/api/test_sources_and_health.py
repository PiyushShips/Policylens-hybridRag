"""006 T6: opening the section behind a citation, and saying whether the app is ready."""

import json
import os
import shutil
import subprocess
import sys

import httpx
import pytest

from policylens.api import package
from policylens.api.package import CHUNK_FILE, INDEX, MANIFEST
from policylens.api.settings import Limits
from policylens.search.embeddings import ROOT, SAVED_VECTORS
from scripts.api.memory import free_port
from test_app import PAGE, QUESTION, ask, folder, refusal, start, until  # noqa: F401
from tests_api_samples import made_folder

needs_chunks = pytest.mark.skipif(
    not (CHUNK_FILE.exists() and SAVED_VECTORS.exists()), reason="chunk files or saved vectors not built"
)


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    place = tmp_path_factory.mktemp("real") / "app"
    assert package.main(folder=place) == 0
    return place


@needs_chunks
def test_all_406_sections_open_and_equal_the_chunk_file(start, real):  # noqa: F811
    client = start(data=real)
    chunks = lines(CHUNK_FILE)
    assert len(chunks) == 406
    for chunk in chunks:
        response = client.get(f"/api/sources/{chunk['chunk_id']}")
        assert (response.status_code, response.json()) == (200, chunk)
    assert {"text", "title", "section", "heading", "first_page", "last_page", "effective_date", "status"} <= set(chunks[0])


@needs_chunks
def test_no_set_2_section_opens(start, real):  # noqa: F811
    client = start(data=real)
    others = lines(CHUNK_FILE.parent / "set2.jsonl")
    assert len(others) == 766
    for chunk in others[::10]:
        refusal(client.get(f"/api/sources/{chunk['chunk_id']}"), 404, "not_found")


@pytest.mark.parametrize("unknown", ["HR-90:99:1", "nothing", "hr-90:1:1", "..%2F..%2F.env", "%00", "é"])
def test_an_unknown_id_is_not_found(start, unknown):  # noqa: F811
    response = start().get(f"/api/sources/{unknown}")
    assert response.status_code == 404
    assert "HR-90" not in response.text and str(ROOT) not in response.text


def test_every_citation_and_section_in_an_answer_opens(start):  # noqa: F811
    client = start()
    answer = ask(client)[-1][1]
    for shown in answer["citations"] + answer["sections"]:
        opened = client.get(f"/api/sources/{shown['chunk_id']}").json()
        assert opened["text"]
        assert {key: opened[key] for key in shown if key not in ("rank", "score")} == {
            key: value for key, value in shown.items() if key not in ("rank", "score")
        }


def test_a_good_app_is_ready(start):  # noqa: F811
    response = start().get("/api/health")
    assert (response.status_code, response.json()) == (200, {"status": "ready"})


def damage(place, how):
    segment = next((place / INDEX / "set1/segments").iterdir())
    if how == "index missing":
        shutil.rmtree(place / INDEX)
    elif how == "index damaged":
        (segment / "segment.json").write_text("damaged")
    elif how == "sections in the index damaged":
        overwrite(segment / "payload_storage/page_0.dat")
    elif how == "section list in the index damaged":
        overwrite(segment / "payload_storage/tracker.dat")
    elif how == "index of other sections":
        other = made_folder(place.parent / "other", size=11)
        shutil.rmtree(place / INDEX)
        shutil.copytree(other / INDEX, place / INDEX)
    elif how == "sections changed":
        (place / "chunks.jsonl").write_text("{}\n")
    elif how == "no checksums":
        (place / MANIFEST).unlink()
    elif how == "nothing there":
        shutil.rmtree(place)


def overwrite(path):
    with path.open("r+b") as file:
        file.write(b"\xff" * min(4096, path.stat().st_size))


@pytest.mark.parametrize(
    "how",
    [
        "index missing", "index damaged", "sections in the index damaged", "section list in the index damaged",
        "index of other sections", "sections changed", "no checksums", "nothing there",
    ],
)  # fmt: skip
def test_a_bad_index_is_not_ready_and_the_app_keeps_running(start, tmp_path, caplog, how):  # noqa: F811
    (tmp_path / "other").mkdir()
    place = made_folder(tmp_path)
    damage(place, how)
    client = start(data=place)
    for _ in range(2):
        response = client.get("/api/health")
        assert (response.status_code, response.json()) == (503, {"status": "not ready"})
    refusal(client.get("/api/sources/HR-90:1:1"), 503, "not_ready")
    refusal(client.post("/api/ask", json={"question": QUESTION}), 503, "not_ready")
    assert client.openai.calls == 0
    assert "not ready:" in caplog.text and "policylens.api.package" in caplog.text


def test_neither_address_calls_openai_or_counts_towards_a_limit(start):  # noqa: F811
    client = start(limits=Limits(per_minute=1, per_day=1, everyone_per_day=1, at_once=1))
    for _ in range(20):
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/sources/HR-90:1:1").status_code == 200
    assert client.openai.calls == 0
    assert (client.store._everyone, sum(client.store._cost.values())) == (0, 0)
    assert ask(client)[-1][0] == "answer"
    assert client.get("/api/health").status_code == 200  # still open once every limit is reached
    assert client.get("/api/sources/HR-90:1:1").status_code == 200


@pytest.mark.parametrize("path", ["/api/health", "/api/sources/HR-90:1:1"])
def test_only_the_approved_page_can_read_them(start, path):  # noqa: F811
    client = start()
    assert client.get(path, headers={"Origin": PAGE}).headers["access-control-allow-origin"] == PAGE
    refusal(client.get(path, headers={"Origin": "https://evil.example"}), 403, "not_allowed")


@needs_chunks
def test_the_real_app_starts_with_one_command_is_ready_and_opens_a_source(real):
    port = free_port()
    environment = {**os.environ, "POLICYLENS_DATA": str(real), "PORT": str(port)}
    environment.pop("OPENAI_API_KEY", None)
    server = subprocess.Popen([sys.executable, "-m", "policylens.api"], cwd=ROOT, env=environment, stdout=subprocess.DEVNULL)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:

            def ready():
                try:
                    return client.get("/api/health").json() == {"status": "ready"}
                except httpx.TransportError:
                    return False

            until(ready, 30)
            chunk = lines(CHUNK_FILE)[0]
            assert client.get(f"/api/sources/{chunk['chunk_id']}").json() == chunk
    finally:
        server.terminate()
        server.wait(15)
