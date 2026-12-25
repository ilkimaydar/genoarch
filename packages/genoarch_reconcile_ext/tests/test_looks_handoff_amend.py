"""SB5-15 (looks ledger, D7), SB5-08 (ordering and S08 hand-off, D4), SB5-10 (amendments and A10 ids, D2)."""

import pytest
from _ext_util import certificate, load, s05_input, s05_resources
from genoarch_reconcile import S5bInput, reconcile
from genoarch_reconcile_ext import amendments, defaults, handoff, looks
from pydantic import ValidationError

OFF = defaults.DEFAULT_SETTINGS.model_copy(update={"looks_policy": "off"})


def gate():
    return reconcile(s05_input(), s05_resources(), certificate()).output.gate


def test_ledger_counts_looks_and_warns_from_the_second_run():
    led = looks.new_ledger("CASE-1")
    assert (led.n_looks, led.n_reruns) == (0, 0)
    led = looks.record_run(led, gate(), "run-1")
    assert looks.looks_report(led).warning is None and led.n_looks == 1
    led = looks.record_run(led, gate(), "run-2", new_evidence_kinds=["segregation", "segregation"])
    rep = looks.looks_report(led)
    assert (led.n_looks, led.n_reruns) == (2, 1) and "2 times" in rep.warning and rep.guarantee_scope == "per_run" and rep.alpha_spending == "not_built"
    assert led.runs[1].new_evidence_kinds == ["segregation"]


def test_a_repeated_label_is_refused_and_a_bad_label_is_rejected():
    led = looks.record_run(looks.new_ledger("CASE-1"), gate(), "run-1")
    with pytest.raises(ValueError):
        looks.record_run(led, gate(), "run-1")
    with pytest.raises(ValidationError):
        looks.record_run(led, gate(), "has spaces")


def test_decision_d7_off_policy_records_nothing_and_never_warns():
    led = looks.new_ledger("CASE-1", OFF)
    same = looks.record_run(led, gate(), "run-1")
    assert same == led and looks.looks_report(same, OFF).warning is None and looks.looks_report(same, OFF).default_assumed[0]["label"] == "CALLER_SET"


def test_ledger_is_append_only_the_old_value_is_unchanged():
    a = looks.new_ledger("CASE-1")
    b = looks.record_run(a, gate(), "run-1")
    assert len(a.runs) == 0 and len(b.runs) == 1


def s5b():
    return S5bInput(**load("s5b.input.synthetic.json"))


def test_rank_with_defaults_orders_by_cost_class_then_gain_and_labels_it():
    r = handoff.rank_with_defaults(s5b())
    assert r.default_assumed == [{"label": "DEFAULT_ASSUMED", "decision_id": "SB5-D4", "setting": "ordering", "value": "cost_class_then_gain"}]
    assert [x.id for x in r.output.ranked] == ["C-A", "C-E"]


def test_decision_d4_gain_per_cost_needs_weights_and_changes_the_order_when_given():
    other = defaults.DEFAULT_SETTINGS.model_copy(update={"ordering": "gain_per_cost"})
    inp = s5b()
    assert inp.cost_weights is None
    with pytest.raises(ValueError):
        handoff.rank_with_defaults(inp, other)
    weighted = inp.model_copy(update={"cost_weights": {"C0": 1.0, "C1": 100.0, "C2": 5.0, "C3": 1.0, "C4": 100.0}})
    ranked = handoff.rank_with_defaults(weighted, other)
    assert [x.id for x in ranked.output.ranked] == ["C-E", "C-A"] and ranked.output.ordering == "gain_per_cost"
    assert ranked.default_assumed[0]["label"] == "CALLER_SET"
    assert [x.id for x in handoff.rank_with_defaults(s5b()).output.ranked] == ["C-A", "C-E"]


def test_route_to_s08_builds_a_proposal_and_counts_looks_without_acting():
    result = reconcile(s05_input(), s05_resources(), certificate())
    led = looks.record_run(looks.record_run(looks.new_ledger("CASE-1"), gate(), "run-1"), gate(), "run-2")
    ho = handoff.route_to_s08(result, None, led)
    assert ho.looks_used == 2 and ho.cascade_status == "ANSWERED" and "nothing here submits" in ho.note.lower()
    assert ho.n_routes == 10 and len(ho.plan_digest) >= 16 and ho.reanalysis_requested is False


def test_from_5b_moves_the_gain_into_the_chosen_basis_and_the_other_basis_changes_the_label():
    out = handoff.rank_with_defaults(s5b()).output
    a = amendments.from_5b(out)
    b = amendments.from_5b(out, defaults.DEFAULT_SETTINGS.model_copy(update={"gain_basis": "bayes_bits"}))
    assert {x.gain_basis for x in a if x.gain is not None} == {"s05_bits"}
    assert {x.gain_basis for x in b if x.gain is not None} == {"bayes_bits"}
    assert [x.gain for x in a if x.gain is not None] != [x.gain for x in b if x.gain is not None]


def test_from_s05_moves_the_s05_gain_to_source_value_with_its_unit():
    result = reconcile(s05_input(), s05_resources(), certificate())
    rows = amendments.from_s05(result)
    assert all(r.gain is None or r.gain_basis is not None for r in rows)
    assert all(r.source_value is None or "unit" in r.source_value for r in rows)


def test_gain_and_basis_go_together_and_a_producer_number_never_sits_beside_a_gain():
    with pytest.raises(ValidationError):
        amendments.NextEvidenceExt(kind="segregation", source="S16", target_ranks=[1], detail="d", gain=0.2)
    with pytest.raises(ValidationError):
        amendments.NextEvidenceExt(
            kind="segregation", source="S16", target_ranks=[1], detail="d", gain=0.2, gain_basis="s05_bits", source_value={"name": "x", "value": 1}
        )
    with pytest.raises(ValidationError):
        amendments.NextEvidenceExt(kind="made_up", source="S16", target_ranks=[1], detail="d")


def test_a10_stage_ids_map_the_three_sub_steps_and_amendment_table_lists_changes():
    ids = {p.step: p.stage_id for p in amendments.a10_stage_ids()}
    assert ids == {"5a": "reverse_phenotype", "5b": "next_best_test", "6a": "assay_intake"}
    table = amendments.amendment_table()
    assert table[0]["amendment"] == "kinds" and {r["status"] for r in table} == {"PROPOSED"} and len(table) >= 3
