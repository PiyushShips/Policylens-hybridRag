"""Only rounding is forgiven. Any changed word, rule or position is still found."""

import pymupdf
import pytest

from pdf_compare import drawing_difference, pdf_difference
from records import POLICIES
from render import SYNTHETIC, render_policy

SAVED = SYNTHETIC / "pdf/HR-09.pdf"
BODY = (SYNTHETIC / "source/HR-09.html").read_text(encoding="utf-8")


def changed_drawing(change):
    """HR-09 with its first page's drawing instructions changed."""
    with pymupdf.open(SAVED) as doc:
        for page in doc:
            for xref in page.get_contents():
                before = doc.xref_stream(xref)
                after = change(before)
                if after != before:
                    doc.update_stream(xref, after)
                    return doc.tobytes(no_new_id=True)
    raise AssertionError("nothing was changed")


def test_the_same_file_has_no_difference():
    assert pdf_difference(SAVED.read_bytes(), SAVED.read_bytes()) is None


def test_the_rounding_seen_on_github_is_forgiven():
    """The very numbers from the first run on GitHub."""
    new = changed_drawing(lambda text: text.replace(b"10.0000309 re", b"9.9999699 re"))
    assert new != SAVED.read_bytes()
    assert pdf_difference(SAVED.read_bytes(), new) is None


def test_a_real_change_of_position_is_found():
    new = changed_drawing(lambda text: text.replace(b"10.0000309 re", b"10.0021 re"))
    assert "10.0021" in pdf_difference(SAVED.read_bytes(), new)


@pytest.mark.parametrize(
    "old, new",
    [
        (b"10 0 re", b"10.0011 0 re"),
        (b"10 0 re", b"10 0 10 re"),
        (b"10 0 re", b"10 0 m"),
        (b"[<0012>] TJ", b"[<0013>] TJ"),
        (b"(5.0001) Tj", b"(5.0002) Tj"),
        (b"(5.0001 days) Tj", b"(5.0002 days) Tj"),
        (b"(a \\) 5.0001) Tj", b"(a \\) 5.0002) Tj"),
        (b"/F1 10 Tf", b"/F2 10 Tf"),
    ],
)
def test_text_fonts_and_larger_moves_must_match(old, new):
    assert drawing_difference(old, new)
    assert drawing_difference(old, old) is None


def test_every_change_of_one_digit_or_word_in_a_policy_is_found(tmp_path):
    import re

    words = [match for match in re.finditer(r">[^<]*?\b(\d+|[a-z]{4,})\b", BODY)]
    assert len(words) > 20
    for number, match in enumerate(words[:: len(words) // 20]):
        word = match[1]
        other = str(int(word) + 1) if word.isdigit() else word[:-1] + ("x" if word[-1] != "x" else "y")
        body = BODY[: match.start(1)] + other + BODY[match.end(1) :]
        new = tmp_path / f"{number}.pdf"
        render_policy(POLICIES["HR-09"], body, POLICIES, new)
        assert pdf_difference(SAVED.read_bytes(), new.read_bytes()), f"{word} changed to {other}"


def test_a_changed_title_or_date_is_found():
    with pymupdf.open(SAVED) as doc:
        doc.set_metadata({**doc.metadata, "title": "Another Policy"})
        assert pdf_difference(SAVED.read_bytes(), doc.tobytes(no_new_id=True))
