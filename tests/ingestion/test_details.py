"""T4: document details are read correctly, and never guessed."""

import csv

import pytest

from policylens.ingestion.details import (
    Details,
    find_date,
    gsa_version,
    read_details,
    set1_details,
    set2_details,
)
from policylens.ingestion.documents import DATA, FETCH_COMMAND, set1_documents, set2_documents
from policylens.ingestion.read import Block
from policylens.ingestion.sections import UNKNOWN

SET1 = [d.doc_id for d in set1_documents()]
SET2 = [d.doc_id for d in set2_documents()]
SUPERSEDED = {
    "HR-01-OLD",
    "HR-04-OLD",
    "HR-13-OLD",
    "IT-03-OLD",
    "IT-06-OLD",
    "gsa-it-rules-of-behavior-2019",
}
GSA_VERSIONS = {
    "gsa-access-control": "Revision 8",
    "gsa-identification-authentication": "Revision 8",
    "gsa-it-rules-of-behavior-2019": "CHGE 1",
}


def rows(*path, key):
    with DATA.joinpath(*path).open(newline="", encoding="utf-8") as f:
        return {row[key]: row for row in csv.DictReader(f)}


@pytest.fixture
def details(read_results, doc_id):
    if doc_id not in read_results:
        pytest.skip(f"not in git; run: {FETCH_COMMAND}")
    return read_details(read_results[doc_id])


@pytest.mark.parametrize("doc_id", SET1)
def test_set1_details_match_the_records(details, doc_id):
    row = rows("synthetic", "reference", "policies.csv", key="policy_id")[doc_id]
    assert details == Details(
        doc_number=doc_id,
        title=row["title"],
        version=row["version"],
        effective_date=row["effective_date"],
        status=row["status"],
    )


@pytest.mark.parametrize("doc_id", SET2)
def test_set2_details(details, doc_id):
    row = rows("gsa", "sources.csv", key="doc_id")[doc_id]
    assert details == Details(
        doc_number=row["number"],
        title=row["title"],
        version=GSA_VERSIONS.get(doc_id, UNKNOWN),
        effective_date=UNKNOWN,  # none of them states one
        status=row["status"],
    )


@pytest.mark.parametrize("doc_id", SET2)
def test_set2_number_is_the_one_printed_in_the_pdf(read_results, details, doc_id):
    first_page = " ".join(b.text for b in read_results[doc_id].blocks if b.page == 1)
    assert details.doc_number.split(" Rev ")[0] in " ".join(first_page.split())


def test_exactly_six_documents_are_superseded(read_results):
    status = {doc_id: read_details(result).status for doc_id, result in read_results.items()}
    assert {doc_id for doc_id, value in status.items() if value == "superseded"} == SUPERSEDED
    assert set(status.values()) == {"current", "superseded"}


def block(text, kind="text"):
    return Block(1, kind, text, (0, 0, 1, 1))


@pytest.mark.parametrize("missing", range(5))
def test_a_missing_detail_is_unknown(missing):
    blocks = [
        block("Leave Policy", "heading"),
        block("Policy number: HR-01"),
        block("Version: 1.0"),
        block("Effective date: 2026-01-01"),
        block("Status: Current"),
    ]
    names = ["title", "doc_number", "version", "effective_date", "status"]
    assert UNKNOWN not in vars(set1_details(blocks)).values()
    del blocks[missing]
    found = vars(set1_details(blocks))
    assert [name for name in names if found[name] == UNKNOWN] == [names[missing]]


@pytest.mark.parametrize(
    "text", ["Effective date: soon", "Effective date: 2026-13-45", "Dated 2026-01-01"]
)
def test_a_date_that_is_not_an_effective_date_is_unknown(text):
    assert find_date(text) == UNKNOWN


def test_the_replacing_policys_version_is_not_used():
    blocks = [block("Replaced by: Leave Policy, HR-01, version 3.0")]
    assert set1_details(blocks).version == UNKNOWN


def test_gsa_version_ignores_other_documents():
    assert gsa_version([block("This cancels CIO 2104.1B CHGE 2.")]) == UNKNOWN
    assert gsa_version([block("Revision 7 was replaced on May 1, 2025")]) == UNKNOWN


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Revision 8 February 5, 2026", "Revision 8"),
        ("Revision 8\nFebruary 5, 2026", "Revision 8"),
        ("CIO 2104.1B CHGE 1 April 2, 2019", "CHGE 1"),
    ],
)
def test_gsa_version_with_a_date(text, expected):
    assert gsa_version([block(text)]) == expected


def test_blank_source_record_is_unknown():
    row = {"number": "", "title": " ", "status": ""}
    assert set(vars(set2_details(row, [])).values()) == {UNKNOWN}
