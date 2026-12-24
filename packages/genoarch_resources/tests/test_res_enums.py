"""Tests for the closed vocabularies: spelling tolerance, platform classes and the cost order."""

import pytest
from genoarch_resources.enums import (
    RESTRICTED_CLASSES,
    CommercialUse,
    Cost,
    DatedReleases,
    IntendedUse,
    Kind,
    LicenceClass,
    ReachableVia,
    Severity,
    Status,
    Tri,
    enum_values,
    normalise_token,
)
from hypothesis import given, settings
from hypothesis import strategies as st

SETTINGS = settings(derandomize=True, database=None, deadline=None, max_examples=60)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("open_cc0", "OPEN_CC0"),
        ("  Non-commercial only ", "NONCOMMERCIAL_ONLY"),
        ("non commercial_only", "NONCOMMERCIAL_ONLY"),
        ("Share-Alike", "SHAREALIKE"),
        ("license", "LICENCE"),
        ("OPEN__CC_BY", "OPEN_CC_BY"),
    ],
)
def test_normalise_token_unifies_spelling(raw, expected):
    assert normalise_token(raw) == expected


@pytest.mark.parametrize("member", list(LicenceClass))
def test_every_licence_class_round_trips_through_parse(member):
    assert LicenceClass.parse(str(member)) is member
    assert LicenceClass.parse(str(member).lower()) is member


def test_parse_accepts_spelling_variants():
    assert LicenceClass.parse("open share-alike") is LicenceClass.OPEN_SHAREALIKE
    assert LicenceClass.parse("Noncommercial Only") is LicenceClass.NONCOMMERCIAL_ONLY
    assert Kind.parse("DATA") is Kind.DATA
    assert Status.parse("verified open") is Status.VERIFIED_OPEN


@pytest.mark.parametrize("enum_cls, bad", [(LicenceClass, "OPEN"), (Cost, "CHEAP"), (CommercialUse, "MAYBE"), (Status, "DONE"), (Kind, "dataset")])
def test_parse_rejects_other_words_and_lists_allowed_values(enum_cls, bad):
    with pytest.raises(ValueError) as caught:
        enum_cls.parse(bad)
    message = str(caught.value)
    assert bad in message
    for value in enum_values(enum_cls):
        assert value in message


def test_str_of_a_member_is_its_value():
    assert str(LicenceClass.OPEN_CC0) == "OPEN_CC0"
    assert str(Kind.SERVICE) == "service"
    assert f"{Status.CANDIDATE}" == "CANDIDATE"


def test_platform_class_mapping_is_complete_and_matches_a10():
    letters = {str(m): m.platform_class for m in LicenceClass}
    assert letters == {
        "OPEN_CC0": "A",
        "OPEN_CC_BY": "B",
        "OPEN_ATTRIBUTION_OTHER": "B",
        "OPEN_SHAREALIKE": "C",
        "NONCOMMERCIAL_ONLY": "D",
        "ACADEMIC_ONLY": "D",
        "RESTRICTED_DUA": "D",
        "PAID": "D",
        "UNKNOWN": "U",
    }


def test_restricted_classes_are_the_ones_that_do_not_clear_sharing():
    assert RESTRICTED_CLASSES == {
        LicenceClass.NONCOMMERCIAL_ONLY,
        LicenceClass.ACADEMIC_ONLY,
        LicenceClass.RESTRICTED_DUA,
        LicenceClass.PAID,
        LicenceClass.UNKNOWN,
    }


def test_cost_order_is_free_then_registration_then_academic_then_paid():
    ranks = [Cost.FREE.rank, Cost.FREE_REGISTRATION.rank, Cost.FREE_ACADEMIC.rank, Cost.PAID.rank]
    assert ranks == sorted(ranks) and len(set(ranks)) == 4
    assert Cost.UNKNOWN.rank is None


def test_unknown_cost_is_never_within_any_ceiling_and_never_a_ceiling():
    for ceiling in Cost:
        assert not Cost.UNKNOWN.within(ceiling)
    for cost in Cost:
        assert not cost.within(Cost.UNKNOWN)


@given(st.sampled_from([c for c in Cost if c is not Cost.UNKNOWN]), st.sampled_from([c for c in Cost if c is not Cost.UNKNOWN]))
@SETTINGS
def test_within_is_the_order_on_ranked_costs(cost, ceiling):
    assert cost.within(ceiling) == (cost.rank <= ceiling.rank)


def test_severity_order_puts_block_first():
    assert [s.order for s in (Severity.BLOCK, Severity.OWNER_DECISION, Severity.NOTE)] == [0, 1, 2]


def test_reachable_via_and_tri_cover_the_values_of_the_brief():
    assert set(enum_values(ReachableVia)) == {"HF_HUB", "GITHUB_TOOL", "COLAB", "DRIVE", "API", "NONE"}
    assert set(enum_values(Tri)) == {"YES", "NO", "UNTESTED"}
    assert set(enum_values(DatedReleases)) == {"YES", "NO", "UNKNOWN"}


def test_intended_use_values():
    assert set(enum_values(IntendedUse)) == {"RESEARCH", "COMMERCIAL_SERVICE", "REDISTRIBUTE", "THIRD_PARTY_ACCESS", "PATIENT_DATA"}
