"""D-SF2 owner decisions as settings: defaults, labels, validation, and that another value changes the output."""

from __future__ import annotations

import genoarch_governance_ext as ext
import pytest
from genoarch_gov.decisions import STATUS_NOT_DECIDED
from genoarch_governance_ext import (
    DEFAULT_SETTINGS,
    LABEL_DEFAULT_ASSUMED,
    GovernanceSettings,
    RetentionRegistry,
    SettingsError,
    all_store_classes,
    decision_rows,
    policy_markdown,
)


def test_defaults_are_the_recommendations():
    assert (DEFAULT_SETTINGS.case_retention_model, DEFAULT_SETTINGS.phi_posture, DEFAULT_SETTINGS.controlled_access) == ("C", "a", "refuse")
    assert DEFAULT_SETTINGS.chain_retention_years == 3
    assert ext.SF2_DECISIONS and all(d.status == STATUS_NOT_DECIDED for d in ext.SF2_DECISIONS)


def test_every_row_is_labelled_default_assumed_and_undecided():
    rows = decision_rows()
    assert [r["decision_id"] for r in rows] == ["D-SF1-1", "D-SF1-5", "D-SF2-1", "D-SF2-2", "D-SF2-3", "D-SF2-4", "D-SF2-7"]
    assert {r["label"] for r in rows} == {LABEL_DEFAULT_ASSUMED}
    assert all("NOT_DECIDED" in r["status"] or "HAS_NOT_DECIDED" in r["status"] for r in rows)


@pytest.mark.parametrize(
    "changes",
    [
        {"case_retention_model": "D"},
        {"phi_posture": "z"},
        {"controlled_access": "open"},
        {"chain_retention_years": 0},
        {"chain_retention_years": True},
        {"chain_retention_years": 2},
    ],
)
def test_invalid_values_are_refused(changes):
    with pytest.raises(SettingsError):
        DEFAULT_SETTINGS.with_changes(**changes)


def test_with_changes_leaves_the_default_alone():
    changed = DEFAULT_SETTINGS.with_changes(case_retention_model="B")
    assert changed.case_retention_model == "B" and DEFAULT_SETTINGS.case_retention_model == "C"
    assert isinstance(changed, GovernanceSettings)


def test_another_retention_model_changes_the_registry():
    """D-SF2-3: the output of the registry depends on the one named constant."""
    by_model = {
        m: {c.name: (c.keep_days, c.enabled) for c in RetentionRegistry(DEFAULT_SETTINGS.with_changes(case_retention_model=m)).classes()} for m in "ABC"
    }
    assert by_model["C"]["real_case_1y"] == (365, False)
    assert by_model["B"]["real_case_1y"] == (365, True)
    assert by_model["A"]["real_case_1y"] == (30, False)
    assert by_model["A"] != by_model["B"] != by_model["C"]


def test_another_chain_retention_changes_the_governance_class():
    days = {y: {p.store_class: p.keep_days for p in all_store_classes(DEFAULT_SETTINGS.with_changes(chain_retention_years=y))}["C4"] for y in (1, 3, 7)}
    assert days == {1: 365, 3: 1095, 7: 2555}


def test_another_phi_posture_changes_the_policy_text():
    """D-SF2-4: option a has wording in SF2; b and c have none, so the text is refused, not invented."""
    assert "DEFAULT_ASSUMED" in policy_markdown(DEFAULT_SETTINGS)
    with pytest.raises(SettingsError):
        policy_markdown(DEFAULT_SETTINGS.with_changes(phi_posture="b"))


def test_non_default_attester_is_not_guessed():
    """D-SF1-5: the spec names no second-attester field, so another option is refused at the point of use."""
    from genoarch_governance_ext import make_attestation

    from tests._helpers import HUMAN, NOW

    other = DEFAULT_SETTINGS.with_changes(who_attests="researcher_and_supervisor")
    with pytest.raises(SettingsError):
        make_attestation(
            HUMAN, "intake", attestation_id="att_synth00009", now=NOW, consent_basis="explicit_consent", jurisdiction="US", ethics_ref=None, settings=other
        )
