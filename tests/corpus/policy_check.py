"""Read a finished policy PDF and list everything wrong with it."""

import re

import pymupdf

from render import LABEL, details

PLAIN = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES
HEADING = re.compile(r"^(?:Appendix )?(\d+|[A-Z])\. \S")
PARAGRAPH = re.compile(r"^(\d+|[A-Z])\.(\d+) ")


def flat(text):
    return " ".join(text.split())


def page_text(page, body_only=False):
    clip = pymupdf.Rect(0, 45, page.rect.width, page.rect.height - 60) if body_only else None
    return page.get_text(flags=PLAIN, clip=clip)


def sections(doc):
    """Map each section number, such as "4" or "4.2", to its text."""
    found, chapter, last, key = {}, None, 0, None
    for line in "\n".join(page_text(p, body_only=True) for p in doc).splitlines():
        heading, paragraph = HEADING.match(line), PARAGRAPH.match(line)
        if heading and heading[1] not in found and (
            heading[1].isalpha() or int(heading[1]) == int(chapter or 0) + 1
        ):
            chapter, last = heading[1], 0
            key = chapter
        elif paragraph and paragraph[1] == chapter and int(paragraph[2]) == last + 1:
            last += 1
            key = f"{chapter}.{last}"
        if key:
            found[key] = found.get(key, "") + " " + line
    return {k: flat(v) for k, v in found.items()}


def contains(text, value):
    """Whole-value match, so "5 days" isn't found inside "25 days"."""
    return re.search(rf"(?<![\w.]){re.escape(value)}(?!\w)", text, re.I) is not None


def fact_problems(doc, rules):
    found, problems = sections(doc), []
    for rule in rules:
        text = found.get(rule["section"])
        if text is None:
            problems.append(f"{rule['rule_id']}: section {rule['section']} is missing")
        elif not contains(text, rule["value"]):
            problems.append(f"{rule['rule_id']}: {rule['value']!r} isn't in section {rule['section']}")
    return problems


def document_problems(doc, policy, policies):
    problems = []
    if not 2 <= len(doc) <= 25:
        problems.append(f"{len(doc)} pages")
    first = flat(page_text(doc[0]))
    for name, value in [("Title", policy["title"]), *details(policy, policies)]:
        label = "" if name == "Title" else f"{name}:? "
        if not re.search(label + re.escape(value), first):
            problems.append(f"first page doesn't state: {name} {value}")
    if "1" not in sections(doc):
        problems.append("no numbered sections")
    for page in doc:
        number, text = page.number + 1, flat(page_text(page))
        if len(flat(page_text(page, body_only=True))) < 50:
            problems.append(f"page {number} has no readable text")
        for part in (
            f"The Company | {policy['title']}",
            f"{policy['policy_id']} v{policy['version']}",
            f"Page {number} of {len(doc)}",
        ):
            if part not in text:
                problems.append(f"page {number} is missing {part!r}")
        if LABEL not in text:
            problems.append(f"page {number} is missing the synthetic label")
    return problems
