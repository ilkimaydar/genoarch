"""Person-entered items (S04 section 4.4): accepted shape, every refusal code, and the proof that the software never asserts them."""

from __future__ import annotations

import itertools

import pytest
from genoarch_evidence import codes, screen_user_evidence
from genoarch_evidence.criteria import evaluate_variant
from genoarch_evidence.models import Direction, EvidenceItem, GeneContext, Params, S03Variant, Strength
from genoarch_evidence.wording import REFUSAL_MESSAGES
from pydantic import ValidationError

from ._helpers import ADDRESS_LIKE, DOI, person_item, variant

VID = "12-100000100-G-A"


def screen(items, as_of=None, ids=(VID,)):
    return screen_user_evidence(items, variant_ids=set(ids), run_as_of=as_of)


def refusal_of(item, **kw):
    result = screen([item], **kw)
    assert not result.accepted and len(result.refused) == 1
    return result.refused[0].refusal


def test_an_item_with_all_fields_is_accepted_and_keeps_who_asserted_it():
    result = screen([person_item("PS2", citation=DOI)])
    item = result.accepted[0].item
    assert result.accepted[0].variant == VID and not result.refused
    assert (item.code, item.direction, item.strength, item.points, item.status) == ("PS2", Direction.PATHOGENIC, Strength.STRONG, 4, "met")
    assert (item.automation, item.asserted_by, item.asserted_by_ref, item.source, item.as_of) == ("person", "person", "rev_a", DOI, "2026-01-15")


def test_every_person_code_is_accepted_with_its_own_direction_and_points():
    expected = {"PS2": 4, "PM6": 2, "PM3": 2, "PP1": 1, "BS4": -4, "PS3": 4, "BS3": -4, "PS4": 4, "BS2": -4, "PM1": 2}
    for code, entry in codes.ENTERED_BY_CODE.items():
        strength = entry.nominal
        item = screen([person_item(code, strength=strength)]).accepted[0].item
        assert item.points == expected[code], code
    assert set(expected) == set(codes.ENTERED_CODES)


def test_the_strength_label_may_differ_from_the_nominal_one():
    assert screen([person_item("PS3", strength="very_strong")]).accepted[0].item.points == 8
    assert screen([person_item("BS3", strength="supporting")]).accepted[0].item.points == -1


@pytest.mark.parametrize(
    "raw,expected",
    [
        (person_item("PS2", origin="software"), "ORIGIN_NOT_ALLOWED"),
        (person_item("PS2", origin="auto"), "ORIGIN_NOT_ALLOWED"),
        (person_item("PS2", origin="curated_draft"), "DRAFT_NEEDS_ITEM_ID"),
        (person_item("PVS1"), "CODE_IS_AUTOMATED"),
        (person_item("PP3"), "CODE_IS_AUTOMATED"),
        (person_item("PM2"), "CODE_IS_AUTOMATED"),
        (person_item("BA1"), "CODE_IS_AUTOMATED"),
        (person_item("PP2"), "CODE_WITHHELD_BY_DESIGN"),
        (person_item("PP5"), "CODE_WITHHELD_BY_DESIGN"),
        (person_item("BP6"), "CODE_WITHHELD_BY_DESIGN"),
        (person_item("PP4"), "CODE_WITHHELD_BY_DESIGN"),
        (person_item("BP1"), "CODE_WITHHELD_BY_DESIGN"),
        (person_item("XX9"), "CODE_NOT_ENTERABLE"),
        (person_item("PS1"), "CODE_NOT_ENTERABLE"),
        (person_item("PS2", direction="benign"), "DIRECTION_MISMATCH"),
        (person_item("PS2", strength="huge"), "ITEM_MALFORMED"),
        (person_item("PS2", points=3), "POINTS_NOT_FROM_STRENGTH"),
        (person_item("BS2", points=4), "POINTS_NOT_FROM_STRENGTH"),
        (person_item("PS2", points=True), "POINTS_NOT_FROM_STRENGTH"),
        (person_item("PS2", citation="a book I read"), "CITATION_INVALID"),
        (person_item("PS2", citation="https://example.org/x"), "CITATION_INVALID"),
        (person_item("PS2", citation="pmid:0"), "CITATION_INVALID"),
        (person_item("PS2", citation=12), "CITATION_INVALID"),
        (person_item("PS2", vid="1-5-A-C"), "VARIANT_NOT_IN_INPUT"),
        (person_item("PS2", as_of="2027-01-01"), "AFTER_ASOF"),
        (person_item("PS2", as_of="yesterday"), "ITEM_MALFORMED"),
        (person_item("PS2", as_of="9999-99"), "ITEM_MALFORMED"),
        (person_item("PS2", as_of="2026-13-01"), "ITEM_MALFORMED"),
        (person_item("PS2", vid=["x"]), "ITEM_MALFORMED"),
        (person_item("PS2", vid={"a": 1}), "ITEM_MALFORMED"),
        (person_item("PS2", asserted_by_ref=ADDRESS_LIKE), "ITEM_MALFORMED"),
        (person_item("PS2", asserted_by_ref="Dr. Name Surname"), "ITEM_MALFORMED"),
        ({"variant": VID}, "ITEM_MALFORMED"),
        ("PS2", "ITEM_MALFORMED"),
        (dict(person_item("PS2"), extra=1), "ITEM_MALFORMED"),
        (person_item("PS2", origin="curated_draft", item_id="bad id!"), "ITEM_MALFORMED"),
    ],
)
def test_every_refusal_has_its_code_and_a_fixed_sentence(raw, expected):
    result = screen([raw], as_of="2026-12-25")
    assert [r.refusal for r in result.refused] == [expected] and not result.accepted
    assert result.refused[0].message == REFUSAL_MESSAGES[expected]


def test_a_month_only_date_is_read_at_its_last_day_against_the_run_date():
    assert refusal_of(person_item("PS2", as_of="2026-12"), as_of="2026-12-25") == "AFTER_ASOF"
    assert screen([person_item("PS2", as_of="2026-11")], as_of="2026-12-25").accepted
    assert screen([person_item("PS2", as_of="2026-12-25")], as_of="2026-12-25").accepted
    assert screen([person_item("PS2", as_of="2030-01-01")], as_of=None).accepted  # no run date: nothing to compare with


def test_a_curated_draft_needs_the_record_of_its_acceptance():
    item = screen([person_item("PS2", origin="curated_draft", item_id="item_0001")]).accepted[0].item
    assert item.detail == {"origin": "curated_draft", "group": "PS2/PM6", "item_id": "item_0001"} and item.asserted_by == "person"


def test_one_item_per_test_group_and_variant_and_the_refused_one_does_not_count():
    result = screen(
        [person_item("PS2"), person_item("PM6", strength="moderate"), person_item("PP1", strength="supporting"), person_item("BS4"), person_item("PS3")]
    )
    assert [a.item.code for a in result.accepted] == ["PS2", "PP1", "PS3"] and [r.refusal for r in result.refused] == ["GROUP_DUPLICATE", "GROUP_DUPLICATE"]
    other = screen([person_item("PS2"), person_item("PS2", vid="1-100-A-C")], ids=(VID, "1-100-A-C"))
    assert len(other.accepted) == 2  # the same code on another variant is a different item


def test_the_model_refuses_to_let_the_software_assert_a_person_criterion():
    base = dict(direction=Direction.PATHOGENIC, strength=Strength.STRONG, points=4, source="S03 freq", automation="auto", asserted_by="software_rule")
    for code in codes.ENTERED_CODES + codes.WITHHELD_BY_DESIGN + codes.PLANNED_AUTOMATED_CODES:
        with pytest.raises(ValidationError):
            EvidenceItem(code=code, **base)
    with pytest.raises(ValidationError):  # and a person cannot enter what the software evaluates
        EvidenceItem(
            code="PP3",
            direction=Direction.PATHOGENIC,
            strength=Strength.MODERATE,
            points=2,
            source=DOI,
            automation="person",
            asserted_by="person",
            asserted_by_ref="rev_a",
        )
    with pytest.raises(ValidationError):  # a person-asserted item names the person
        EvidenceItem(code="PS2", direction=Direction.PATHOGENIC, strength=Strength.STRONG, points=4, source=DOI, automation="person", asserted_by="person")
    with pytest.raises(ValidationError):  # points carry the direction's sign
        EvidenceItem(
            code="PM2", direction=Direction.BENIGN, strength=Strength.SUPPORTING, points=1, source="S03", automation="auto", asserted_by="software_rule"
        )


def test_no_automated_evaluator_can_return_a_person_only_code_over_a_sweep_of_inputs():
    consequences = [
        "missense_variant",
        "stop_gained",
        "frameshift_variant",
        "inframe_deletion",
        "synonymous_variant",
        "intron_variant",
        "5_prime_UTR_variant",
        "odd",
    ]
    freqs = [
        None,
        {"state": "RARE_RESOLVED", "pm2_eligible": True},
        {"state": "COMMON", "ba1_candidate": True},
        {"state": "COMMON", "bs1_candidate": True},
        {"state": "UNRESOLVED_ANCESTRY"},
    ]
    scores = [
        {},
        {"alphamissense": 0.995, "esm1b": -30.0, "revel": 0.99, "spliceai": 0.9},
        {"alphamissense": 0.001, "esm1b": 9.0, "revel": 0.001, "spliceai": 0.0},
    ]
    seen = set()
    for consequence, freq, score, mode, mech, repeat in itertools.product(
        consequences, freqs, scores, ("open_only", "academic_nc", "byo"), ("LoF", "GoF", "DN", "unknown"), (None, True, False)
    ):
        v = S03Variant.model_validate(variant(consequence=consequence, freq=freq, scores=score, lof="HC", nmd=True, in_repeat_region=repeat))
        outcome = evaluate_variant(v, GeneContext(mechanism=mech), Params(licence_mode=mode, second_predictor="esm1b"), None)
        seen.update(i.code for i in outcome.items)
        assert not {i.code for i in outcome.items} & codes.PERSON_ONLY
    assert {"PM2", "BA1", "BS1", "PP3", "BP4", "PVS1", "PM4", "BP3"} <= seen


def test_the_withheld_and_automated_lists_are_the_specification_lists():
    assert codes.WITHHELD_BY_DESIGN == ("PP2", "BP1", "PP4", "PP5", "BP6")
    assert set(codes.ENTERED_CODES) - {"PM1"} == {"PS2", "PM6", "PM3", "PP1", "BS4", "PS3", "BS3", "PS4", "BS2"}
    assert set(codes.AUTOMATED_CODES) | set(codes.PLANNED_AUTOMATED_CODES) == {"PVS1", "PM2", "BA1", "BS1", "PM4", "BP3", "PP3", "BP4", "PS1", "PM5"}
