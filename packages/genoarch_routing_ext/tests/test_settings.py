"""The settings objects: one per owner decision, each stamping DEFAULT_ASSUMED notes (R13 brief item 9)."""

from __future__ import annotations

import dataclasses

import pytest
from genoarch_routing.common import RoutingError
from genoarch_routing_ext import settings as S

POLICIES = [
    (S.DEFAULT_ATTESTATION, ("D-S08-1", "OD-048")),
    (S.DEFAULT_ALERTS, ("NO_ID_S08_10_EMAIL_PROVIDER_DPA",)),
    (S.DEFAULT_CURATOR, ("NO_ID_S08_11_CLINGEN_SOP_LICENCE",)),
    (S.DEFAULT_WITHDRAWAL, ("OD-144", "OD-013")),
    (S.DEFAULT_TARGETS, ("SB7-D1",)),
    (S.DEFAULT_SCOPE, ("SB7-D2",)),
    (S.DEFAULT_CLASS_SOURCE, ("SB7-D3",)),
    (S.DEFAULT_COHORT, ("SB7-D4",)),
    (S.DEFAULT_IMPORTER, ("SB7-D4",)),
    (S.DEFAULT_WORKSHEET, ("SB7-D6",)),
    (S.DEFAULT_RECLASS, ("SB7-D7",)),
]


@pytest.mark.parametrize("policy,ids", POLICIES)
def test_every_policy_carries_its_decision_ids_and_a_default_assumed_note(policy, ids):
    assert tuple(policy.decision_ids) == ids
    note = policy.note("T-1") if "task_id" not in policy.note.__code__.co_varnames[:1] and policy.note.__defaults__ is None else policy.note()
    assert note["label"] == "DEFAULT_ASSUMED" and note["owner_decision"] == "not made"
    assert tuple(note["decision_ids"]) == ids and note["choice"] and note["source"]


@pytest.mark.parametrize("policy,ids", POLICIES)
def test_policies_are_frozen(policy, ids):
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(policy, dataclasses.fields(policy)[0].name, "x")


def test_a_value_outside_the_options_is_refused():
    for factory, field in (
        (S.AttestationPolicy, "who_may_attest"),
        (S.AlertPolicy, "channel"),
        (S.WithdrawalPolicy, "note_mode"),
        (S.TargetPolicy, "targets"),
        (S.ScopePolicy, "option"),
        (S.ClassSourcePolicy, "source"),
        (S.CohortPolicy, "locality"),
        (S.WorksheetPolicy, "model"),
        (S.ReclassPolicy, "release_slice"),
    ):
        with pytest.raises(RoutingError):
            factory(**{field: "not_an_option"})


def test_the_defaults_are_the_specification_defaults():
    assert S.DEFAULT_ATTESTATION.roles == ("investigator",)
    assert S.DEFAULT_ALERTS.channel == "inapp"
    assert S.DEFAULT_WITHDRAWAL.note_mode == "mark_and_notify"
    assert S.DEFAULT_TARGETS.targets == "clinvar_only"
    assert S.DEFAULT_SCOPE.required_scope == "repository_deposit"
    assert S.DEFAULT_CLASS_SOURCE.source == "copy_signoff"
    assert S.DEFAULT_COHORT.locality == "local_single_account"
    assert S.DEFAULT_WORKSHEET.model == "fold"
    assert S.DEFAULT_RECLASS.release_slice == "R2"
    assert S.DEFAULT_IMPORTER.tool_licences_read_by_person is False and S.DEFAULT_CURATOR.sop_version_recorded_by_person is None


def test_scope_options_map_to_the_scope_names_the_governance_gate_knows():
    assert {o: S.ScopePolicy(o).required_scope for o in S.ScopePolicy.OPTIONS} == {
        "new_scope": "repository_deposit",
        "level2": "level2_phenotype_variant",
        "level1": "level1_terms",
    }
