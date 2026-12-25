"""F3-03 (label pin) and F3-01 (cgr 1.1 proposal): data only, nothing read from a real index or a real record."""

from __future__ import annotations

import pytest
from genoarch_privacy import EMPTY_TABLE, TAU_CHOICES, TAU_DEFAULT, synthetic_label_table
from genoarch_privacy.models import GovProjection
from genoarch_privacy_ext import cgr_proposal, label_pin
from genoarch_privacy_ext._common import UNVERIFIED


def test_the_pin_of_the_synthetic_table_carries_its_hash_and_names_what_is_not_known():
    table = synthetic_label_table()
    pin = label_pin.pin_label_table(table).to_dict()
    assert pin["kind"] == table.kind == "synthetic"
    assert pin["sha256"] == table.sha256
    assert pin["hgnc_release"] == UNVERIFIED
    assert pin["licence_status"] == UNVERIFIED
    assert pin["assumed"] == {"label": "DEFAULT_ASSUMED", "decisions": ["LICENCE-F3-03"]}


def test_a_release_the_caller_states_is_kept_as_given_and_never_guessed():
    table = synthetic_label_table()
    assert label_pin.pin_label_table(table, hgnc_release="SYNTH-RELEASE-1").to_dict()["hgnc_release"] == "SYNTH-RELEASE-1"


def test_another_licence_status_changes_the_pin_output():
    """DEFAULT_ASSUMED LICENCE-F3-03: the status is one named constant, and a different value shows in the output."""
    table = synthetic_label_table()
    assert label_pin.LICENCE_STATUS_DEFAULT == UNVERIFIED
    assert label_pin.pin_label_table(table, licence_status="CHECKED_BY_OWNER").to_dict() != label_pin.pin_label_table(table).to_dict()


def test_verify_finds_a_different_table_and_accepts_the_same_one():
    table = synthetic_label_table()
    pin = label_pin.pin_label_table(table)
    assert label_pin.verify_label_pin(table, pin) == []
    problems = label_pin.verify_label_pin(EMPTY_TABLE, pin)
    assert any(p.startswith("sha256") for p in problems)


def test_guard_counts_are_counts_only():
    counts = label_pin.guard_counts(synthetic_label_table())
    assert set(counts) == {"eponym_heads", "gene_symbols", "ordinary_words"}
    assert all(isinstance(v, int) and v > 0 for v in counts.values())
    assert label_pin.guard_counts(EMPTY_TABLE) == {"eponym_heads": 0, "gene_symbols": 0, "ordinary_words": 0}


def test_the_cgr_delta_adds_one_optional_enum_with_the_recommended_default():
    delta = cgr_proposal.cgr_delta()
    assert (delta["from"], delta["to"]) == ("1.0", "1.1")
    assert delta["add"] == {"reid_tau": {"type": "enum", "values": [0.02, 0.05, 0.1], "default": 0.05}}
    assert delta["status"] == "PROPOSED_NOT_IN_CGR_1_0"
    assert delta["assumed"] == {"label": "DEFAULT_ASSUMED", "decisions": ["D-SF3-2"]}
    assert list(TAU_CHOICES) == delta["add"]["reid_tau"]["values"]


def test_another_default_tau_changes_the_delta(monkeypatch):
    """DEFAULT_ASSUMED D-SF3-2: the default is one named constant; a different value shows in the proposal."""
    monkeypatch.setattr(cgr_proposal, "TAU_DEFAULT", 0.1)
    assert cgr_proposal.cgr_delta()["add"]["reid_tau"]["default"] == 0.1
    assert TAU_DEFAULT == 0.05


def test_the_reader_row_lists_only_fields_the_projection_has():
    row = cgr_proposal.reader_row()
    assert row["stage"] == "F3"
    assert row["proposed_addition"] == "reid_tau"
    assert set(row["reads"]) <= set(GovProjection.model_fields)
    assert row["status"] == "PROPOSED_NOT_IN_CGR_1_0"


def test_the_two_projections_are_compared_field_by_field():
    result = cgr_proposal.projection_conflicts()
    assert set(result) == {"common", "only_in_privacy_projection", "only_in_gov_stage_view"}
    sets = [set(v) for v in result.values()]
    assert sets[0].isdisjoint(sets[1]) and sets[0].isdisjoint(sets[2]) and sets[1].isdisjoint(sets[2])
    assert "reid_tau" in result["only_in_privacy_projection"]
    assert set(result["common"]) | set(result["only_in_privacy_projection"]) == set(GovProjection.model_fields)
    assert "governance_hash" in result["common"]


@pytest.mark.parametrize("name", ["reader_row", "cgr_delta"])
def test_the_proposal_never_claims_the_field_exists_in_the_current_schema(name):
    assert getattr(cgr_proposal, name)()["status"] == "PROPOSED_NOT_IN_CGR_1_0"
