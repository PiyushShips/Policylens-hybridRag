"""Read each document's title, number, version, effective date and status.

A detail that isn't found is "unknown". Nothing is guessed.
"""

import csv
import re
from dataclasses import dataclass
from datetime import date

from .read import Block, ReadResult
from .sections import UNKNOWN, find_sections, tidy

# What each printed detail must look like. Anything else counts as not found.
SET1_FORMATS = {
    "Policy number": r"[A-Z]{2}-\d{2}(?:-OLD)?",
    "Version": r"\d+(?:\.\d+)*",
    "Effective date": r"\d{4}-\d{2}-\d{2}",
    "Status": r"Current|Superseded",
}
# On its own line, or straight after the order's number, with or without a date.
# Mentions of other documents' versions in the text don't count.
GSA_VERSION = re.compile(
    r"(?:(Revision \d+)|[A-Z]{2,4} [\d.]+[A-Z] (CHGE \d+))(?: [A-Z][a-z]+ \d{1,2}, \d{4})?"
)


@dataclass(frozen=True)
class Details:
    doc_number: str = UNKNOWN
    title: str = UNKNOWN
    version: str = UNKNOWN
    effective_date: str = UNKNOWN
    status: str = UNKNOWN


def find_labelled(name: str, text: str) -> str:
    """Find a value printed as "Version: 4.0", or beside "Version" in a table."""
    match = re.search(rf"(?<!\w){name}(?::| ?\|) ?({SET1_FORMATS[name]})(?![\w.-])", text)
    return match[1] if match else UNKNOWN


def find_date(text: str) -> str:
    found = find_labelled("Effective date", text)
    try:
        date.fromisoformat(found)
    except ValueError:
        return UNKNOWN
    return found


def set1_details(title_block: list[Block]) -> Details:
    text = "\n".join(block.text for block in title_block)
    titles = [tidy(block.text) for block in title_block if block.kind == "heading"]
    return Details(
        doc_number=find_labelled("Policy number", text),
        title=titles[0] if titles else UNKNOWN,
        version=find_labelled("Version", text),
        effective_date=find_date(text),
        status=find_labelled("Status", text).lower(),
    )


def gsa_version(first_page: list[Block]) -> str:
    for block in first_page:
        for line in block.text.splitlines():
            if match := GSA_VERSION.fullmatch(tidy(line)):
                return match[1] or match[2]
    return UNKNOWN


def set2_details(row: dict[str, str], first_page: list[Block]) -> Details:
    """Use our source record, plus the version and date if the first page prints them."""
    return Details(
        doc_number=row["number"].strip() or UNKNOWN,
        title=row["title"].strip() or UNKNOWN,
        version=gsa_version(first_page),
        effective_date=find_date("\n".join(block.text for block in first_page)),
        status=row["status"].strip() or UNKNOWN,
    )


def read_details(result: ReadResult) -> Details:
    document = result.document
    if document.set == 1:
        opening = find_sections(result)[0]
        return set1_details(opening.blocks if opening.number == UNKNOWN else [])
    with (document.path.parent / "sources.csv").open(newline="", encoding="utf-8") as f:
        rows = {row["doc_id"]: row for row in csv.DictReader(f)}
    return set2_details(rows[document.doc_id], [b for b in result.blocks if b.page == 1])
