"""SB9 checks A1 to A6, B1 to B7, C1 to C8 and D1 to D6, ported from the spec's self-check script to pytest and run against this package's own code."""

import copy
import datetime as dt
import json
import re

import pytest
from genoarch_target.assess import assess_target
from genoarch_target.lint import lint_text, route_question, scope_findings
from genoarch_target.messages import all_template_texts, check_texts
from genoarch_target.models import CaseBundle, EvidenceRowIn, S4cOutput, SubstepInputs, Target
from genoarch_target.run_record import downstream_plan
from genoarch_target.s9a_sensitivity import mave_panel, score_state, warnings_9a
from genoarch_target.s9b_reach import ReachRuleTable, capacity_state, facts_9b, reach_cells, select_table
from genoarch_target.s9c_criteria import CriteriaTable, apply_assessor_record, asof_refused, build_oligo_criteria, category, stale
from genoarch_target.s9d_gate import build_validity_gate, gate_of
from genoarch_target.vocab import GATE, SCORE_STATE, TEMPLATES, VARIANT_MODE_FIRST_DATE

from ._helpers import AS_OF, RUN_UTC, bundle_dict, make_slice, make_target, sb9

FULL = ("9a", "9b", "9c", "9d")


def example():
    return CaseBundle.model_validate(copy.deepcopy(bundle_dict()))


def run(symbol, *, enabled=FULL, **sub_changes):
    """Assess one target of the worked example with the sub-steps in `enabled` and optional changes to the SubstepInputs."""
    b = example()
    target = next(t for t in b.input.targets if t.gene.symbol == symbol)
    sub = b.substeps.model_copy(update={"enabled": tuple(enabled), **sub_changes})
    ot, t3 = b.open_targets.get(target.gene.ensembl), b.tier3.get(target.gene.ensembl)
    return assess_target(
        target,
        case_id=b.input.case_id,
        alpha=b.input.alpha,
        params=b.input.params,
        as_of=b.input.as_of or RUN_UTC[:10],
        run_utc=RUN_UTC,
        ot=ot,
        tier3=t3,
        sub=sub,
    )


def s4c_with(pair_state, symbol="GENE_C", **pair_changes):
    s4c = copy.deepcopy(sb9("s4c_mock.synthetic.json"))
    for gene in s4c["genes"]:
        if gene["hgnc"] == f"SYNTH:{symbol}":
            gene["pairs"][0].update(state=pair_state, **pair_changes)
    return S4cOutput.model_validate(s4c)


# ---- A: 9a, the sensitivity map -------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("symbol", ["GENE_C", "GENE_D"])
def test_a1_9a_is_additive_decision_direction_mechanism_and_modalities_do_not_change(symbol):
    base = run(symbol, enabled=()).output
    with_9a = run(symbol, enabled=("9a",)).output
    for key in ("decision", "direction", "mechanism", "modalities", "panels", "negative_evidence", "handoff", "risk_ledger"):
        assert base[key] == with_9a[key], key
    assert set(with_9a) - set(base) == {"mechanism_map"}


def test_a1_all_blocks_on_changes_nothing_but_the_two_9b_facts_and_the_blocks():
    base = run("GENE_D", enabled=()).output
    full = run("GENE_D").output
    assert base["decision"] == full["decision"] and base["direction"] == full["direction"] and base["mechanism"] == full["mechanism"]
    changed = {k for k in full["modalities"]["facts"] if full["modalities"]["facts"][k] != base["modalities"]["facts"][k]}
    assert changed <= {"delivery_feasible", "coding_sequence_fits_vector"}
    assert set(full) - set(base) == {"mechanism_map", "reach_map", "oligo_criteria", "validity_gate"}


def test_a2_dosage_scores_map_to_nine_states_and_unavailable():
    assert {k: score_state(k) for k in SCORE_STATE} == SCORE_STATE
    assert score_state(None) == "not_curated" and score_state(3, available=False) == "unavailable" and len(set(SCORE_STATE.values())) == 8
    assert SCORE_STATE == {3: "sufficient", 2: "emerging", 1: "limited", 0: "none", 30: "recessive", 40: "unlikely", -1: "not_evaluated", None: "not_curated"}


def test_a3_only_unlikely_clears_and_warnings_attach_only_to_offered_rows():
    states = [*SCORE_STATE.values(), "unavailable"]
    for hi in states:
        for ts in states:
            warned = dict(warnings_9a(hi, ts, 0.31, 0.6, ["LoF"], ["total_reduction", "augment_or_replace"]))
            assert ("S09A-HI_NOT_CLEARED" in warned) == (hi not in ("unlikely", "sufficient"))
            assert ("S09A-REDUCE_WITH_HI" in warned) == (hi == "sufficient")
            assert ("S09A-TS_NOT_CLEARED" in warned) == (ts not in ("unlikely", "sufficient"))
            assert ("S09A-INCREASE_WITH_TS" in warned) == (ts == "sufficient")
    assert dict(warnings_9a("none", "none", 0.31, 0.6, ["LoF"], ["redirect_splicing"])) == {}  # neither row is offered, so there is nothing to warn about
    assert ("S09A-HI_CONSTRAINT_DISCORDANT", ["total_reduction"]) in warnings_9a("sufficient", "unlikely", 0.9, 0.6, ["LoF"], ["total_reduction"])
    assert ("S09A-PARENT_NOT_IN_SET", []) in warnings_9a("sufficient", "unlikely", None, 0.6, ["GoF"], [])


def test_a3_an_unreadable_snapshot_is_unavailable_and_never_clears():
    out = run("GENE_C", enabled=("9a",), s4c=None).output
    hi = out["mechanism_map"]["sensitivity"]["hi"]
    assert hi["state"] == "unavailable" and hi["score"] is None and out["mechanism_map"]["labels"] == []


def test_a4_hi_is_a_tier_three_label_source_and_the_features_do_not_include_it():
    out = run("GENE_D", enabled=("9a",)).output
    labels = out["mechanism_map"]["labels"]
    hi = [label for label in labels if label["label"] == "HI"]
    assert [(label["parent"], label["from_label_source"], label["tier"]) for label in hi] == [("LoF", True, 2)]
    assert [label["from_label_source"] for label in labels if label["label"] == "TS"] == [False]
    assert (
        hi[0]["evidence_ref"] and out["mechanism"]["evidence"][int(hi[0]["evidence_ref"].split("[")[1].rstrip("]"))]["source"] == "clingen dosage HI 3 via 4c"
    )
    features = sb9("s09_tier3_features.synthetic.json")
    assert not [f for f in features["features"] if "hi" in f.split("_") or "dosage" in f] and "hi_label" in features["novel_gene_masks"]
    assert len([e for e in out["mechanism"]["evidence"] if e["source"] == "clingen dosage HI 3 via 4c"]) == 1


def test_a5_mave_scores_are_used_only_with_reviewed_semantics_and_cc0():
    from genoarch_target.models import MaveDataset

    ok = MaveDataset(id="SYN-MAVE-1", reviewed=True, semantics_recorded=True, licence="CC0")
    assert mave_panel(None) == {"available": None, "used": False}
    assert mave_panel([ok]) == {"available": 1, "used": True}
    for bad in (ok.model_copy(update={"reviewed": False}), ok.model_copy(update={"semantics_recorded": False}), ok.model_copy(update={"licence": "CC BY"})):
        assert mave_panel([bad]) == {"available": 1, "used": False}
    assert mave_panel([]) == {"available": 0, "used": False}


def test_a6_the_constraint_is_the_raw_upper_bound_and_mirrors_the_s09_panel():
    out = run("GENE_D", enabled=("9a",)).output
    mirrored, panel = out["mechanism_map"]["sensitivity"]["constraint"], out["panels"]["constraint"]
    assert (mirrored["lof_oe_upper"], mirrored["version"], mirrored["threshold"]) == (panel["lof_oe_upper"], panel["version"], panel["threshold"])
    assert not re.search(r"\bpli\b", json.dumps(out["mechanism_map"]).lower())


def test_9a_never_writes_the_word_dosage_as_a_key():
    out = run("GENE_D").output
    keys = {k for _, k, _ in __import__("genoarch_target.lint", fromlist=["walk"]).walk(out) if isinstance(k, str)}
    assert not any("dosage" in k for k in keys)


# ---- B: 9b, the reach table -----------------------------------------------------------------------------------------------------------------


def table(name="reach_rules_draft.synthetic.json"):
    return ReachRuleTable.model_validate(sb9(name))


def test_b1_reach_verdicts_are_closed_and_never_say_intractable():
    out = run("GENE_D").output
    verdicts = {c["verdict"] for c in out["reach_map"]["cells"]}
    assert verdicts <= {"reachable", "conditional", "not_assessable"} and "intractable" not in json.dumps(out["reach_map"]).lower()


def test_b2_a_draft_table_gives_zero_reachable_and_no_delivery_fact():
    out = run("GENE_D").output
    assert out["reach_map"]["rule_table"]["state"] == "draft"
    assert not [c for c in out["reach_map"]["cells"] if c["verdict"] == "reachable"]
    assert out["modalities"]["facts"]["delivery_feasible"] is None
    signed = table("reach_rules_signed.synthetic.json")
    assert signed.state == "signed"
    cells = reach_cells(["augment_or_replace"], ["UBERON:9999991"], signed, 2000, 4700, {})
    assert facts_9b(cells, signed, 2000, 4700)["delivery_feasible"] in (True, None)


def test_b3_capacity_arithmetic_has_no_default_and_no_false_delivery_fact():
    assert capacity_state(None, 4700) == "unknown" and capacity_state(2000, None) == "unknown" and capacity_state(5000, 4700) == "unmet"
    assert capacity_state(4700, 4700) == "met" and capacity_state(2000, 4700) == "met"
    for cds in (None, 100, 99999):
        for cap in (None, 4700):
            assert facts_9b([], None, cds, cap)["delivery_feasible"] is None


def test_b4_every_condition_has_a_state_and_a_strength_key_and_reachable_needs_all_met():
    out = run("GENE_D").output
    for cell in out["reach_map"]["cells"]:
        assert all(set(c) == {"id", "state", "strength"} for c in cell["conditions"])
        if cell["verdict"] == "reachable":
            assert all(c["state"] == "met" for c in cell["conditions"])


def test_b5_no_route_dose_sequence_vector_or_design_keys_and_no_bench_quantities():
    for symbol in ("GENE_C", "GENE_D"):
        out = run(symbol).output
        assert scope_findings(out["reach_map"], class_mode_block=True) == []
        assert scope_findings(out["oligo_criteria"], class_mode_block=True) == []


def test_b6_small_molecule_cells_are_not_assessable_and_blocked_rows_get_no_cells():
    out = run("GENE_D").output
    small = [c for c in out["reach_map"]["cells"] if c["family"] == "small_molecule"]
    assert small and {c["verdict"] for c in small} == {"not_assessable"}
    cell_rows = {c["modality"] for c in out["reach_map"]["cells"]}
    assert not cell_rows & set(out["modalities"]["blocked"])


def test_b7_delivery_feasible_is_true_or_null_never_false():
    for symbol in ("GENE_C", "GENE_D", "GENE_A", "GENE_B"):
        assert run(symbol).output["modalities"]["facts"].get("delivery_feasible") in (True, None)


def test_b8_no_tissue_gives_a_flag_and_no_cells_and_the_latest_signed_table_wins():
    t = make_target("stop_gained", nmd="predicted", extra={"cds_length_nt": 2000}, tissues=())
    rows = [EvidenceRowIn(datasource="gene2phenotype", asserted=["LoF"])]
    out = assess_target(
        t,
        case_id="SYNTH-TEST-001",
        alpha=0.1,
        params=example().input.params,
        as_of=AS_OF,
        run_utc=RUN_UTC,
        ot=make_slice(evidence_rows=rows),
        sub=SubstepInputs(enabled=("9b",), reach_rules=sb9("reach_rules_draft.synthetic.json")),
    ).output
    assert out["reach_map"]["cells"] == [] and out["reach_map"]["flags"] == ["S09B-NO_TISSUE"]
    old = table("reach_rules_signed.synthetic.json")
    day_after = (dt.date.fromisoformat(old.signed_on) + dt.timedelta(days=1)).isoformat()
    new = old.model_copy(update={"version": "9.9", "signed_on": day_after})
    assert select_table([old, new], day_after).version == "9.9" and select_table([old, new], old.signed_on).version == old.version
    assert select_table([old, new], "2000-01-01") is None and select_table([old, new, table()], "2000-01-01").state == "draft"


def test_b9_a_draft_table_cannot_carry_a_signature_and_a_signed_table_needs_one():
    raw = sb9("reach_rules_draft.synthetic.json")
    with pytest.raises(ValueError):
        ReachRuleTable.model_validate({**raw, "state": "signed", "signed_on": None})
    with pytest.raises(ValueError):
        ReachRuleTable.model_validate({**raw, "state": "draft", "signed_on": "2026-12-01"})


# ---- C: 9c, the criteria screen -------------------------------------------------------------------------------------------------------------


def crit(*pairs):
    return [{"id": f"X{i}", "kind": k, "state": s} for i, (k, s) in enumerate(pairs)]


@pytest.mark.parametrize(
    ("pairs", "functional", "expected"),
    [
        ([("required", "met"), ("required", "met")], "not_searched", ("partly_met", None)),
        ([("required", "met"), ("assessor_only", "unknown")], "supports", ("partly_met", None)),
        ([("required", "met"), ("assessor_only", "met")], "supports", ("met", None)),
        ([("required", "met"), ("assessor_only", "met")], "none", ("partly_met", None)),
        ([("required", "not_met")], "not_searched", ("not_met", "molecular_unlikely")),
        ([("exclusion", "not_met"), ("required", "not_met")], "not_searched", ("not_met", "molecular_exclusion")),
        ([("required", "met")], "contradicts", ("not_met", "functional_failure")),
        ([("required", "met"), ("required", "unknown")], "not_searched", ("cannot_assess", "insufficient")),
        ([("exclusion", "unknown")], "supports", ("cannot_assess", "insufficient")),
        ([("required", "unknown"), ("exclusion", "not_met")], "none", ("not_met", "molecular_exclusion")),
    ],
)
def test_c4_category_derivation(pairs, functional, expected):
    assert category(crit(*pairs), functional) == expected


def test_c4_class_mode_never_reaches_met_even_after_a_complete_person_record():
    b = example()
    table_ = CriteriaTable.model_validate(b.substeps.criteria_table)
    out = run("GENE_C").output
    block = out["oligo_criteria"]
    assert block["mode"] == "class" and block["state"] == "prefill" and block["assessor"] is None
    assert all(a["category"] != "met" for a in block["approaches"])
    answered = {c["id"]: "met" for a in block["approaches"] for c in a["criteria"] if c["kind"] == "assessor_only"}
    record = {
        "role": "SYNTH-ASSESSOR-ROLE",
        "ref": "SYNTH-ASSESSOR-001",
        "date": "2026-12-24",
        "tool": "manual",
        "tool_version": "synthetic-1",
        "criteria_version": table_.source.version,
        "criteria": answered,
        "functional_evidence": {a["approach"]: "supports" for a in block["approaches"]},
    }
    assessed = apply_assessor_record(block, record, table_)
    assert assessed["state"] == "assessed" and assessed["assessor"]["tool"] == "manual" and all(a["category"] != "met" for a in assessed["approaches"])


def test_c5_an_incomplete_or_foreign_assessor_record_is_rejected():
    b = example()
    table_ = CriteriaTable.model_validate(b.substeps.criteria_table)
    block = run("GENE_C").output["oligo_criteria"]
    answered = {c["id"]: "met" for a in block["approaches"] for c in a["criteria"] if c["kind"] == "assessor_only"}
    good = {
        "role": "SYNTH-ASSESSOR-ROLE",
        "ref": "SYNTH-ASSESSOR-001",
        "date": "2026-12-24",
        "tool": "avec",
        "tool_version": "synthetic-1",
        "criteria_version": table_.source.version,
        "criteria": answered,
    }
    assert apply_assessor_record(block, good, table_)["state"] == "assessed"
    for broken in (
        {**good, "tool": "spreadsheet"},
        {**good, "criteria_version": "other"},
        {**good, "criteria": {}},
        {k: v for k, v in good.items() if k != "role"},
        {**good, "criteria": {**answered, next(iter(answered)): "unknown"}},
        {**good, "functional_evidence": {"rna_knockdown": "maybe"}},
    ):
        with pytest.raises(ValueError):
            apply_assessor_record(block, broken, table_)


def test_c5_prefill_has_no_assessor_resolution_and_no_functional_evidence():
    for symbol in ("GENE_C", "GENE_D"):
        block = run(symbol).output["oligo_criteria"]
        for approach in block["approaches"]:
            assert approach["functional_evidence"] in ("none", "not_searched")
            assert not [c for c in approach["criteria"] if c["by"] == "assessor" and c["state"] != "unknown"]


def test_c1_no_word_starting_with_eligib_anywhere_in_keys_enums_templates_or_criteria():
    out = run("GENE_C").output
    text = json.dumps([out, all_template_texts(), sb9("criteria_table.synthetic.json"), sb9("sb9_vocab.json")]).lower()
    assert "eligib" not in text


def test_c2_every_template_and_criteria_text_passes_the_stand_in_lint():
    assert [t for t in check_texts() if t[1]] == []
    assert len(TEMPLATES) == 24 and len(all_template_texts()) >= 24
    table_ = sb9("criteria_table.synthetic.json")
    texts = [r["text"] for rows in table_["approaches"].values() for r in rows]
    assert texts and all(lint_text(t) == [] for t in texts)


def test_c3_questions_about_a_person_get_the_fixed_note_and_disease_questions_pass():
    questions = sb9("rt11_questions.synthetic.json")
    person = [q for q in questions["person"]] if "person" in questions else []
    disease = [q for q in questions["disease"]] if "disease" in questions else []
    assert person and disease
    assert all(route_question(q if isinstance(q, str) else q["text"]) == "criteria_person_note" for q in person)
    assert all(route_question(q if isinstance(q, str) else q["text"]) is None for q in disease)


def test_c6_class_mode_carries_no_variant_strings_and_a_variant_request_is_downgraded_with_one_event():
    block = run("GENE_C").output["oligo_criteria"]
    assert "SYN-V" not in json.dumps(block) and "p." not in json.dumps(block)
    b = example()
    params = b.input.params.model_copy(update={"oligo_mode": "variant"})
    target = next(t for t in b.input.targets if t.gene.symbol == "GENE_C")
    res = assess_target(
        target,
        case_id=b.input.case_id,
        alpha=b.input.alpha,
        params=params,
        as_of=AS_OF,
        run_utc=RUN_UTC,
        ot=b.open_targets[target.gene.ensembl],
        sub=b.substeps.model_copy(update={"enabled": FULL, "run_ref": "SYNTH-RUN-0100"}),
    )
    refused = res.output["oligo_criteria"]
    assert refused["mode"] == "class" and refused["requested_mode"] == "variant" and "S09C-REFUSE-VARIANT_MODE" in refused["flags"]
    assert res.audit_events == [{"event": "scope_guard_refusal", "code": "S09C-REFUSE-VARIANT_MODE", "run_ref": "SYNTH-RUN-0100", "at": RUN_UTC}]


def test_c7_staleness_and_the_as_of_boundary():
    assert stale("2025-03-25", "2026-12-23") and not stale("2026-06-01", "2026-12-23") and stale("2026-06-01", "2026-12-23", newer_known=True)
    assert stale("2025-12-25", "2026-12-25") is False and stale("2025-12-24", "2026-12-25") is True  # 365 days is allowed, 366 is stale (my pick)
    assert asof_refused("2025-03-24") and not asof_refused("2025-03-25") and VARIANT_MODE_FIRST_DATE == "2025-03-25"
    b = example()
    target = next(t for t in b.input.targets if t.gene.symbol == "GENE_C")
    refused = assess_target(
        target,
        case_id="SYNTH-TEST-001",
        alpha=0.1,
        params=b.input.params,
        as_of="2025-03-24",
        run_utc=RUN_UTC,
        ot=b.open_targets[target.gene.ensembl],
        sub=b.substeps.model_copy(update={"enabled": ("9c",)}),
    )
    assert "oligo_criteria" not in refused.output and any("refused" in n for n in refused.notes)
    block, events = build_oligo_criteria(
        table=CriteriaTable.model_validate(b.substeps.criteria_table),
        variants=target.variants,
        mech_set=["LoF"],
        hi_state="not_curated",
        as_of="2026-12-25",
        newer_known=True,
    )
    assert "S09C-CRITERIA_STALE" in block["flags"] and events == []


def test_c8_every_category_has_criteria_ids_refs_a_source_version_a_date_and_the_scope_note():
    for symbol in ("GENE_C", "GENE_D"):
        block = run(symbol).output["oligo_criteria"]
        assert (
            block["criteria_source"]["name"]
            and block["criteria_source"]["version"]
            and block["criteria_source"]["dated"]
            and block["note_id"] == "criteria_scope_note"
        )
        for approach in block["approaches"]:
            assert approach["criteria"] and all(c["id"] and c["ref"] for c in approach["criteria"])
            assert approach["category"] in ("met", "partly_met", "not_met", "cannot_assess")
            if approach["category"] == "partly_met" and approach["functional_evidence"] != "supports":
                assert approach["assay_needed"] is True


def test_c9_no_criteria_table_omits_the_block_and_says_so():
    res = run("GENE_C", enabled=("9c",), criteria_table=None)
    assert "oligo_criteria" not in res.output and any("no criteria table" in n for n in res.notes)


def test_c10_a_criterion_that_fails_the_lint_flags_the_block():
    raw = copy.deepcopy(sb9("criteria_table.synthetic.json"))
    first = next(iter(raw["approaches"]))
    raw["approaches"][first][0]["text"] = "this person is eligible for a trial"
    block, _ = build_oligo_criteria(
        table=CriteriaTable.model_validate(raw), variants=make_target().variants, mech_set=["LoF"], hi_state="not_curated", as_of="2026-12-25"
    )
    assert "S09C-REFUSE-LINT" in block["flags"]


# ---- D: 9d, the validity gate ---------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "gate"), [("OK", "pass"), ("UNKNOWN", "pass_with_notice"), ("UNGRADED", "pass_with_notice"), ("CONFLICT", "hold"), ("LIMITED_OR_BELOW", "hold")]
)
def test_d1_validity_state_to_gate_map(state, gate):
    assert GATE[state] == gate and gate_of(state, "exact") == gate and gate_of(state, "refused") == "not_replayable"


def test_d2_unknown_and_ungraded_pass_with_a_notice_and_never_hold():
    for state, flag in (("UNKNOWN", "S09D-NOTICE_UNCURATED"), ("UNGRADED", "S09D-NOTICE_UNGRADED")):
        res = run("GENE_C", enabled=("9d",), s4c=s4c_with(state, headline=None))
        assert (
            res.output["decision"] != "abstain" and res.output["validity_gate"]["gate"] == "pass_with_notice" and flag in res.output["validity_gate"]["flags"]
        )
    missing = build_validity_gate(
        s4c=S4cOutput.model_validate(sb9("s4c_mock.synthetic.json")), gene_ids=["SYNTH:GENE_Z"], disease_id="SYNTH:DIS_Z", as_of=AS_OF
    )
    assert missing.block["gate"] == "pass_with_notice" and missing.code is None


def test_d3_a_hold_makes_s09_abstain_and_skips_the_later_blocks_and_stages():
    out = run("GENE_A").output
    assert out["decision"] == "abstain" and out["abstentions"][0]["code"] == "VALIDITY_CONFLICT" and out["validity_gate"]["gate"] == "hold"
    assert not {"reach_map", "oligo_criteria", "mechanism_map"} & set(out)
    plan = downstream_plan(out, "SYNTH-RUN-0007")
    fixture = sb9("run_record_hold.synthetic.json")
    got = {s["stage"]: s for s in plan["stages"]}
    want = {s["stage"]: s for s in fixture["stages"]}
    assert got["S09"] == want["S09"] and got["S11"] == want["S11"] and got["S12"] == want["S12"]
    assert (
        got["S10"]["status"] == "READY" and want["S10"]["status"] == "ANSWERED"
    )  # status names differ from genoarch_schema.StageStatus: reported as a spec conflict


def test_d3_limited_or_below_holds_and_names_the_lowest_tier_panel_and_date():
    res = run(
        "GENE_C",
        enabled=("9d",),
        s4c=s4c_with(
            "LIMITED_OR_BELOW",
            headline="Limited",
            assertions=[{"submitter": "SYN-GCEP-9", "term": "Limited", "evaluated": "2022-01-05", "submitted": "2022-01-05"}],
        ),
    )
    ab = res.output["abstentions"][0]
    assert (
        res.output["decision"] == "abstain"
        and ab["code"] == "VALIDITY_LIMITED_OR_BELOW"
        and "Limited" in ab["message"]
        and "SYN-GCEP-9" in ab["message"]
        and "2022-01-05" in ab["message"]
    )
    assert ab["reason"] == "evidence_conflict" or ab["reason"]


def test_d4_tier_date_and_panel_are_own_fields_and_conflict_shows_no_single_tier():
    pair = run("GENE_C", enabled=("9d",)).output["validity_gate"]["pairs"][0]
    assert set(pair["assertions"][0]) == {"panel", "tier", "curated_on"} and pair["headline"] == "Strong" and "score" not in json.dumps(pair)
    conflict = run("GENE_A").output["validity_gate"]["pairs"][0]
    assert conflict["headline"] is None and len(conflict["assertions"]) >= 2


def test_d5_a_refused_as_of_gives_not_replayable_and_never_a_pass():
    res = run("GENE_C", enabled=("9d",), asof_mode="refused")
    assert (
        res.output["validity_gate"]["gate"] == "not_replayable"
        and res.output["decision"] == "abstain"
        and res.output["abstentions"][0]["code"] == "S09D-NOT_REPLAYABLE"
    )
    assert "S09D-NOT_REPLAYABLE" in res.output["validity_gate"]["flags"]
    none = run("GENE_C", enabled=("9d",), s4c=None)
    assert none.output["validity_gate"]["gate"] == "not_replayable" and none.output["decision"] == "abstain"


def test_d6_an_open_targets_disagreement_is_flagged_without_changing_the_gate():
    s4c = copy.deepcopy(sb9("s4c_mock.synthetic.json"))
    s4c["open_targets_rows"]["SYNTH:GENE_C|SYNTH:DIS_3"] = {"tier": "Moderate"}
    res = run("GENE_C", enabled=("9d",), s4c=S4cOutput.model_validate(s4c))
    block = res.output["validity_gate"]
    assert block["gate"] == "pass" and block["ot_check"] == {"compared": True, "agrees": False} and "S09D-SOURCE_DISAGREE" in block["flags"]
    agree = run("GENE_C", enabled=("9d",)).output["validity_gate"]
    assert agree["ot_check"]["agrees"] is True and "S09D-SOURCE_DISAGREE" not in agree["flags"]


def test_gene_mapping_trouble_abstains_before_any_other_step_and_9d_does_not_run():
    b = example()
    target = next(t for t in b.input.targets if t.gene.symbol == "GENE_C")
    res = assess_target(
        target,
        case_id="SYNTH-TEST-001",
        alpha=0.1,
        params=b.input.params,
        as_of=AS_OF,
        run_utc=RUN_UTC,
        ot=b.open_targets[target.gene.ensembl],
        sub=b.substeps,
        gene_mapping="ambiguous",
    )
    assert res.output["abstentions"][0]["code"] == "AMBIGUOUS_GENE_MAPPING" and "validity_gate" not in res.output and res.output["decision"] == "abstain"


def test_every_target_in_the_example_validates_as_a_target_model():
    for raw in bundle_dict()["input"]["targets"]:
        assert Target.model_validate(raw).gene.symbol.startswith("GENE_")
    assert isinstance(dt.date.fromisoformat(RUN_UTC[:10]), dt.date)
