"""The pattern rules: a positive and a negative case for each, the checks that follow a match, and the portability of the pattern strings."""
import json
import re

import pytest
from genoarch_privacy.constants import SPAN_CLASSES
from genoarch_privacy.rules import CHECKS, RULES, UNIT_FOLLOWERS, find_rule_hits, rule_by_id, rules_manifest

from ._golden import assert_golden
from ._helpers import AT

POSITIVE = [
    ("R-EMAIL", "mail a" + AT + "example.org now", "a" + AT + "example.org"),
    ("R-EMAIL", "mail first.last+tag" + AT + "mail.example.org.", "first.last+tag" + AT + "mail.example.org"),
    ("R-PHONE-US", "call (555) 010-0100 today", "(555) 010-0100"),
    ("R-PHONE-US", "call 555 010 0100 today", "555 010 0100"),
    ("R-PHONE-US", "call +1 555-010-0100", "+1 555-010-0100"),
    ("R-PHONE-7", "call 555-0100 today", "555-0100"),
    ("R-PHONE-INTL", "int +44 20 7946 0958", "+44 20 7946 0958"),
    ("R-PHONE-LABEL", "tel: 020 7946 0958", "020 7946 0958"),
    ("R-PHONE-LABEL", "Phone number: 555 0100 99", "555 0100 99"),
    ("R-URL-SCHEME", "see http://example.org/a/b.html.", "http://example.org/a/b.html"),
    ("R-URL-SCHEME", "see https://example.org/a?b=c, and", "https://example.org/a?b=c"),
    ("R-URL-WWW", "visit www.example.org/page", "www.example.org/page"),
    ("R-URL-BARE", "visit clinic.example.org", "clinic.example.org"),
    ("R-IPV4", "server 192.168.0.1 down", "192.168.0.1"),
    ("R-IPV6", "ip 2001:db8::1 here", "2001:db8::1"),
    ("R-ID-LABEL", "MRN 1234567 and", "MRN 1234567"),
    ("R-ID-LABEL", "see MRN: AB-12345", "MRN: AB-12345"),
    ("R-ID-LABEL", "Medical record number 12-3456", "Medical record number 12-3456"),
    ("R-ID-SSN", "SSN 123-45-6789", "123-45-6789"),
    ("R-ID-LONG", "id 123456789012 ok", "123456789012"),
    ("R-POSTAL-LABEL", "ZIP code 12345", "12345"),
    ("R-POSTAL-LABEL", "postal code: K1A 0B1", "K1A 0B1"),
    ("R-POSTAL-STATE", "Springfield, IL 62704", "62704"),
    ("R-POSTAL-UK", "SW1A 1AA is a place", "SW1A 1AA"),
    ("R-POSTAL-CA", "K1A 0B1 is a code", "K1A 0B1"),
    ("R-ADDR-STREET", "12 Example Street", "12 Example Street"),
    ("R-ADDR-STREET", "221 Baker Road and 5 Main Ave", "221 Baker Road"),
    ("R-ADDR-POBOX", "P.O. Box 1234", "P.O. Box 1234"),
    ("R-ORG-SUFFIX", "Example Children's Hospital", "Example Children's Hospital"),
    ("R-ORG-SUFFIX", "Example University", "Example University"),
    ("R-ORG-SUFFIX", "St. Example Medical Center", "St. Example Medical Center"),
    ("R-ORG-OF", "University of Exampleshire", "University of Exampleshire"),
]

NEGATIVE = [
    "no mail here a" + AT,
    "take 100-2000 mg",
    "dose 555-0100 mg daily",
    "file.txt and notes.doc",
    "version 1.2.3.4.5",
    "ratio 10:30:45 time",
    "HP:0001250 and OMIM:123456 and PMID 12345678",
    "HGVS c.123A>G p.Arg41Ter",
    "dated 2026-03-14",
    "he took 5 mg 3-4 times, 2.5 mL, 120/80 mmHg",
    "NM_000001.3:c.100del",
    "seizures at 3-4 weeks, 12-15 episodes",
    "a ratio of 1.5:1 and 40% of 2000",
    "",
    "plain sentence with no identifiers at all.",
]


def surfaces(text, rule_id):
    return [text[h.start:h.end] for h in find_rule_hits(text) if h.rule == rule_id]


@pytest.mark.parametrize(("rule_id", "text", "expected"), POSITIVE)
def test_the_rule_finds_its_pattern(rule_id, text, expected):
    assert expected in surfaces(text, rule_id)


@pytest.mark.parametrize("text", NEGATIVE)
def test_no_rule_fires_on_clinical_numbers_and_codes(text):
    assert find_rule_hits(text) == []


def test_every_rule_has_a_positive_case():
    assert {rule_id for rule_id, _text, _expected in POSITIVE} == {r.id for r in RULES}


@pytest.mark.parametrize("unit", ["mg", "ml", "kg", "years", "days", "bpm", "mmhg"])
def test_a_seven_digit_number_before_a_unit_is_not_a_phone(unit):
    assert surfaces(f"dose 555-0100 {unit} daily", "R-PHONE-7") == []


def test_a_seven_digit_number_before_a_unit_without_space_is_not_a_phone():
    assert surfaces("dose 555-0100mg daily", "R-PHONE-7") == []


def test_a_trailing_full_stop_stays_out_of_a_url():
    text = "see https://example.org/a. Next"
    assert surfaces(text, "R-URL-SCHEME") == ["https://example.org/a"]


def test_an_address_in_angle_brackets_is_matched_without_them():
    text = "mail <a" + AT + "example.org>"
    assert surfaces(text, "R-EMAIL") == ["a" + AT + "example.org"]


def test_the_record_label_is_part_of_the_span():
    text = "MRN 1234567"
    (hit,) = [h for h in find_rule_hits(text) if h.rule == "R-ID-LABEL"]
    assert (hit.start, hit.end) == (0, len(text))


def test_a_postal_code_label_span_is_only_the_code():
    text = "postal code: K1A 0B1"
    (hit,) = [h for h in find_rule_hits(text) if h.rule == "R-POSTAL-LABEL"]
    assert text[hit.start:hit.end] == "K1A 0B1"


def test_hits_carry_the_class_of_their_rule():
    for rule in RULES:
        assert rule.cls in SPAN_CLASSES
    hits = find_rule_hits("MRN 1234567 and a" + AT + "example.org")
    assert {h.cls for h in hits} == {"ID", "CONTACT"}
    assert {h.action for h in hits} == {"replace"}
    assert {h.detector for h in hits} == {"rule"}


def test_offsets_are_code_points_not_bytes():
    text = "caf\u00e9 \U0001f600 a" + AT + "example.org"
    (hit,) = find_rule_hits(text)
    assert text[hit.start:hit.end] == "a" + AT + "example.org"


def test_rule_ids_are_unique_and_prefixed():
    ids = [r.id for r in RULES]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"R-[A-Z0-9-]+", i) for i in ids)
    assert rule_by_id("R-EMAIL") is RULES[0]
    assert rule_by_id("R-NOPE") is None


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.id)
def test_each_pattern_compiles_and_names_a_real_group_and_check(rule):
    compiled = re.compile(rule.pattern, re.IGNORECASE if "i" in rule.flags else 0)
    assert 0 <= rule.group <= compiled.groups
    assert rule.flags in ("", "i")
    assert rule.check == "" or rule.check in CHECKS or rule.check == "trim_tail"
    assert rule.note


FORBIDDEN = [r"(?P", "(?i", "(?s", "(?m", "(?x", "(?>", "(?#", r"\d", r"\w", r"\b", r"\B", r"\A", r"\Z", r"\p{", r"\P{", "*+", "++", "?+"]


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.id)
def test_each_pattern_stays_inside_the_subset_that_javascript_shares(rule):
    for token in FORBIDDEN:
        assert token not in rule.pattern, f"{rule.id} uses {token}"
    # a \s class is allowed only inside the URL tail, where both engines read it the same way
    if r"\s" in rule.pattern:
        assert rule.id.startswith("R-URL")


def test_a_look_behind_is_fixed_in_length_because_python_would_refuse_otherwise():
    for rule in RULES:
        re.compile(rule.pattern)  # a variable-length look-behind raises re.error here


def test_the_manifest_lists_every_rule_with_its_pattern_text():
    manifest = rules_manifest()
    assert [r["id"] for r in manifest["rules"]] == [r.id for r in RULES]
    assert all(r["pattern"] == rule.pattern for r, rule in zip(manifest["rules"], RULES))
    assert manifest["unit_followers"] == list(UNIT_FOLLOWERS)
    assert set(manifest["checks"]) == set(CHECKS) | {"trim_tail"}


def test_the_manifest_matches_the_golden_file():
    assert_golden("rules_manifest.json", json.dumps(rules_manifest(), indent=2, sort_keys=True, ensure_ascii=False) + "\n")


@pytest.mark.parametrize(
    ("check", "value", "ok"),
    [
        ("has_digit", "MRN 12", True), ("has_digit", "MRN AB", False),
        ("digits_7_15", "555 0100", True), ("digits_7_15", "555 010", False), ("digits_7_15", "1" * 16, False),
        ("digits_8_15", "+44 20 7946 0958", True), ("digits_8_15", "+1 555", False),
        ("ipv6_valid", "2001:db8::1", True), ("ipv6_valid", "1:2:3:4:5:6:7:8", True), ("ipv6_valid", "1:2:3", False), ("ipv6_valid", "1::2::3", False),
        ("ipv6_valid", ":::", False), ("ipv6_valid", "12345::1", False),
    ],
)
def test_the_named_checks(check, value, ok):
    assert CHECKS[check](value, value, len(value)) is ok


def test_not_unit_follower_looks_past_the_match():
    text = "555-0100 mg"
    assert CHECKS["not_unit_follower"]("555-0100", text, 8) is False
    assert CHECKS["not_unit_follower"]("555-0100", "555-0100 and", 8) is True
    assert CHECKS["not_unit_follower"]("555-0100", "555-0100", 8) is True


def test_the_same_input_gives_the_same_hits_in_the_same_order():
    text = "MRN 1234567, a" + AT + "example.org, 192.168.0.1, 12 Example Street"
    first = find_rule_hits(text)
    assert first == find_rule_hits(text)
    assert len(first) >= 4
