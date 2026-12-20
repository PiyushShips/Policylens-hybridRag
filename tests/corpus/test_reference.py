"""T3-T6: the profile, fact sheet and planted cases are complete and agree."""

from collections import Counter, defaultdict
from itertools import combinations

from records import CASES, FACTS, POLICIES, profile_list

RULES = {f["rule_id"]: f for f in FACTS}


def cases(kind):
    return [c for c in CASES if c["type"] == kind]


def test_policy_list_matches_the_plan():
    assert Counter(p["set_group"] for p in POLICIES.values()) == {"hr": 18, "it": 17, "superseded": 5}
    old = {p["replaced_by"] for p in POLICIES.values() if p["status"] == "superseded"}
    assert old == {"HR-01", "HR-04", "HR-13", "IT-03", "IT-06"}
    assert 100 <= sum(int(p["target_pages"]) for p in POLICIES.values()) <= 150
    assert len({p["layout"] for p in POLICIES.values()}) >= 3


def test_old_versions_are_older_than_their_replacements():
    for p in POLICIES.values():
        if p["replaced_by"]:
            new = POLICIES[p["replaced_by"]]
            assert p["title"] == new["title"]
            assert p["effective_date"] < new["effective_date"]
            assert float(p["version"]) < float(new["version"])


def test_owners_come_from_the_profile():
    assert {p["owner"] for p in POLICIES.values()} <= set(profile_list("Policy owners"))


def test_every_policy_has_enough_complete_rules():
    counts = Counter(f["policy_id"] for f in FACTS)
    assert set(counts) == set(POLICIES)
    assert min(counts.values()) >= 5
    assert all(value.strip() for f in FACTS for value in f.values())
    assert len(RULES) == len(FACTS)


def test_rules_apply_to_profile_groups():
    allowed = {"all", *profile_list("Countries"), *profile_list("Roles")}
    assert {f["applies_to"] for f in FACTS} <= allowed


def test_planted_cases_match_the_fact_sheet():
    for c in cases("conflict") + cases("exception"):
        for side in ("first", "second"):
            rule = RULES[c[f"{side}_rule"]]
            assert (rule["value"], rule["section"]) == (c[f"{side}_value"], c[f"{side}_section"])
        assert c["first_value"] != c["second_value"]


def test_enough_planted_cases():
    differences = Counter(RULES[c["first_rule"]]["policy_id"] for c in cases("conflict"))
    old = [k for k, p in POLICIES.items() if p["status"] == "superseded"]
    assert all(differences[k] >= 3 for k in old)
    assert len(cases("exception")) >= 10
    assert len(cases("gap")) >= 15
    assert all(c["search_terms"] for c in cases("gap"))


def test_every_difference_on_one_topic_is_planted():
    """Same topic, same group, different value: only allowed if it's on the list."""
    listed = {frozenset((c["first_rule"], c["second_rule"])) for c in CASES}
    topics = defaultdict(list)
    for f in FACTS:
        topics[f["topic"]].append(f)
    unlisted = []
    for rules in topics.values():
        for a, b in combinations(rules, 2):
            pair = frozenset((a["rule_id"], b["rule_id"]))
            overlap = a["applies_to"] == b["applies_to"] or "all" in (a["applies_to"], b["applies_to"])
            same_policy_family = a["policy_id"].split("-OLD")[0] == b["policy_id"].split("-OLD")[0]
            if a["value"] != b["value"] and pair not in listed:
                if overlap and not (same_policy_family and a["applies_to"] != b["applies_to"]):
                    unlisted.append((a["rule_id"], b["rule_id"]))
    assert unlisted == []
