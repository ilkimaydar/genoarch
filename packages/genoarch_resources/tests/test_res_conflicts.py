"""Tests for the field-derived conflict checks, curated rule firing and ordering."""

import itertools

import pytest
from genoarch_resources import (
    CommercialUse,
    Conflict,
    Cost,
    IntendedUse,
    Kind,
    LicenceClass,
    Rule,
    Severity,
    Status,
    field_conflicts,
    natural_key,
)
from genoarch_resources.conflicts import rule_conflicts, sort_conflicts, unregistered
from genoarch_resources.enums import RESTRICTED_CLASSES
from hypothesis import given, settings
from hypothesis import strategies as st

SETTINGS = settings(derandomize=True, database=None, deadline=None, max_examples=300)
CLEAN = dict(licence_class=LicenceClass.OPEN_CC_BY, cost=Cost.FREE, commercial_use=CommercialUse.YES, status=Status.VERIFIED_OPEN)


def pairs(conflicts):
    return {(str(c.code), str(c.severity)) for c in conflicts}


def codes(make_resource, use, **fields):
    row = make_resource(**{**CLEAN, **fields})
    return pairs(field_conflicts(row, use))


@pytest.mark.parametrize("use", list(IntendedUse))
def test_a_clean_open_verified_row_has_no_field_conflicts(make_resource, use):
    assert codes(make_resource, use) == set()


@pytest.mark.parametrize(
    "fields, expected",
    [
        ({"licence_class": LicenceClass.UNKNOWN}, {("LICENCE_UNRESOLVED", "OWNER_DECISION")}),
        ({"licence_class": LicenceClass.ACADEMIC_ONLY}, {("ACADEMIC_STATUS_REQUIRED", "NOTE")}),
        ({"cost": Cost.PAID}, {("PAID_RESOURCE", "OWNER_DECISION")}),
        ({"status": Status.CANDIDATE}, {("TERMS_NOT_VERIFIED", "NOTE")}),
        ({"status": Status.RESTRICTED_OWNER_ACTION}, {("OWNER_ACTION_PENDING", "OWNER_DECISION")}),
        ({"status": Status.REJECTED}, {("REJECTED_ROW", "BLOCK")}),
        ({"commercial_use": CommercialUse.NO}, set()),
    ],
)
def test_research_checks(make_resource, fields, expected):
    assert codes(make_resource, IntendedUse.RESEARCH, **fields) == expected


@pytest.mark.parametrize(
    "fields, expected",
    [
        ({"commercial_use": CommercialUse.NO}, {("COMMERCIAL_USE_BARRED", "BLOCK")}),
        ({"commercial_use": CommercialUse.NEEDS_LICENCE}, {("COMMERCIAL_LICENCE_NEEDED", "BLOCK")}),
        ({"commercial_use": CommercialUse.UNKNOWN}, {("COMMERCIAL_USE_UNCLEARED", "BLOCK")}),
        ({"licence_class": LicenceClass.NONCOMMERCIAL_ONLY}, {("CLASS_CONTRADICTS_COMMERCIAL_FLAG", "BLOCK")}),
        ({"licence_class": LicenceClass.ACADEMIC_ONLY}, {("CLASS_CONTRADICTS_COMMERCIAL_FLAG", "BLOCK")}),
        ({"licence_class": LicenceClass.UNKNOWN}, {("LICENCE_UNRESOLVED", "BLOCK")}),
        ({"licence_class": LicenceClass.OPEN_SHAREALIKE}, {("SHARE_ALIKE_DUTY", "OWNER_DECISION")}),
        ({"cost": Cost.PAID}, {("PAID_RESOURCE", "OWNER_DECISION")}),
        ({"status": Status.CANDIDATE}, {("TERMS_NOT_VERIFIED", "BLOCK")}),
        ({"status": Status.RESTRICTED_OWNER_ACTION}, {("OWNER_ACTION_PENDING", "OWNER_DECISION")}),
        ({"status": Status.REJECTED}, {("REJECTED_ROW", "BLOCK")}),
    ],
)
def test_commercial_service_checks(make_resource, fields, expected):
    assert codes(make_resource, IntendedUse.COMMERCIAL_SERVICE, **fields) == expected


@pytest.mark.parametrize("cls", sorted(RESTRICTED_CLASSES, key=str))
@pytest.mark.parametrize(
    "use, code", [(IntendedUse.REDISTRIBUTE, "REDISTRIBUTION_NOT_CLEARED"), (IntendedUse.THIRD_PARTY_ACCESS, "THIRD_PARTY_ACCESS_NOT_CLEARED")]
)
def test_restricted_classes_block_sharing(make_resource, cls, use, code):
    assert (code, "BLOCK") in codes(make_resource, use, licence_class=cls)


@pytest.mark.parametrize(
    "use, fields, expected",
    [
        (IntendedUse.REDISTRIBUTE, {"licence_class": LicenceClass.OPEN_SHAREALIKE}, {("SHARE_ALIKE_DUTY", "OWNER_DECISION")}),
        (IntendedUse.THIRD_PARTY_ACCESS, {"licence_class": LicenceClass.OPEN_SHAREALIKE}, set()),
        (IntendedUse.REDISTRIBUTE, {"redistribution": "NO"}, {("REDISTRIBUTION_BARRED", "BLOCK")}),
        (IntendedUse.REDISTRIBUTE, {"redistribution": " no "}, {("REDISTRIBUTION_BARRED", "BLOCK")}),
        (IntendedUse.REDISTRIBUTE, {"redistribution": "NOT_STATED"}, set()),
        (IntendedUse.THIRD_PARTY_ACCESS, {"redistribution": "NO"}, set()),
        (IntendedUse.REDISTRIBUTE, {"status": Status.CANDIDATE}, {("TERMS_NOT_VERIFIED", "BLOCK")}),
    ],
)
def test_sharing_checks_by_use(make_resource, use, fields, expected):
    assert codes(make_resource, use, **fields) == expected


@pytest.mark.parametrize("kind, blocked", [(Kind.SERVICE, True), (Kind.MODEL, False), (Kind.DATA, False)])
def test_patient_data_is_blocked_for_hosted_services_only(make_resource, kind, blocked):
    found = codes(make_resource, IntendedUse.PATIENT_DATA, kind=kind)
    assert (("PATIENT_DATA_NOT_CLEARED", "BLOCK") in found) is blocked


def test_field_conflicts_cite_the_rows_own_id(make_resource):
    row = make_resource(id="X-9", **{**CLEAN, "status": Status.REJECTED})
    (conflict,) = field_conflicts(row, IntendedUse.RESEARCH)
    assert (conflict.resource_id, conflict.source_row, conflict.rule_id, conflict.intended_use) == ("X-9", "X-9", "FIELD:REJECTED_ROW", IntendedUse.RESEARCH)


def test_unregistered_id_is_a_block_without_a_source_row():
    conflict = unregistered("NOPE-1", IntendedUse.RESEARCH)
    assert conflict.severity is Severity.BLOCK and conflict.source_row is None and conflict.code == "UNREGISTERED_RESOURCE"
    assert "NOPE-1" in conflict.message


# curated rules


def rule(source_row="X-1", uses=frozenset({IntendedUse.PATIENT_DATA}), severity=Severity.BLOCK, rule_id="R-1"):
    return Rule(rule_id, source_row, frozenset(uses), severity, "CODE_X", "anchor text", "Message.")


def test_curated_rules_fire_for_their_row_and_use_only(make_resource):
    row = make_resource(id="X-1")
    assert [c.rule_id for c in rule_conflicts(row, IntendedUse.PATIENT_DATA, [rule()])] == ["R-1"]
    assert rule_conflicts(row, IntendedUse.RESEARCH, [rule()]) == []
    assert rule_conflicts(make_resource(id="X-2"), IntendedUse.PATIENT_DATA, [rule()]) == []


def test_any_rule_fires_for_every_use(make_resource):
    row = make_resource(id="X-1")
    assert all(len(rule_conflicts(row, use, [rule(uses=frozenset())])) == 1 for use in IntendedUse)


def test_curated_conflict_cites_the_source_row_and_rule(make_resource):
    (conflict,) = rule_conflicts(make_resource(id="X-1"), IntendedUse.PATIENT_DATA, [rule()])
    assert (conflict.source_row, conflict.rule_id, conflict.code, conflict.message) == ("X-1", "R-1", "CODE_X", "Message.")


# ordering


@pytest.mark.parametrize(
    "ids, expected",
    [
        (["L02A-10", "L02A-2", "L02A-1"], ["L02A-1", "L02A-2", "L02A-10"]),
        (["B-1", "A-2", "A-10", "a-3"], ["A-2", "a-3", "A-10", "B-1"]),
        (["DS02-010", "DS02-009", "DS01-100"], ["DS01-100", "DS02-009", "DS02-010"]),
    ],
)
def test_natural_key_sorts_numbers_by_value(ids, expected):
    assert sorted(ids, key=natural_key) == expected


@given(st.lists(st.tuples(st.sampled_from(["A", "B", "L02A"]), st.integers(min_value=0, max_value=500)), min_size=1, max_size=12, unique=True))
@SETTINGS
def test_natural_key_agrees_with_sorting_by_prefix_and_number(parts):
    ids = [f"{p}-{n}" for p, n in parts]
    assert sorted(ids, key=natural_key) == [f"{p}-{n}" for p, n in sorted(parts)]


def test_sort_conflicts_puts_blocks_first_then_resource_then_rule():
    def make(rid, severity, rule_id="FIELD:A"):
        return Conflict(resource_id=rid, source_row=rid, rule_id=rule_id, severity=severity, code="C", message="m", intended_use=IntendedUse.RESEARCH)

    items = [
        make("A-10", Severity.NOTE),
        make("A-2", Severity.BLOCK, "FIELD:Z"),
        make("A-10", Severity.BLOCK),
        make("A-2", Severity.BLOCK, "FIELD:B"),
        make("A-1", Severity.OWNER_DECISION),
    ]
    ordered = sort_conflicts(items)
    assert [(c.severity.value, c.resource_id, c.rule_id) for c in ordered] == [
        ("BLOCK", "A-2", "FIELD:B"),
        ("BLOCK", "A-2", "FIELD:Z"),
        ("BLOCK", "A-10", "FIELD:A"),
        ("OWNER_DECISION", "A-1", "FIELD:A"),
        ("NOTE", "A-10", "FIELD:A"),
    ]


# invariants over the whole combination space


@given(
    st.sampled_from(list(LicenceClass)),
    st.sampled_from(list(Cost)),
    st.sampled_from(list(CommercialUse)),
    st.sampled_from(list(Status)),
    st.sampled_from(list(Kind)),
    st.sampled_from(["", "NO", "YES_ATTRIBUTION", "UNKNOWN"]),
    st.sampled_from(list(IntendedUse)),
)
@SETTINGS
def test_field_checks_fail_closed_for_every_combination(licence_class, cost, commercial, status, kind, redistribution, use):
    from genoarch_resources import Resource

    row = Resource(
        id="P-1",
        name="n",
        licence_class=licence_class,
        cost=cost,
        commercial_use=commercial,
        status=status,
        kind=kind,
        redistribution=redistribution or None,
    )
    found = field_conflicts(row, use)
    blocked = any(c.severity is Severity.BLOCK for c in found)
    assert all(c.resource_id == "P-1" and c.rule_id.startswith("FIELD:") for c in found)
    if status is Status.REJECTED:
        assert blocked
    if use is IntendedUse.COMMERCIAL_SERVICE and (commercial is not CommercialUse.YES or status is Status.CANDIDATE):
        assert blocked
    if use in (IntendedUse.REDISTRIBUTE, IntendedUse.THIRD_PARTY_ACCESS) and licence_class in RESTRICTED_CLASSES:
        assert blocked
    if use is IntendedUse.PATIENT_DATA and kind is Kind.SERVICE:
        assert blocked


def test_the_whole_space_has_no_unknown_class_with_an_empty_commercial_answer(make_resource):
    for cls, commercial in itertools.product(LicenceClass, CommercialUse):
        row = make_resource(licence_class=cls, commercial_use=commercial, status=Status.VERIFIED_OPEN, cost=Cost.FREE)
        found = field_conflicts(row, IntendedUse.COMMERCIAL_SERVICE)
        if cls is LicenceClass.UNKNOWN:
            assert found, (cls, commercial)
