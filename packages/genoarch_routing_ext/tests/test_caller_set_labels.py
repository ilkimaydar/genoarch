"""VER22-007: a note says DEFAULT_ASSUMED only while the policy holds the default of its decision; another value reads CALLER_SET (as in sibling packages)."""

from __future__ import annotations

import pytest
from genoarch_routing_ext import settings as S

CASES = [
    (S.DEFAULT_ATTESTATION, S.AttestationPolicy(who_may_attest="clinician_only"), ()),
    (S.DEFAULT_ALERTS, S.AlertPolicy(channel="email"), ()),
    (S.DEFAULT_CURATOR, S.CuratorPolicy(sop_version_recorded_by_person="sop-v1"), ()),
    (S.DEFAULT_WITHDRAWAL, S.WithdrawalPolicy(note_mode="mark_notify_and_draft_note"), ()),
    (S.DEFAULT_TARGETS, S.TargetPolicy(targets="all_archives"), ("SB7-04",)),
    (S.DEFAULT_SCOPE, S.ScopePolicy(option="level2"), ("SB7-04",)),
    (S.DEFAULT_CLASS_SOURCE, S.ClassSourcePolicy(source="variant_list_without_class"), ("SB7-03",)),
    (S.DEFAULT_COHORT, S.CohortPolicy(locality="hosted_pooling"), ("SB7-07",)),
    (S.DEFAULT_IMPORTER, S.ImporterPolicy(tool_licences_read_by_person=True), ()),
    (S.DEFAULT_WORKSHEET, S.WorksheetPolicy(model="two_models"), ()),
    (S.DEFAULT_RECLASS, S.ReclassPolicy(release_slice="R1_local_only"), ()),
]
IDS = [type(default).__name__ for default, _, _ in CASES]


@pytest.mark.parametrize(("default", "changed", "args"), CASES, ids=IDS)
def test_the_default_reads_default_assumed_and_another_value_reads_caller_set(default, changed, args):
    assert default.note(*args)["label"] == "DEFAULT_ASSUMED"
    note = changed.note(*args)
    assert note["label"] == "CALLER_SET"
    assert note["decision_ids"] == default.note(*args)["decision_ids"] and note["owner_decision"] == "not made"


def test_the_two_values_of_the_reviewers_probe_are_labelled_by_what_the_caller_chose():
    assert S.TargetPolicy("all_archives").note("SB7-04")["label"] == "CALLER_SET"
    assert S.ScopePolicy("level2").note("SB7-04")["label"] == "CALLER_SET"
    assert S.ScopePolicy("level1").note("SB7-04")["label"] == "CALLER_SET"
    assert S.TargetPolicy("clinvar_only").note("SB7-04")["label"] == "DEFAULT_ASSUMED"
    assert S.ScopePolicy("new_scope").note("SB7-04")["label"] == "DEFAULT_ASSUMED"


def test_a_gated_deposit_labels_each_policy_note_by_what_the_caller_chose():
    from .test_deposit_gates import run

    assert [n["label"] for n in run()["output"]["default_assumed"]] == ["DEFAULT_ASSUMED", "DEFAULT_ASSUMED"]
    changed = run(attestation_scope="level2_phenotype_variant", scope=S.ScopePolicy("level2"))["output"]["default_assumed"]
    assert [n["label"] for n in changed] == ["DEFAULT_ASSUMED", "CALLER_SET"]
