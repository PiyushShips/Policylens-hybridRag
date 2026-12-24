"""009 T1: the question format and its checks (R1-R4), on made-up files."""

import copy
import csv
import json

import pytest

from scripts.complete import questions as q
from scripts.testset.checks import CHUNK_FILES, load_chunks

FIELDNAMES = ["question_id", "kind", "number", "text", "evidence", "search_terms", "cleared_chunks", "reviewed_by", "date", "note"]
COLUMNS = [(1, "tuning", 16, 4), (1, "final", 32, 8), (2, "final", 16, 4)]
OLD_SECTION = "90"


def sentence(section, number):
    return f"Rule {section} point {number} allows {section}{number} blue widgets each week."


def made_up_chunks(number, doc_id):
    """100 sections, each with two numbered paragraphs."""
    return [
        {
            "chunk_id": f"{doc_id}:{s}:1", "set": number, "doc_id": doc_id, "chapter": "none", "section": str(s),
            "status": "current",
            "text": f"{s}. Heading\n\n{s}.1 {sentence(s, 1)}\n\n{s}.2 {sentence(s, 2)}",
        }
        for s in range(1, 101)
    ]


CHUNKS = {1: made_up_chunks(1, "XX-01"), 2: made_up_chunks(2, "pub-doc") + made_up_chunks(2, "closed-doc")}


def point(doc_id, section, number=1, text=None):
    return {
        "text": text or f"Up to {section}{number} widgets", "doc_id": doc_id, "chapter": "none",
        "section": str(section), "paragraph": f"{section}.{number}",
    }


def new_question(id, number, part, needed, extra=()):
    return {
        "id": id, "set": number, "part": part, "answerable": bool(needed), "version": "2.0",
        "question": f"Sample wording for {id}?", "needed": list(needed), "extra": list(extra),
        "gap": "" if needed else "No section mentions this",
    }


def old_question(id, number, part, section):
    return {
        "id": id, "set": number, "part": part, "type": "fact", "question": f"Earlier wording {id}?", "answerable": True,
        "answer": "x", "sections": [{"doc_id": "XX-01" if number == 1 else "pub-doc", "chapter": "none", "section": section}],
        "paragraphs": [f"{section}.1"] if number == 1 else [], "also_acceptable": [], "rule_ids": [], "gap_id": "",
        "written_by": "claude", "style": "normal", "version": "1.1",
    }


class Files:
    """A complete, valid made-up set that each test can break in one way."""

    def __init__(self, folder):
        self.folder = folder
        self.old = [old_question("S1-001", 1, "tuning", OLD_SECTION), old_question("S2-001", 2, "final", OLD_SECTION)]
        self.old_points = [{"id": "S1-001", "version": "2.0", "needed": [point("XX-01", OLD_SECTION)], "extra": []}]
        self.questions, section, count = [], {1: 0, 2: 0}, {1: 0, 2: 0}
        for number, part, answerable, unanswerable in COLUMNS:
            doc_id = "XX-01" if number == 1 else "pub-doc"
            for i in range(answerable + unanswerable):
                needed = []
                if i < answerable:
                    # The first half of each column needs two sections.
                    for _ in range(2 if i < answerable / 2 else 1):
                        section[number] += 1
                        needed.append(point(doc_id, section[number]))
                count[number] += 1
                self.questions.append(new_question(f"C{number}-{count[number]:03d}", number, part, needed))
        self.questions[0]["extra"] = [point("XX-01", 1, 2)]
        self.log = "# Log\n\n## 2.0 (2026-12-24)\n\nFirst.\n"
        self.review_again()

    def review_again(self):
        """The user reviews everything as it is now, with the right sentence behind each point."""
        self.review = []
        for id, kind, number, text in q.review_items(self.questions, self.old_points):
            evidence, terms = "", ""
            if kind == "question":
                record = self.find(id)
                terms = "" if record["answerable"] else "purple gadget*"
            else:
                own = self.find(id)[kind][number - 1]
                evidence = sentence(*own["paragraph"].split("."))
            self.review.append(dict.fromkeys(FIELDNAMES, "") | {
                "question_id": id, "kind": kind, "number": str(number), "text": text, "evidence": evidence,
                "search_terms": terms, "reviewed_by": "user", "date": "2026-12-24",
            })

    def find(self, id):
        return next(r for r in self.questions + self.old_points if r["id"] == id)

    def row(self, id, kind="question", number=1):
        return next(r for r in self.review if (r["question_id"], r["kind"], r["number"]) == (id, kind, str(number)))

    def run(self, part=None):
        """Write everything to disk, run the command and return its exit code and report."""
        def lines(name, records):
            path = self.folder / name
            path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
            return path

        review = self.folder / "review.csv"
        with review.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, FIELDNAMES)
            writer.writeheader()
            writer.writerows(self.review)
        changelog, sources = self.folder / "changelog.md", self.folder / "sources.csv"
        changelog.write_text(self.log, encoding="utf-8")
        sources.write_text("doc_id,publish\npub-doc,checked: fine\nclosed-doc,not cleared\n", encoding="utf-8")
        report = self.folder / "report.json"
        code = q.main(
            part, lines("questions.jsonl", self.questions), lines("old.jsonl", self.old_points), review, changelog,
            report, {n: lines(f"set{n}.jsonl", c) for n, c in CHUNKS.items()}, lines("old-questions.jsonl", self.old), sources,
        )
        return code, json.loads(report.read_text(encoding="utf-8"))

    def only_failure(self, check, part=None):
        """The run fails, on this check alone. Returns its failures."""
        code, report = self.run(part)
        assert code == 1
        assert [name for name, result in report["checks"].items() if not result["passed"]] == [check]
        assert report["frozen"] is None
        return report["checks"][check]["failures"]


@pytest.fixture
def files(tmp_path):
    return Files(tmp_path)


def test_a_valid_set_passes_and_is_frozen(files):
    code, report = files.run()
    assert code == 0, report["checks"]
    assert report["frozen"]["version"] == "2.0"
    assert report["checks"]["R1_R2_counts"]["columns"]["Set 1 final"] == {
        "answerable": 32, "unanswerable": 8, "two_or_more_sections": 16,
    }


# --- Format and needed points ---------------------------------------------------------


def test_an_answerable_question_without_a_needed_point_is_refused(files):
    files.questions[0]["needed"] = []
    files.review_again()
    assert files.only_failure("format") == [
        {"id": "C1-001", "reason": "an answerable question needs at least one needed point"}
    ]


@pytest.mark.parametrize("change, message", [
    ({"set": True}, "set must be int"),
    ({"part": "unsplit"}, "set and part"),
    ({"id": "S1-001"}, "id must look like"),
    ({"question": " "}, "question is empty"),
    ({"gap": "nothing"}, "only an unanswerable question"),
    ({"version": "v2"}, "version must be"),
    ({"answer": "x"}, "unknown field(s) answer"),
    ({"needed": [{"text": "no paragraph"}]}, "needed point 1 needs exactly"),
    ({"needed": [point("XX-01", 1) | {"paragraph": ""}]}, "needed point 1 needs exactly"),
])
def test_wrong_fields_are_refused(change, message):
    record = new_question("C1-001", 1, "final", [point("XX-01", 1)])
    assert q.question_errors(record) == []
    assert any(message in error for error in q.question_errors(record | change))


def test_a_set_2_question_is_never_for_tuning():
    record = new_question("C2-001", 2, "tuning", [point("pub-doc", 1)])
    assert q.question_errors(record) == ["set and part must be 1 tuning, 1 final or 2 final"]


def test_an_unanswerable_question_needs_a_gap_and_no_points():
    record = new_question("C1-001", 1, "final", [])
    assert q.question_errors(record) == []
    assert q.question_errors(record | {"gap": ""})
    assert q.question_errors(record | {"extra": [point("XX-01", 1)]})


def test_every_answerable_old_tuning_question_needs_points(files):
    files.old_points = []
    files.review_again()
    assert files.only_failure("format") == [{"id": "S1-001", "reason": "old tuning question has no points"}]


def test_an_old_final_question_cannot_be_used(files):
    files.old.append(old_question("S1-002", 1, "final", "91"))
    files.old_points.append({"id": "S1-002", "version": "2.0", "needed": [point("XX-01", 91)], "extra": []})
    files.review_again()
    assert files.only_failure("format") == [{"id": "S1-002", "reason": "not an answerable 1.1 tuning question"}]


def test_the_same_id_twice_is_refused(files):
    files.questions[1]["id"] = "C1-001"
    failures = q.check_format(files.questions, files.old_points, files.old)["failures"]
    assert failures == [{"id": "C1-001", "reason": "id is used more than once"}]


# --- Paragraphs -----------------------------------------------------------------------


@pytest.mark.parametrize("change, message", [
    ({"paragraph": "2.1"}, "paragraph 2.1 isn't in section 1"),
    ({"paragraph": "1.3"}, "paragraph 1.3 isn't in section 1"),
    ({"section": "999"}, "no chunk has this"),
    ({"section": "unknown"}, "section is unknown"),
    ({"doc_id": "pub-doc"}, "the document is in the other set"),
])
def test_a_point_in_the_wrong_place_is_refused(files, change, message):
    files.questions[0]["needed"][0] |= change
    failures = q.check_paragraphs(files.questions, CHUNKS)["failures"]
    assert len(failures) == 1 and message in failures[0]["reason"]


def test_a_wrong_paragraph_fails_the_whole_run(files):
    files.questions[0]["needed"][0]["paragraph"] = "1.3"
    code, report = files.run()
    assert code == 1 and not report["checks"]["R3_paragraphs"]["passed"]


def test_paragraphs_are_read_from_section_text():
    parts = q.paragraphs("3", "3. Leave\n\nIntro.\n\n3.1 First.\n\n**3.2** Second, see 3.1 again.\n\n3.10. Tenth.")
    assert list(parts) == ["3", "3.1", "3.2", "3.10"]
    assert "Intro" in parts["3"] and "First" not in parts["3"]
    assert "see 3.1 again" in parts["3.2"]
    assert list(q.paragraphs("Appendix A", "Appendix A. Examples\n\nA.1 One.\n\nA.2 Two.")) == ["Appendix A", "A.1", "A.2"]
    assert q.paragraphs("4.2.5", "4.2.5. Volunteering.\n\nText.")["4.2.5"].endswith("Text.")


# --- Counts ---------------------------------------------------------------------------


def drop(files, count, answerable):
    chosen = [x for x in files.questions if x["part"] == "tuning" and x["answerable"] is answerable][-count:]
    files.questions = [x for x in files.questions if x not in chosen]
    files.review_again()


@pytest.mark.parametrize("answerable, message", [(True, "12 answerable"), (False, "0 unanswerable")])
def test_counts_may_be_out_by_3_but_not_4(files, answerable, message):
    drop(files, 3, answerable)
    assert files.run()[0] == 0
    files.folder.joinpath("report.json").unlink()
    drop(files, 1, answerable)
    failures = files.only_failure("R1_R2_counts")
    assert len(failures) == 1 and message in failures[0]["reason"]


def test_fewer_than_half_with_two_sections_is_refused(files):
    files.questions[1]["needed"].pop()
    files.review_again()
    failures = files.only_failure("R1_R2_counts")
    assert "7 of 16 answerable questions need two or more sections" in failures[0]["reason"]


def test_two_points_in_one_section_count_as_one_section():
    record = new_question("C1-001", 1, "final", [point("XX-01", 1), point("XX-01", 1, 2)])
    assert q.needed_sections(record) == [("XX-01", "none", "1")]


# --- Repeats --------------------------------------------------------------------------


def test_the_text_of_a_1_1_question_is_refused(files):
    files.questions[0]["question"] = "earlier WORDING, S1-001"
    files.review_again()
    assert files.only_failure("R1_repeats") == [{"ids": ["C1-001", "S1-001"], "reason": "same question text"}]


@pytest.mark.parametrize("id, doc_id, old_id", [("C1-016", "XX-01", "S1-001"), ("C2-016", "pub-doc", "S2-001")])
def test_the_rule_of_a_1_1_question_is_refused(files, id, doc_id, old_id):
    files.find(id)["needed"] = [point(doc_id, OLD_SECTION)]
    files.review_again()
    assert files.only_failure("R1_repeats") == [{"ids": [id, old_id], "reason": "asks for the same rule"}]


def test_a_final_question_cannot_repeat_a_tuning_rule(files):
    tuning, final = files.find("C1-016"), files.find("C1-052")
    assert (tuning["part"], final["part"]) == ("tuning", "final")
    final["needed"] = copy.deepcopy(tuning["needed"])
    files.review_again()
    assert files.only_failure("R1_repeats") == [{"ids": ["C1-052", "C1-016"], "reason": "asks for the same rule"}]


def test_a_partly_shared_rule_is_flagged_not_refused(files):
    files.questions[0]["needed"][0] = point("XX-01", OLD_SECTION)
    files.review_again()
    code, report = files.run()
    assert code == 0
    assert [flag["ids"] for flag in report["checks"]["R1_repeats"]["flagged"]] == [["C1-001", "S1-001"]]


def test_another_paragraph_of_the_same_section_is_a_different_rule(files):
    files.find("C1-016")["needed"] = [point("XX-01", OLD_SECTION, 2)]
    files.review_again()
    code, report = files.run()
    assert code == 0 and report["checks"]["R1_repeats"]["flagged"] == []


# --- Copied wording ---------------------------------------------------------------------


@pytest.mark.parametrize("words, refused", [("allows 11 blue widgets each week", True), ("allows 11 blue widgets each", False)])
def test_six_copied_words_are_refused_and_five_are_not(files, words, refused):
    files.questions[0]["question"] = f"Is it true that it {words}?"
    files.review_again()
    if refused:
        assert files.only_failure("copied_wording") == [{"id": "C1-001", "words": words}]
    else:
        assert files.run()[0] == 0


# --- Evidence and review ------------------------------------------------------------------


@pytest.mark.parametrize("evidence, message", [
    ("", "no policy sentence"),
    ("Rule 1", "no policy sentence"),
    (sentence(1, 2), "isn't in paragraph 1.1"),
])
def test_a_point_needs_its_own_policy_sentence(files, evidence, message):
    files.row("C1-001", "needed")["evidence"] = evidence
    failures = files.only_failure("R4_evidence")
    assert len(failures) == 1 and message in failures[0]["reason"]


def test_a_long_quote_from_an_uncleared_document_is_refused(files):
    files.find("C2-016")["needed"] = [point("closed-doc", 50)]
    files.review_again()
    assert "not cleared for publishing" in files.only_failure("R4_evidence")[0]["reason"]
    files.row("C2-016", "needed")["evidence"] = "Rule 50 point 1 allows 501 blue widgets"
    assert files.run()[0] == 0


@pytest.mark.parametrize("item", [("C1-001", "question"), ("C1-001", "needed"), ("C1-001", "extra"), ("S1-001", "needed")])
@pytest.mark.parametrize("change", [{"reviewed_by": ""}, {"reviewed_by": "claude"}, {"date": ""}])
def test_a_missing_review_is_refused(files, item, change):
    files.row(*item).update(change)
    assert files.only_failure("R4_reviewed") == [
        {"id": item[0], "item": f"{item[1]} 1", "reason": "not reviewed by the user"}
    ]


def test_a_missing_review_row_is_refused(files):
    files.review.remove(files.row("C1-002"))
    assert files.only_failure("R4_reviewed")[0]["id"] == "C1-002"


def test_a_change_after_the_review_needs_a_new_review(files):
    files.questions[0]["needed"][0]["text"] = "Something else"
    assert files.only_failure("R4_reviewed") == [
        {"id": "C1-001", "item": "needed 1", "reason": "changed since the user reviewed it"}
    ]


@pytest.mark.parametrize("terms, cleared, reason", [
    ("", "", "no search terms"),
    ("rule 7", "", "matches not cleared in hand review"),
    ("rule 7", "XX-01:7:1", None),
])
def test_an_unanswerable_question_needs_a_search(files, terms, cleared, reason):
    files.row("C1-020").update(search_terms=terms, cleared_chunks=cleared)
    if reason:
        assert files.only_failure("R4_not_covered")[0]["reason"] == reason
    else:
        assert files.run()[0] == 0


# --- Freezing ------------------------------------------------------------------------------


@pytest.mark.parametrize("change_old_points", [False, True])
def test_a_change_after_freezing_needs_a_new_version(files, change_old_points):
    assert files.run()[0] == 0
    changed = files.old_points[0]["needed"][0] if change_old_points else files.questions[0]["needed"][0]
    changed["text"] = "A corrected point"
    files.review_again()
    for _ in range(2):  # a second run must not accept the change
        code, report = files.run()
        assert code == 1 and not report["checks"]["R4_frozen"]["passed"]
        assert report["frozen"]["version"] == "2.0"

    for record in files.questions + files.old_points:
        record["version"] = "2.1"
    assert files.run()[1]["checks"]["R4_frozen"]["failures"] == ["the changelog has no entry for version 2.1"]
    files.log += "\n## 2.1 (2026-12-25)\n\nCorrected.\n"
    code, report = files.run()
    assert code == 0 and report["frozen"]["version"] == "2.1"


def test_a_failing_set_is_not_frozen(files):
    files.row("C1-001")["reviewed_by"] = ""
    assert files.run()[1]["frozen"] is None


def test_the_tuning_part_can_be_checked_alone_and_freezes_nothing(files):
    files.questions = [x for x in files.questions if x["part"] == "tuning"]
    files.review_again()
    code, report = files.run("tuning")
    assert code == 0 and report["part"] == "tuning" and report["frozen"] is None
    assert files.run()[0] == 1, "the full check still needs the final questions"


def test_a_damaged_report_stops_the_check(files):
    assert files.run()[0] == 0
    (files.folder / "report.json").write_text("{", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        files.run()  # main stops and leaves the damaged file, so reading it back fails
    assert (files.folder / "report.json").read_text(encoding="utf-8") == "{"


# --- The real documents -----------------------------------------------------------------------


@pytest.mark.skipif(
    not all(path.exists() for path in CHUNK_FILES.values()),
    reason="chunk files not built; run `uv run python -m policylens.ingestion`",
)
def test_every_paragraph_cited_in_1_1_is_found_in_the_real_chunks():
    lookup = q.paragraph_lookup({n: load_chunks(path) for n, path in CHUNK_FILES.items()})
    old = [x for x in q.old_format.load() if x["set"] == 1 and x["answerable"]]
    assert old
    for question in old:
        for doc_id, chapter, paragraph in q._rules_of_old(question):
            assert any(paragraph in parts for key, parts in lookup.items() if key[:2] == (doc_id, chapter)), question["id"]
    assert q.uncleared_documents() and len(q.uncleared_documents()) == 2


# The real files, once frozen


def test_the_real_questions_and_points_are_the_ones_that_were_frozen():
    frozen = json.loads(q.REPORT.read_text(encoding="utf-8"))["frozen"]
    assert frozen["questions_sha256"] == q.files_sha256(q.QUESTIONS, q.OLD_POINTS)
    versions = {x["version"] for x in q.old_format.load(q.QUESTIONS) + q.old_format.load(q.OLD_POINTS)}
    assert versions == {frozen["version"]}
    assert frozen["version"] in q.changelog_versions(q.CHANGELOG)
