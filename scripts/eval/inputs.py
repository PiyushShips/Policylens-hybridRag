"""Load the questions and chunks for an eval, and stop if anything is wrong with them (R20)."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from scripts.testset.checks import CHUNK_FILES, check_sections, load_chunks, section_key, section_ref
from scripts.testset.questions import QUESTIONS, QuestionFileError, load, validate


class InputError(Exception):
    """The eval can't run. The message says what is wrong."""


@dataclass(frozen=True)
class Inputs:
    questions: list[dict]
    chunks_by_set: dict[int, list[dict]]
    version: str
    checksums: dict[str, str]

    @property
    def chunks_by_id(self) -> dict[str, dict]:
        return {chunk["chunk_id"]: chunk for chunks in self.chunks_by_set.values() for chunk in chunks}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_inputs(questions_file: Path = QUESTIONS, chunk_files: dict[int, Path] = CHUNK_FILES) -> Inputs:
    for path in chunk_files.values():
        if not path.exists():
            raise InputError(f"{path.name} is missing. Run `uv run python -m policylens.ingestion` first")
    try:
        questions = load(questions_file)
    except (OSError, QuestionFileError) as error:
        raise InputError(f"can't read the questions: {error}")
    errors = validate(questions)
    if errors or not questions:
        raise InputError(f"{questions_file.name} has format errors: {'; '.join(errors[:5]) or 'it is empty'}")
    versions = sorted({question["version"] for question in questions})
    if len(versions) > 1:
        raise InputError(f"{questions_file.name} mixes test set versions {', '.join(versions)}")

    chunks_by_set = {number: load_chunks(path) for number, path in chunk_files.items()}
    failures = check_sections(questions, chunks_by_set)["failures"]
    if failures:
        listed = "; ".join(f"{f['id']} ({section_ref(section_key(f['section']))})" for f in failures[:5])
        raise InputError(f"{len(failures)} correct section(s) match no chunk: {listed}")
    return Inputs(
        questions,
        chunks_by_set,
        versions[0],
        {
            "questions_sha256": sha256(questions_file),
            **{f"chunks_set{number}_sha256": sha256(path) for number, path in chunk_files.items()},
        },
    )
