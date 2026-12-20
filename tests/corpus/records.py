"""Shared loading of the Set 1 reference files."""

import csv
import re

from render import SYNTHETIC

REFERENCE = SYNTHETIC / "reference"


def load(name):
    with (REFERENCE / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def profile_list(heading):
    text = (REFERENCE / "company-profile.md").read_text(encoding="utf-8")
    section = re.search(rf"^## {heading}\n(.*?)(?=^## |\Z)", text, re.S | re.M).group(1)
    return [line[2:].strip() for line in section.splitlines() if line.startswith("- ")]


POLICIES = {row["policy_id"]: row for row in load("policies.csv")}
FACTS = load("facts.csv")
CASES = load("planted-cases.csv")
