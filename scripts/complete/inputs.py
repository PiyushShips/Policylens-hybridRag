"""What the 009 run, judge, score and grade steps share: where files are, the frozen questions, and saved runs."""

import json
from dataclasses import dataclass, field
from pathlib import Path

from scripts.answers.files import PRIVATE, ROOT, TRACKED, FileProblem, counted_runs
from scripts.complete import questions as question_files
from scripts.eval.inputs import InputError, Inputs, sha256
from scripts.testset import questions as old_format
from scripts.testset.checks import CHUNK_FILES, load_chunks

RESULTS = ROOT / "eval/results/009-complete-answers"
SPENDING = RESULTS / "spending.json"
TRACKED_009 = (*TRACKED, "eval/complete")
OLD, NEW = VERSIONS = ("005", "009")
STATED, LEFT_OUT, CONTRADICTED = POINT_VERDICTS = ("stated", "left out", "contradicted")
GRADES = "hand-grades.json"


@dataclass(frozen=True)
class Places:
    """Every file these steps use, so that tests can point them somewhere else."""

    questions: Path = question_files.QUESTIONS
    old_points: Path = question_files.OLD_POINTS
    old_questions: Path = old_format.QUESTIONS
    report: Path = question_files.REPORT  # says which version of the questions was frozen
    chunks: dict[int, Path] = field(default_factory=lambda: dict(CHUNK_FILES))
    sample: Path = ROOT / "eval/complete/hand-sample.json"
    results: Path = RESULTS
    private: Path = PRIVATE
    spending: Path = SPENDING
    repository: Path = ROOT


def load_inputs(part: str, places: Places = Places()) -> Inputs:
    """The questions of one part, and the chunks. Tuning is the 20 new questions and the 35 old ones.

    The other part's questions aren't returned, so a tuning run has no final question to use.
    """
    for path in places.chunks.values():
        if not path.exists():
            raise InputError(f"{path.name} is missing. Run `uv run python -m policylens.ingestion` first")
    try:
        new, old_points = old_format.load(places.questions), old_format.load(places.old_points)
        old = [q for q in old_format.load(places.old_questions) if (q["set"], q["part"]) == (1, "tuning")]
        frozen = json.loads(places.report.read_text(encoding="utf-8"))["frozen"]
    except (OSError, KeyError, json.JSONDecodeError, old_format.QuestionFileError) as error:
        raise InputError(f"can't read the questions: {error}")
    checksum = question_files.files_sha256(places.questions, places.old_points)
    if not frozen or frozen["questions_sha256"] != checksum:
        raise InputError("the questions aren't the frozen ones. Run `uv run python -m scripts.complete.questions`")

    questions = [question for question in new if question["part"] == part]
    if part == "tuning":
        points = {record["id"]: record for record in old_points}
        if set(points) != {question["id"] for question in old if question["answerable"]}:
            raise InputError("the old tuning questions and their points don't match")
        for question in old:
            own = points.get(question["id"], {"needed": [], "extra": []})
            kept = {key: question[key] for key in ("id", "set", "part", "answerable", "question")}
            questions.append({**kept, "needed": own["needed"], "extra": own["extra"]})

    chunks_by_set = {number: load_chunks(path) for number, path in places.chunks.items()}
    known = {question_files.section_key(chunk) for chunks in chunks_by_set.values() for chunk in chunks}
    unknown = [q["id"] for q in questions if not set(question_files.needed_sections(q)) <= known]
    if unknown:
        raise InputError(f"a needed section matches no chunk: {', '.join(unknown[:5])}")
    return Inputs(
        questions,
        chunks_by_set,
        frozen["version"],
        {
            "questions_and_points_sha256": checksum,
            "old_questions_sha256": sha256(places.old_questions),
            **{f"chunks_set{number}_sha256": sha256(path) for number, path in places.chunks.items()},
        },
    )


def kind_of_run(part: str, version: str) -> str:
    """The end of an answer file's name, such as "tuning-009"."""
    return f"{part}-{version}"


def reported_run(version: str, results: Path = RESULTS) -> Path:
    """The first final run of a version. It is the one that is graded and reported, even if the second is better (R13)."""
    runs = counted_runs(kind_of_run("final", version), results)
    if not runs:
        raise FileProblem(f"there is no final run of the {version} version yet")
    return runs[0]


def judged_file(answers_file: Path) -> Path:
    return answers_file.with_name(f"{answers_file.stem}-judged.json")
