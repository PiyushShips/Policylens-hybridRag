"""Are two PDFs the same, apart from rounding?

Another type of processor can round a position differently in its last digits, which
changes the bytes of the file. GitHub's did, by 0.00006 points in HR-09 (006 T7).
"""

import re

import pymupdf

TOLERANCE = 0.001  # points. A point is about a third of a millimetre
# Text, in < > or ( ), is one piece, so a number inside it is never treated as a position.
PIECES = re.compile(rb"\((?:\\.|[^\\()])*\)|<[^<>]*>|[^\s\[\]<>()]+|[\[\]<>()]", re.S)
NUMBER = re.compile(rb"[+-]?(\d+\.?\d*|\.\d+)")


def drawing_difference(old: bytes, new: bytes) -> str | None:
    """Compare the instructions that draw a page. Only the numbers may differ, and only slightly."""
    one, two = PIECES.findall(old), PIECES.findall(new)
    if len(one) != len(two):
        return f"{len(one)} and {len(two)} pieces"
    for a, b in zip(one, two):
        close = NUMBER.fullmatch(a) and NUMBER.fullmatch(b) and abs(float(a) - float(b)) <= TOLERANCE
        if a != b and not close:
            return f"{a[:40]!r} and {b[:40]!r}"
    return None


def pdf_difference(old: bytes, new: bytes) -> str | None:
    """What differs, or None. Fonts, details, links and page sizes must match exactly."""
    if old == new:
        return None
    with pymupdf.open(stream=old, filetype="pdf") as one, pymupdf.open(stream=new, filetype="pdf") as two:
        if one.xref_length() != two.xref_length():
            return "the number of parts"
        drawings = {xref for doc in (one, two) for page in doc for xref in page.get_contents()}
        for xref in range(1, one.xref_length()):
            # A stream's stored length depends on how well it compressed. Its contents are compared below.
            a, b = (re.sub(r"/Length \d+", "", doc.xref_object(xref, compressed=True)) for doc in (one, two))
            if a != b:
                return f"part {xref}: {a[:60]} and {b[:60]}"
            if one.xref_is_stream(xref):
                a, b = one.xref_stream(xref), two.xref_stream(xref)
                found = drawing_difference(a, b) if xref in drawings else None if a == b else "contents"
                if found:
                    return f"part {xref}: {found}"
        a, b = one.pdf_trailer(compressed=True), two.pdf_trailer(compressed=True)
        return None if a == b else "the file's summary"
