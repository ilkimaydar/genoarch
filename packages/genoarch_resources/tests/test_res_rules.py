"""Tests for the curated rules file: every validation rule has a negative test, and anchors keep rules tied to their source rows."""

import pytest
from genoarch_resources import IntendedUse, Rule, Severity, load_rules
from genoarch_resources.rules import MIN_ANCHOR_LENGTH, RULES_FILE, SOURCE_ROW_RE, rule_problems

HEADER = ["rule_id", "source_row", "intended_use", "severity", "code", "anchor", "message"]


def good(**fields):
    base = {
        "rule_id": "R-1",
        "source_row": "L02A-01",
        "intended_use": "REDISTRIBUTE|COMMERCIAL_SERVICE",
        "severity": "BLOCK",
        "code": "SOME_CODE",
        "anchor": "an anchor phrase",
        "message": "Something is barred.",
    }
    base.update(fields)
    return [base[c] for c in HEADER]


def write(tmp_path, rows, header=HEADER):
    path = tmp_path / "rules.tsv"
    path.write_text("\n".join("\t".join(r) for r in [header] + rows) + "\n", encoding="utf-8")
    return path


def test_packaged_rules_load_without_problems():
    rules, issues = load_rules()
    assert issues == []
    assert len(rules) >= 40
    assert len({r.rule_id for r in rules}) == len(rules)
    assert all(SOURCE_ROW_RE.match(r.source_row) for r in rules)
    assert RULES_FILE.name == "licence_rules.tsv"


def test_every_packaged_rule_names_a_source_row_and_an_anchor():
    rules, _ = load_rules()
    assert all(r.source_row and len(r.anchor) >= MIN_ANCHOR_LENGTH and r.message for r in rules)


def test_a_valid_rule_round_trips(tmp_path):
    rules, issues = load_rules(write(tmp_path, [good()]))
    assert issues == []
    (rule,) = rules
    assert rule.severity is Severity.BLOCK
    assert rule.intended_uses == {IntendedUse.REDISTRIBUTE, IntendedUse.COMMERCIAL_SERVICE}
    assert rule.row == 2
    assert rule.anchor == "an anchor phrase"


def test_any_means_every_intended_use(tmp_path):
    (rule,), _ = load_rules(write(tmp_path, [good(intended_use="ANY")]))
    assert rule.intended_uses == frozenset()
    assert all(rule.applies_to(use) for use in IntendedUse)


def test_applies_to_only_the_listed_uses(tmp_path):
    (rule,), _ = load_rules(write(tmp_path, [good(intended_use="PATIENT_DATA")]))
    assert rule.applies_to(IntendedUse.PATIENT_DATA)
    assert not rule.applies_to(IntendedUse.RESEARCH)


def test_anchor_is_stored_collapsed_and_lowercase(tmp_path):
    (rule,), _ = load_rules(write(tmp_path, [good(anchor="Some   MIXED Case Phrase")]))
    assert rule.anchor == "some mixed case phrase"


@pytest.mark.parametrize(
    "fields, column",
    [
        ({"rule_id": "bad id"}, "rule_id"),
        ({"rule_id": ""}, "rule_id"),
        ({"source_row": ""}, "source_row"),
        ({"source_row": "DS02-001"}, "source_row"),
        ({"source_row": "L02C-01"}, "source_row"),
        ({"intended_use": ""}, "intended_use"),
        ({"intended_use": "RESEARCH|SELLING"}, "intended_use"),
        ({"severity": "FATAL"}, "severity"),
        ({"code": "lower case"}, "code"),
        ({"code": "AB"}, "code"),
        ({"anchor": "short"}, "anchor"),
        ({"message": ""}, "message"),
    ],
)
def test_negative_cases_name_file_row_and_column(tmp_path, fields, column):
    rules, issues = load_rules(write(tmp_path, [good(), good(**{"rule_id": "R-2", **fields})]))
    assert [r.rule_id for r in rules] == ["R-1"]
    assert [(i.file, i.row, i.column) for i in issues] == [("rules.tsv", 3, column)]


def test_a_rule_without_a_source_row_is_rejected_with_a_clear_message(tmp_path):
    _, issues = load_rules(write(tmp_path, [good(source_row="")]))
    assert "no rule without a source row" in issues[0].message


def test_duplicate_rule_ids_are_reported(tmp_path):
    rules, issues = load_rules(write(tmp_path, [good(), good()]))
    assert len(rules) == 1 and issues[0].row == 3 and "repeats row 2" in issues[0].message


def test_missing_columns_are_reported(tmp_path):
    rules, issues = load_rules(write(tmp_path, [good()[:6]], header=HEADER[:6]))
    assert rules == [] and [i.column for i in issues] == ["message"]


def test_identifiers_in_a_message_are_rejected(tmp_path):
    bad = "write to " + "someone" + "@" + "example" + ".org"
    rules, issues = load_rules(write(tmp_path, [good(message=bad)]))
    assert rules == [] and "email address" in issues[0].message and "example" not in issues[0].message


def test_rule_problems_flags_a_drifted_anchor_and_ignores_absent_rows(tmp_path, make_resource):
    (rule,), _ = load_rules(write(tmp_path, [good()]))
    present = {"L02A-01": make_resource(id="L02A-01", licence="Contains An Anchor Phrase here")}
    assert rule_problems([rule], present) == []
    drifted = {"L02A-01": make_resource(id="L02A-01", licence="Something else entirely")}
    (problem,) = rule_problems([rule], drifted)
    assert (problem.file, problem.row, problem.column) == ("licence_rules.tsv", 2, "anchor")
    assert "R-1" in problem.message and "L02A-01" in problem.message
    assert rule_problems([rule], {}) == []


def test_rule_dataclass_is_frozen():
    rule = Rule("R", "L02A-01", frozenset(), Severity.NOTE, "CODE", "anchor text", "m")
    with pytest.raises(AttributeError):
        rule.code = "OTHER"


@pytest.mark.parametrize("content, text", [(b"", "file is empty"), (b"\xff\xfe\x00bad", "not valid UTF-8")])
def test_an_unusable_rules_file_gives_no_rules_and_one_issue_naming_the_file(tmp_path, content, text):
    path = tmp_path / "rules.tsv"
    path.write_bytes(content)
    rules, issues = load_rules(path)
    assert rules == []
    assert [(i.file, i.row, i.column) for i in issues] == [("rules.tsv", 1, "*")]
    assert text in issues[0].message
