"""VER27-006: the label that travels with an output reads CALLER_SET once the caller holds a pick other than the default (as VER22-007 does in routing_ext).

DEFAULT_ASSUMED stays the text for the default of each decision (TH17, TH18, D-S16-4, TH13); the decision id and an explicit label are printed as given; a value
of the output is never touched. One group of cases per policy class.
"""
from __future__ import annotations

import dataclasses

import pytest
from genoarch_handoff_chain import (
    DEFAULT_FREQUENCY_POLICY,
    DEFAULT_PERMIT_POLICY,
    DEFAULT_REASON_PICKS,
    DEFAULT_SEGREGATION_POLICY,
    FrequencyFlagPolicy,
    PermitPolicy,
    ReasonPicks,
    SegregationPolicy,
    assumed_label,
    draft_from_segregation,
    permit_gate,
    reason_register,
    s04_variants,
)
from handoff_chain_helpers import load

CASES = [
    (DEFAULT_FREQUENCY_POLICY, "TH18", [{"common_candidate": "ba1"}, {"ba1_floor_lb95": 0.01}, {"include_common": False}]),
    (DEFAULT_PERMIT_POLICY, "TH17", [{"drop_when": "false_only"}, {"when_missing": "keep"}, {"family_permit": ()}]),
    (DEFAULT_SEGREGATION_POLICY, "D-S16-4", [{"strength_source": "jarvik"}, {"allowed_modes": ("AD", "AR")}]),
    (DEFAULT_REASON_PICKS, "TH13", [{"s03": (("NO_PEDIGREE", "no_evidence_found"),)}]),
]
VARIANT = "3-300000300-T-C"
MODELS = {"de_novo": [{"gene": "G1"}], "mt": [{"gene": "G4"}]}
GRANTED = {"singleton": True, "recessive": True, "denovo": True, "segregation": True, "mito": True}


@pytest.mark.parametrize(("default", "decision", "changes"), CASES, ids=[c[1] for c in CASES])
def test_the_default_reads_default_assumed_and_any_other_pick_reads_caller_set(default, decision, changes):
    assert assumed_label(default) == f"DEFAULT_ASSUMED {decision} (UNVERIFIED)"
    assert assumed_label(type(default)()) == assumed_label(default)
    for change in changes:
        assert assumed_label(dataclasses.replace(default, **change)) == f"CALLER_SET {decision} (UNVERIFIED)", change


@pytest.mark.parametrize(("default", "decision", "changes"), CASES, ids=[c[1] for c in CASES])
def test_a_renamed_decision_or_an_explicit_label_is_printed_as_given_when_no_pick_changed(default, decision, changes):
    assert assumed_label(dataclasses.replace(default, decision=decision + "x")) == f"DEFAULT_ASSUMED {decision}x (UNVERIFIED)"
    assert assumed_label(dataclasses.replace(default, label="OWNER_SET")) == f"OWNER_SET {decision} (UNVERIFIED)"
    assert assumed_label(dataclasses.replace(default, label="OWNER_SET", **changes[0])) == f"OWNER_SET {decision} (UNVERIFIED)"


def test_the_outputs_of_the_three_chain_steps_carry_the_label_of_the_pick_that_shaped_them():
    s03 = load("s03_output.synthetic.json")
    assert s04_variants(s03).default_assumed == ("DEFAULT_ASSUMED TH18 (UNVERIFIED)",)
    assert s04_variants(s03, policy=FrequencyFlagPolicy(include_common=False)).default_assumed == ("CALLER_SET TH18 (UNVERIFIED)",)
    assert permit_gate(MODELS, GRANTED).default_assumed == ("DEFAULT_ASSUMED TH17 (UNVERIFIED)",)
    assert permit_gate(MODELS, GRANTED, PermitPolicy(when_missing="keep")).default_assumed == ("CALLER_SET TH17 (UNVERIFIED)",)
    segregation = load("s16_segregation.synthetic.json")["segregation"]
    assert draft_from_segregation(VARIANT, segregation).default_assumed == ("DEFAULT_ASSUMED D-S16-4 (UNVERIFIED)",)
    jarvik = draft_from_segregation(VARIANT, segregation, policy=SegregationPolicy(strength_source="jarvik"))
    assert jarvik.default_assumed == ("CALLER_SET D-S16-4 (UNVERIFIED)",)


def test_the_s03_reason_rows_carry_the_label_of_the_picks_that_made_them():
    default_rows = [row.source for row in reason_register() if row.stage == "S03"]
    assert default_rows and set(default_rows) == {"DEFAULT_ASSUMED TH13 (UNVERIFIED)"}
    picks = ReasonPicks(s03=(("NO_PEDIGREE", "no_evidence_found"),))
    rows = [row.source for row in reason_register(picks) if row.stage == "S03"]
    assert rows and set(rows) == {"CALLER_SET TH13 (UNVERIFIED)"}


def test_a_changed_pick_changes_no_value_beside_the_label():
    segregation = load("s16_segregation.synthetic.json")["segregation"]
    same = draft_from_segregation(VARIANT, segregation, policy=SegregationPolicy(allowed_modes=("AD", "AR")))
    base = draft_from_segregation(VARIANT, segregation)
    assert same.drafts == base.drafts and same.held == base.held and same.default_assumed != base.default_assumed
