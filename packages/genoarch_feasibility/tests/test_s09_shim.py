"""The S09 integration shim: unknown upstream keys are kept for the digest, the digest binds the object as written, and the six rows are checked."""

from __future__ import annotations

import copy

import pytest
from genoarch_feasibility import S09Block, S09ShapeError, digest_of_raw, row_states
from genoarch_feasibility.s09_shim import S09Modalities
from pydantic import ValidationError

from . import builders as B


def raw_block():
    return B.make_s09("RUN-SYNTH-001", {"LoF"}, {"residual_protein_or_premature_stop": True})


def test_the_digest_of_the_parsed_object_equals_the_digest_of_the_raw_object():
    raw = raw_block()
    assert S09Block.model_validate(raw).digest() == digest_of_raw(raw) == raw["sha256"]


def test_unknown_upstream_keys_are_kept_so_they_stay_inside_the_digest():
    raw = raw_block()
    raw["panels"] = {"tractability": {"state": "NOT_ASSESSABLE"}}
    raw["modalities"]["extra_note"] = "kept"
    raw["sha256"] = digest_of_raw(raw)
    parsed = S09Block.model_validate(raw)
    assert parsed.digest() == raw["sha256"]
    changed = copy.deepcopy(raw)
    changed["panels"]["tractability"]["state"] = "PRESENT"
    assert S09Block.model_validate(changed).digest() != raw["sha256"]


def test_a_changed_state_changes_the_digest():
    raw = raw_block()
    moved = copy.deepcopy(raw)
    moved["modalities"]["blocked"].remove("total_reduction")
    moved["modalities"]["supported"].append("total_reduction")
    assert S09Block.model_validate(moved).digest() != raw["sha256"]


def test_key_order_and_integral_floats_do_not_change_the_digest():
    raw = raw_block()
    shuffled = dict(reversed(list(raw.items())))
    assert S09Block.model_validate(shuffled).digest() == raw["sha256"]
    with_float = copy.deepcopy(raw)
    with_float["mechanism"]["tier"] = 2.0
    assert digest_of_raw(with_float) == digest_of_raw(raw)


def test_row_states_maps_each_row_once_and_keeps_unmet_lists():
    states = row_states(S09Block.model_validate(raw_block()).modalities)
    assert list(states) and set(states) == set(B.MODALITIES)
    assert states["augment_or_replace"][0] == "conditional" and states["augment_or_replace"][1] == ["delivery_feasible", "coding_sequence_fits_vector"]
    assert states["total_reduction"] == ("blocked", [])


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "unknown_row"])
def test_row_states_refuses_a_table_that_does_not_name_the_six_rows_once(mutation):
    raw = raw_block()
    if mutation == "missing":
        raw["modalities"]["blocked"].remove("total_reduction")
    elif mutation == "duplicate":
        raw["modalities"]["blocked"].append("augment_or_replace")
    if mutation == "unknown_row":
        raw["modalities"]["blocked"].append("a_seventh_row")
        with pytest.raises(ValidationError):
            S09Block.model_validate(raw)
        return
    with pytest.raises(S09ShapeError):
        row_states(S09Block.model_validate(raw).modalities)


def test_an_s09_abstention_needs_a_code_and_a_closed_decision():
    with pytest.raises(ValidationError):
        S09Block.model_validate({"run_id": "R", "decision": "abstain", "sha256": "0" * 64})
    with pytest.raises(ValidationError):
        S09Block.model_validate({"run_id": "R", "decision": "go", "sha256": "0" * 64})


def test_the_modalities_model_accepts_the_five_lists_only_by_closed_names():
    assert S09Modalities.model_validate({"supported": ["augment_or_replace"]}).supported == ["augment_or_replace"]
    with pytest.raises(ValidationError):
        S09Modalities.model_validate({"supported": ["total_cure"]})
