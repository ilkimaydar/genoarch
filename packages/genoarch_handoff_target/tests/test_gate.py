"""S09 to S11, S14 and S21 (IFC03 rows 19 to 22, 32 to 35, 91 to 94 of S09 gating): gates, shims and the chain order.

These tests use real S09 outputs (the golden file of the S09 package, copied under a SYNTHETIC wrapper), not hand-written look-alikes.
"""

from __future__ import annotations

import genoarch_compounds.models as c11
import pytest
from genoarch_handoff_target import HandoffRefused
from genoarch_handoff_target.gate import UNDECLARED_EDGES, chain_inputs, s11_gate, s11_input, s11_target, s14_subject, s21_decision

from .helpers import s09_mondo, s09_outputs


def test_a_proceeding_s09_output_passes_the_gate_and_makes_an_s11_target():
    out = s09_mondo(0)
    assert s11_gate(out) is None
    target = s11_target(out)
    assert target.gene.symbol == "GENE_C"
    assert target.disease.id == "MONDO:0000000"
    assert target.target_assessment.direction == "increase"
    assert target.target_assessment.handoff.s11.mode == "direction_conditioned"
    assert target.target_assessment.modalities.blocked == out["modalities"]["blocked"]


def test_an_abstaining_s09_output_stops_s11_and_not_s14():
    out = s09_outputs()[2]
    refusal = s11_gate(out)
    assert refusal is not None and refusal.code == "HO_UPSTREAM_ABSTAINED"
    with pytest.raises(HandoffRefused) as caught:
        s11_target(out)
    assert caught.value.refusal.code == "HO_UPSTREAM_ABSTAINED"
    subject = s14_subject(out)
    assert subject.kind == "target" and subject.direction == "undetermined"
    assert subject.modality_rows in (None, [])


def test_the_real_s09_object_is_accepted_by_the_s11_view_since_the_ver16_08_fix():
    """VER16-08 (patch applied by INT09): the S11 view ignores the S09 keys it does not read, so the real object validates as it is.

    IMP52 was built before that fix and pinned the refusal (the adapter projected the shared keys); INT10 turned the pin into this check
    (test-only change, row in INT10_conflicts.tsv). The projection in `gate.py` stays and is harmless: it yields the same view."""
    out = s09_mondo(0)
    view = c11.S09Output.model_validate(out)
    assert view.direction == out["direction"] == "increase" and view.decision == out["decision"] != "abstain"
    assert c11.S09Output.model_config["extra"] == "ignore"


def test_a_synthetic_disease_prefix_is_refused_with_the_domain_code():
    with pytest.raises(HandoffRefused) as caught:
        s11_target(s09_outputs()[0])
    assert caught.value.refusal.code == "HO_DISEASE_OUT_OF_DOMAIN"
    assert caught.value.refusal.stage_code == "INPUT_OUT_OF_DOMAIN"


def test_s11_input_collects_the_refusals_beside_the_runnable_targets():
    outputs = [s09_mondo(0), s09_outputs()[2]]
    built, refusals = s11_input("SYN-001", "2026-12-25", 0.1, outputs)
    assert built is not None and len(built.targets) == 1
    assert [(symbol, refusal.code) for symbol, refusal in refusals] == [("SYNTH:GENE_A", "HO_UPSTREAM_ABSTAINED")]
    none_built, all_refused = s11_input("SYN-001", "2026-12-25", 0.1, [s09_outputs()[2]])
    assert none_built is None and len(all_refused) == 1


def test_the_flat_decision_for_s21_is_read_from_the_nested_s09_object():
    flat = s21_decision(s09_outputs()[3])
    assert flat.decision == "abstain"
    assert flat.mechanism_set == ["LoF", "GoF"]


def test_the_chain_names_the_three_undeclared_edges_and_marks_s11_skipped():
    assert UNDECLARED_EDGES == (("S09", "S14"), ("S09", "S15"), ("S11", "S15"))
    chain = chain_inputs(s09_outputs()[2])
    assert chain.s11_skipped is not None and chain.s11_skipped.code == "HO_UPSTREAM_ABSTAINED"
    assert chain.undeclared_edges == UNDECLARED_EDGES
    assert chain_inputs(s09_mondo(0)).s11_skipped is None


def test_each_of_the_four_gate_conditions_stops_s11_on_its_own():
    """Review VER18: an undetermined direction must stop S11 even when the decision is not `abstain` and the S11 hand-off mode is set."""
    import copy

    base = s09_mondo(0)
    assert s11_gate(base) is None and base["decision"] != "abstain" and base["handoff"]["s11"]["mode"] not in (None, "none")
    for field, value in (("direction", "undetermined"), ("direction", None), ("decision", "abstain")):
        out = copy.deepcopy(base)
        out[field] = value
        refusal = s11_gate(out)
        assert refusal is not None and refusal.code == "HO_UPSTREAM_ABSTAINED", (field, value)
    for mode in (None, "none"):
        out = copy.deepcopy(base)
        out["handoff"]["s11"]["mode"] = mode
        assert s11_gate(out) is not None, mode
