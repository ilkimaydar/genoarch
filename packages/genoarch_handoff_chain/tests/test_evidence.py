"""A23 and the findings VER12-009, -012, -013: S16, 4a and 4g evidence as drafts for S04. S04's own screen is the judge of every item that leaves here."""
from __future__ import annotations

import pytest
from genoarch_evidence.entered import screen_user_evidence
from genoarch_handoff_chain import (
    HandoffRefused,
    SegregationPolicy,
    complete_draft,
    draft_from_segregation,
    drafts_from_curation,
    drafts_from_mito,
)
from handoff_chain_helpers import load

VARIANT = "3-300000300-T-C"
IDS = {"3-300000300-T-C", "3-300000900-G-A", "7-100000100-C-T"}


def judge(draft):
    return screen_user_evidence([draft.to_item()], variant_ids=IDS, run_as_of="2026-12-25")


def segregation(**changes):
    block = dict(load("s16_segregation.synthetic.json")["segregation"])
    block.update(changes)
    return block


def test_s16_round_trip_passes_strength_only_and_s04_accepts_the_completed_item():
    batch = draft_from_segregation(VARIANT, segregation())
    draft = batch.drafts[0]
    assert (draft.code, draft.strength, draft.origin) == ("PP1", "moderate", "person")
    assert set(draft.notes) >= {"POINTS_NOT_FORWARDED", "RULESET_NOT_FORWARDED", "PP4_COUPLED_NOT_FORWARDED", "HUMAN_CONFIRMATION_REQUIRED"}
    assert draft.missing() == ("citation", "as_of", "asserted_by_ref")
    done = complete_draft(draft, asserted_by_ref="rev_a1", citation="pmid:1234567", as_of="2026-12-01")
    item = done.to_item()
    assert "points" not in item and "ruleset" not in item
    result = judge(done)
    assert not result.refused and result.accepted[0].item.points == 2 and result.accepted[0].item.asserted_by_ref == "rev_a1"


def test_the_fractional_points_are_never_rounded_into_a_strength():
    assert segregation()["points"] == 3.2
    assert draft_from_segregation(VARIANT, segregation()).drafts[0].strength == "moderate"  # the label S16 states, not a rounding of 3.2


def test_the_segregation_policy_is_a_setting_and_another_value_changes_the_output():
    jarvik = draft_from_segregation(VARIANT, segregation(), policy=SegregationPolicy(strength_source="jarvik")).drafts[0]
    assert jarvik.strength == "supporting"
    ar = segregation(model={"mode": "AR"})
    assert draft_from_segregation(VARIANT, ar).held == (("S16", "SEGREGATION_MODE_NOT_SANCTIONED"),)
    assert draft_from_segregation(VARIANT, ar, policy=SegregationPolicy(allowed_modes=("AD", "AR"))).drafts[0].code == "PP1"


def test_a_block_that_is_not_ok_gives_no_draft_and_a_bad_block_is_refused():
    assert draft_from_segregation(VARIANT, segregation(status="ABSTAINED")).drafts == ()
    assert draft_from_segregation(VARIANT, segregation(criterion=None)).held == (("S16", "SEGREGATION_NOT_OK"),)
    for bad in (None, {}, {"status": "OK"}, segregation(strength_tavtigian="Huge"), segregation(criterion="XX9")):
        with pytest.raises(HandoffRefused) as error:
            draft_from_segregation(VARIANT, bad)
        assert error.value.code == "SEGREGATION_BLOCK_INVALID"
    with pytest.raises(HandoffRefused) as variant:
        draft_from_segregation("not a key", segregation())
    assert variant.value.code == "VARIANT_ID_INVALID"


def test_an_incomplete_draft_never_becomes_an_item_and_a_bad_citation_is_refused():
    draft = draft_from_segregation(VARIANT, segregation()).drafts[0]
    with pytest.raises(HandoffRefused) as incomplete:
        draft.to_item()
    assert incomplete.value.code == "EVIDENCE_DRAFT_INCOMPLETE"
    for kwargs in (
        {"citation": "SYN-CASE-1", "asserted_by_ref": "rev_a1", "as_of": "2026-12-01"},
        {"citation": "pmid:1", "asserted_by_ref": "bad ref", "as_of": "2026-12-01"},
                   {"citation": "pmid:1", "asserted_by_ref": "rev_a1", "as_of": "last week"}):
        with pytest.raises(HandoffRefused):
            complete_draft(draft, **kwargs)


def test_mito_items_split_into_drafts_and_held_rows_and_the_ruleset_is_not_forwarded():
    fixture = load("mito_evidence.synthetic.json")
    batch = drafts_from_mito(fixture["variant"], fixture["evidence"], entered=fixture["entered"])
    assert dict(batch.held) == {"PM2:mt_evidence": "AUTOMATED_CODE_COMPUTED_BY_S04", "PP4:SYN:2002": "CODE_OR_STRENGTH_NOT_ENTERABLE"}
    assert [(d.code, d.strength, d.item_id) for d in batch.drafts] == [("PS3", "strong", "SYN:2001")] and "MT_RULESET_NOT_FORWARDED" in batch.notes
    assert "acmg2015_combining" not in str(batch)
    accepted = screen_user_evidence([batch.drafts[0].to_item()], variant_ids={fixture["variant"]}, run_as_of="2026-12-25")
    assert not accepted.refused and accepted.accepted[0].item.points == 4
    without_facts = drafts_from_mito(fixture["variant"], fixture["evidence"])
    assert without_facts.drafts[0].missing() == ("citation", "as_of", "asserted_by_ref")


def test_mito_rows_of_the_wrong_shape_or_status_are_held_or_refused():
    held = drafts_from_mito(VARIANT, [{"code": "PS3", "status": "withheld", "strength": "strong", "source": "SYN:9"}])
    assert held.held == (("PS3:SYN:9", "ITEM_WITHHELD"),) and held.drafts == ()
    with pytest.raises(HandoffRefused) as error:
        drafts_from_mito(VARIANT, [{"code": "PS3"}])
    assert error.value.code == "EVIDENCE_ROW_INVALID"


def test_curation_rows_become_drafts_only_with_public_citations_one_asserter_and_a_label():
    output = load("curation_output.synthetic.json")
    batch = drafts_from_curation(output)
    assert [d.item_id for d in batch.drafts] == ["item_001"] and dict(batch.held) == {
        "item_002": "CITATION_NOT_PUBLIC_ID", "item_003": "STRENGTH_NOT_A_LABEL", "item_004": "ASSERTER_NOT_SINGLE"}
    draft = batch.drafts[0]
    assert (draft.origin, draft.as_of, draft.asserted_by_ref, draft.citation) == ("curated_draft", "2026-12-01", "rev_a1", "pmid:3456789")
    result = judge(draft)
    assert not result.refused and result.accepted[0].item.points == 4
    # the caller's own facts open the held rows: a map to a public identifier and a named asserter
    fuller = drafts_from_curation(output, citations={"SYN-CASE-1": "pmid:5678901"}, asserted_by={"item_004": "rev_b2"})
    assert [d.item_id for d in fuller.drafts] == ["item_001", "item_002", "item_004"] and dict(fuller.held) == {"item_003": "STRENGTH_NOT_A_LABEL"}
    assert all(not judge(d).refused for d in fuller.drafts if d.variant in IDS)


def test_curation_output_of_the_wrong_shape_is_refused():
    for bad in ({}, {"to_s04": [], "replay": None}, {"to_s04": [{"item_id": 1}], "replay": {"as_of": "2026-12-01"}}):
        with pytest.raises(HandoffRefused) as error:
            drafts_from_curation(bad)
        assert error.value.code == "EVIDENCE_ROW_INVALID"
    with pytest.raises(HandoffRefused) as day:
        drafts_from_curation({"to_s04": [], "replay": {"as_of": "soon"}})
    assert day.value.code == "ASOF_INVALID"


def test_a_person_entered_item_with_a_code_that_s04_computes_itself_is_held_not_forwarded():
    held = drafts_from_mito(VARIANT, [{"code": "PM2", "status": "person_entered", "strength": "supporting", "source": "SYN:77"}])
    assert held.drafts == () and held.held == (("PM2:SYN:77", "AUTOMATED_CODE_COMPUTED_BY_S04"),)
