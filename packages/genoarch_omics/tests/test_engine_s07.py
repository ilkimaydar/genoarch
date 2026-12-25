"""S07 engine: the worked example, the calibrated-power rule, LR conversion, gates, as-of mode, determinism and the AT9 / AT10 behaviours."""

import json
from datetime import date

import pytest
from genoarch_omics import (
    ASOF_CODE,
    POWER_CODE,
    REF_CODE,
    SWAP_CODE,
    CalibrationTable,
    EngineConfig,
    S07Output,
    SampleDescriptor,
    cp_lower,
    cp_upper,
    expected_information_gain,
    lint_tree,
    parse_model,
    run_s07,
    update_posterior,
)
from genoarch_schema import sha256_hex
from helpers import (
    EXAMPLES,
    FIXTURES,
    REFERENCE,
    example_calibration_raw,
    example_input_raw,
    flat_calibration,
    load_bundle,
    load_calibration,
    read_json,
    single_lane_input,
)

POWER_FRAME_TEXT = (
    "S07-ABSTAIN-POWER: {assay} of {tissue} cannot test {gene} for {mechanism}. A {fc}% change would be detected with probability at least {power_lo}; "
    "the gate is {gate}. This is not evidence for or against {gene}; its rank is unchanged. To test it: {next_action}. Research use only."
)


def run(raw=None, cal=None, **kw):
    return run_s07(load_bundle(raw), None if cal is None else load_calibration(cal), **kw)


def by_id(output, cid):
    return next(c for c in output.candidates if c.id == cid)


def test_worked_example_headline_numbers():
    out = run(cal=example_calibration_raw())
    assert out.verdict == "partial" and out.k_tests == 3 and out.calibration_version == "syn-cal-0.1"
    c1, c2, c3 = by_id(out, "c1"), by_id(out, "c2"), by_id(out, "c3")
    expr = next(lane for lane in c1.lanes if lane.lane == "expression")
    assert (expr.outcome, expr.label, expr.calibrated, expr.cell_id) == ("no_hit", "contradicted", True, "expr|LoF_NMD|cultured_fibroblast")
    assert (expr.power_model, expr.power_cal_lo, expr.s_lo, expr.f_lo, expr.f_hi) == (0.9907, 0.93, 0.6989, 0.0055, 0.0331)
    assert expr.lr == pytest.approx((1 - 0.7515 * 0.93) / (1 - 0.0331), abs=2e-4)  # hand calculation: 0.3011 / 0.9669
    assert expr.lr == pytest.approx(0.3114, abs=1e-4)
    assert (c1.lr_pos, c1.lr, c1.label, c1.strength) == (1.0, expr.lr, "contradicted", "supporting_against")
    assert (c3.label, c3.strength) == ("corroborated", "moderate_for") and c3.lr == pytest.approx(0.7354 / 0.0655, rel=2e-3)
    assert (c2.lr, c2.label, c2.strength) == (1.0, "uninformative", "indeterminate")
    assert (c1.prior_rank, c1.posterior_rank, c3.prior_rank, c3.posterior_rank) == (1, 3, 3, 1)
    assert sum(c.posterior for c in out.candidates) + out.nota_posterior == pytest.approx(1.0, abs=1e-3)
    assert out.nota_posterior == pytest.approx(0.045, abs=1e-3) and out.risk_ledger.down_rank_risk_upper == 0.3011 and out.risk_ledger.n_cal == 40


def test_spec_example_numbers_reproduced_from_the_f_lo_building_blocks():
    """The S07 example prints LR 0.3027 (it divides by 1 - f_lo, 0.9945); section 4 and SB6 say f_hi. Both are checked; the engine follows f_hi."""
    spec = read_json(FIXTURES / "S07_output.spec_example.synthetic.json")
    s_lo = 0.7515 * 0.93
    assert (1 - s_lo) / (1 - 0.0055) == pytest.approx(spec["candidates"][0]["lr_neg"], abs=2e-4)  # 0.3027
    posterior, nota = update_posterior({"c1": 0.45, "c2": 0.3, "c3": 0.15}, 0.1, {"c1": 0.3027, "c2": 1.0, "c3": 11.225})
    for entry in spec["candidates"]:
        assert round(posterior[entry["id"]], 4) == entry["posterior"]
    assert round(nota, 3) == spec["nota_posterior"]
    eig = expected_information_gain(posterior, nota, "c1", (30 / 40) * 0.9568, 2 / 200)
    assert round(eig, 4) == spec["next_evidence"][0]["eig_bits"] == 0.1722


def test_next_evidence_and_abstention_of_the_worked_example():
    out = run(cal=example_calibration_raw())
    assert len(out.abstentions) == 1 and len(out.next_evidence) == 1
    ab, ne = out.abstentions[0], out.next_evidence[0]
    assert (ab.reason, ab.code, ab.next_action) == ("below_threshold", POWER_CODE, "deeper_rna_coverage")
    assert ab.statistic["power_model"] == 0.1678 and ab.statistic["gate"] == 0.5
    expected = POWER_FRAME_TEXT.format(
        assay="allelic", tissue="cultured_fibroblast", gene="GENE_A", mechanism="LoF_NMD", fc=60, power_lo="0", gate="0.5", next_action="deeper_rna_coverage"
    )
    assert ab.detail == expected
    assert (ne.kind, ne.target_ranks, ne.power_model) == ("deeper_rna_coverage", [1], 0.9568)
    assert ne.detail == "c1 allelic lane: at least 40 reads at the variant site" and 0.17 < ne.eig_bits < 0.18


def test_no_calibration_means_no_down_ranking_and_the_output_says_so():
    out = run()  # the table is empty, as at release
    c1 = by_id(out, "c1")
    expr = next(lane for lane in c1.lanes if lane.lane == "expression")
    assert expr.lr == 1.0 and expr.outcome == "no_hit" and "no calibrated power" in expr.reason and expr.calibrated is False
    assert (c1.lr, c1.label, c1.prior_rank, c1.posterior_rank) == (1.0, "uninformative", 1, c1.posterior_rank)
    assert out.risk_ledger.guarantee == "none" and out.risk_ledger.down_rank_risk_upper is None
    c3 = by_id(out, "c3")  # a hit without counts is corroboration only, capped at 4.3
    assert (
        c3.lr == 4.3
        and c3.lanes[0].lr_basis == "v1_cap_default"
        and c3.lanes[0].calibrated is False
        and "capped" in c3.lanes[0].reason
        or "default" in c3.lanes[0].reason
    )


def test_calibration_release_flag_off_is_uncalibrated():
    cal = example_calibration_raw()
    cal["released"] = False
    out = run(cal=cal)
    c1, c3 = by_id(out, "c1"), by_id(out, "c3")
    assert c1.lr == 1.0 and c1.label != "contradicted" and c3.lr <= 4.3 and not c3.lanes[0].calibrated
    assert all(lane.lr >= 1.0 for c in out.candidates for lane in c.lanes)  # never a down-rank
    assert out.risk_ledger.guarantee == "none"


@pytest.mark.parametrize("n", [29, 30])
def test_cell_needs_n_min_in_both_arms(n):
    out = run(
        single_lane_input(row={"candidate_id": "c1", "p": 0.9, "effect": -0.03, "mu": 380.0, "phi": 0.02}), flat_calibration(0.93, xs=n, ns=n, xf=0, nf=200)
    )
    lane = by_id(out, "c1").lanes[0]
    assert lane.calibrated is (n == 30) and (lane.lr < 1.0) is (n == 30)
    out = run(single_lane_input(), flat_calibration(0.93, xs=40, ns=40, xf=0, nf=n))
    lane = by_id(out, "c1").lanes[0]
    assert lane.calibrated is (n == 30) and (lane.lr < 1.0) is (n == 30)


@pytest.mark.parametrize(
    ("power", "outcome"),
    [
        (0.93, "contradicted"),
        (0.8, "contradicted"),
        (0.79, "weakly_against"),
        (0.6, "weakly_against"),
        (0.5, "uninformative"),
        (0.49, "abstain"),
        (0.45, "abstain"),
        (0.0, "abstain"),
    ],
)
def test_calibrated_power_rule_matrix(power, outcome):
    out = run(single_lane_input(), flat_calibration(power))
    c1, lane = by_id(out, "c1"), by_id(out, "c1").lanes[0]
    p_sig_lo, f_hi = 0.1 ** (1 / 40), 1 - 0.1 ** (1 / 200)  # closed forms for 40 of 40 and 0 of 200
    if outcome == "abstain":
        assert (lane.outcome, lane.lr, lane.code, lane.power_cal_lo) == ("not_testable", 1.0, POWER_CODE, power)
        assert c1.lr == 1.0 and c1.label == "uninformative" and c1.posterior_rank == c1.prior_rank
        assert len(out.abstentions) == 1 and out.abstentions[0].code == POWER_CODE and out.verdict == "abstained"
        want = POWER_FRAME_TEXT.format(
            assay="expression",
            tissue="cultured_fibroblast",
            gene="GENE_A",
            mechanism="LoF_NMD",
            fc=50,
            power_lo=f"{power:g}",
            gate="0.5",
            next_action="deeper_rna_coverage",
        )
        assert out.abstentions[0].detail == want
        return
    assert lane.outcome == "no_hit" and out.abstentions == [] and lane.calibrated
    assert lane.lr == pytest.approx(max((1 - p_sig_lo * power) / (1 - f_hi), 1 / 18.7), abs=1e-4)
    assert lane.label == outcome and c1.label == outcome
    if power < 0.8:
        assert lane.label != "contradicted"  # the calibrated-power rule: never contradicted below 0.8


def test_below_gate_power_never_changes_a_rank_even_when_the_cell_is_strong():
    out = run(single_lane_input(), flat_calibration(0.3, xs=400, ns=400, xf=0, nf=4000))
    assert by_id(out, "c1").lr == 1.0 and [c.prior_rank for c in out.candidates] == [c.posterior_rank for c in out.candidates]


def test_lr_floor_and_cap():
    out = run(single_lane_input(), flat_calibration(1.0, xs=4000, ns=4000, xf=0, nf=4000))  # (1 - s_lo) is about 0, so the raw LR is below the floor
    assert by_id(out, "c1").lanes[0].lr == pytest.approx(1 / 18.7, abs=1e-4)
    hit = single_lane_input(row={"candidate_id": "c1", "p": 1e-9, "effect": -1.2, "mu": 380.0, "phi": 0.02})
    out = run(hit, flat_calibration(0.93, xs=40, ns=40, xf=0, nf=1000))
    assert by_id(out, "c1").lanes[0].lr == 18.7 and by_id(out, "c1").label == "corroborated" and by_id(out, "c1").strength == "strong_for"


def test_hit_lr_uses_the_interval_end_toward_one():
    hit = single_lane_input(row={"candidate_id": "c1", "p": 1e-6, "effect": -1.0, "mu": 380.0, "phi": 0.02})
    out = run(hit, flat_calibration(0.93, xs=27, ns=30, xf=4, nf=120))
    lane = by_id(out, "c1").lanes[0]
    assert lane.outcome == "hit" and lane.p_adj == pytest.approx(1e-6, rel=1e-6)  # K = 1 test, so no multiplier
    assert lane.lr == pytest.approx(cp_lower(27, 30) * 0.93 / cp_upper(4, 120), abs=2e-4) and lane.f_hi == round(cp_upper(4, 120), 4)
    assert 11.2 < lane.lr < 11.3  # the S07 splicing cell: 0.7354 / 0.0655
    capped = run(hit, flat_calibration(0.93, xs=34, ns=40, xf=3, nf=200))
    assert by_id(capped, "c1").lanes[0].lr == 18.7 < cp_lower(34, 40) * 0.93 / cp_upper(3, 200)


@pytest.mark.parametrize("mechanism", ["GoF_DN", "unknown"])
def test_mechanism_without_signature_always_returns_lr_one_at6(mechanism):
    raw = single_lane_input(row={"candidate_id": "c2", "p": 0.9, "effect": -0.03, "mu": 380.0, "phi": 0.02})
    raw["candidates"][1]["mechanism"] = mechanism
    out = run(raw, flat_calibration(0.93))
    c2 = by_id(out, "c2")
    assert (c2.lr, c2.lr_neg, c2.lr_pos, c2.label, c2.strength) == (1.0, 1.0, 1.0, "uninformative", "indeterminate")
    assert c2.lanes[0].lane == "all" and c2.lanes[0].outcome == "not_testable" and "absence cannot contradict" in c2.lanes[0].reason
    hit = single_lane_input(row={"candidate_id": "c2", "p": 1e-9, "effect": -2.0, "mu": 380.0, "phi": 0.02})
    hit["candidates"][1]["mechanism"] = mechanism
    assert by_id(run(hit, flat_calibration(0.93)), "c2").lr == 1.0  # a hit on such a candidate is not scored either


def test_outlier_flagged_sample_caps_hits_and_never_contradicts():
    clean = single_lane_input(qc={"dna_rna_concordance": 0.97, "outlier_sample": True})
    lane = by_id(run(clean, flat_calibration(0.93)), "c1").lanes[0]
    assert lane.lr == 1.0 and lane.label != "contradicted"
    hit = single_lane_input(
        row={"candidate_id": "c1", "p": 1e-9, "effect": -1.0, "mu": 380.0, "phi": 0.02}, qc={"dna_rna_concordance": 0.97, "outlier_sample": True}
    )
    lane = by_id(run(hit, flat_calibration(0.93, xf=0, nf=1000)), "c1").lanes[0]
    assert lane.outcome == "hit" and lane.lr == 4.3 and lane.calibrated is False


def test_asof_mode_cells_built_from_later_sources_are_uncalibrated_at10():
    raw = single_lane_input(
        row={"candidate_id": "c1", "p": 1e-9, "effect": -1.0, "mu": 380.0, "phi": 0.02}, knowledge_asof="2021-01-01", assay_date="2020-12-01"
    )
    late = run(raw, flat_calibration(0.93, xf=0, nf=1000, sources="2022-06-01"))
    lane = by_id(late, "c1").lanes[0]
    assert lane.calibrated is False and lane.lr == 4.3 and "after" in lane.reason or "uncalibrated" in lane.reason
    early = run(raw, flat_calibration(0.93, xf=0, nf=1000, sources="2020-06-01"))
    assert by_id(early, "c1").lanes[0].calibrated is True and by_id(early, "c1").lanes[0].lr == 18.7
    undated = run(raw, flat_calibration(0.93, xf=0, nf=1000, sources=None))
    assert by_id(undated, "c1").lanes[0].calibrated is False  # a cell whose sources cannot be dated is uncalibrated in as-of mode


def test_asof_reference_published_after_the_date_is_refused_at10():
    ref = dict(REFERENCE, kind="public", published_at="2021-03-30", doi="10.0000/synthetic.0001", licence_class="B")
    raw = single_lane_input(reference=ref, knowledge_asof="2021-01-01", assay_date="2020-12-01")
    out = run(raw, flat_calibration(0.93))
    assert out.verdict == "abstained" and by_id(out, "c1").lr == 1.0
    assert out.abstentions[0].reason == "input_out_of_domain" and out.abstentions[0].code == ASOF_CODE
    on_time = single_lane_input(reference=dict(ref, published_at="2020-12-31"), knowledge_asof="2021-01-01", assay_date="2020-12-01")
    assert run(on_time, flat_calibration(0.93)).verdict == "complete"
    undated = single_lane_input(reference=dict(ref, published_at=None), knowledge_asof="2021-01-01", assay_date="2020-12-01")
    assert run(undated, flat_calibration(0.93)).abstentions[0].code == ASOF_CODE  # a public reference with no date cannot be replayed


def test_assay_after_the_as_of_date_is_refused():
    out = run(single_lane_input(knowledge_asof="2026-12-23", assay_date="2026-12-24"), flat_calibration(0.93))
    assert out.verdict == "abstained" and out.abstentions[0].reason == "input_out_of_domain" and out.abstentions[0].code == ASOF_CODE
    assert all(c.lr == 1.0 for c in out.candidates)


def test_dna_rna_concordance_gate_refuses_the_lane():
    for qc in ({"dna_rna_concordance": 0.84, "outlier_sample": False}, {"outlier_sample": False}):
        out = run(single_lane_input(qc=qc), flat_calibration(0.93))
        assert out.verdict == "abstained" and out.abstentions[0].code == SWAP_CODE and out.abstentions[0].reason == "input_out_of_domain"
        assert all(c.lr == 1.0 for c in out.candidates) and out.next_evidence[0].kind == "dna_rna_sample_check"
    assert run(single_lane_input(qc={"dna_rna_concordance": 0.85}), flat_calibration(0.93)).verdict == "complete"  # exactly at the gate passes


def test_reference_gates():
    cal = flat_calibration(0.93)
    small = run(single_lane_input(reference=dict(REFERENCE, n_ref=29)), cal)
    assert small.abstentions[0].code == REF_CODE and "29" in small.abstentions[0].detail and by_id(small, "c1").lr == 1.0
    assert run(single_lane_input(reference=dict(REFERENCE, n_ref=30)), cal).verdict == "complete"
    tissue = run(single_lane_input(reference=dict(REFERENCE, tissue="blood")), cal)
    assert tissue.abstentions[0].code == REF_CODE and tissue.next_evidence[0].kind == "matched_reference_cohort"
    counts = run(single_lane_input(qc={"dna_rna_concordance": 0.97, "raw_integer_counts": False}), cal)
    assert counts.abstentions[0].code == REF_CODE
    sample = SampleDescriptor(build="GRCh37", annotation="placeholder", strand="no", paired=True, library="polyA")
    mismatch = run(single_lane_input(), cal, sample=sample)
    assert mismatch.abstentions[0].code == REF_CODE and "build" in mismatch.abstentions[0].detail
    same = SampleDescriptor(build="GRCh38", annotation="placeholder", strand="no", paired=True, library="polyA")
    assert run(single_lane_input(), cal, sample=same).verdict == "complete"


def test_discordant_hit_and_contradiction():
    raw = single_lane_input()
    raw["lanes"].append(
        {
            "lane": "allelic",
            "pipeline": raw["lanes"][0]["pipeline"],
            "reference": dict(REFERENCE),
            "qc": {"dna_rna_concordance": 0.97},
            "rows": [{"candidate_id": "c1", "p": 1e-7, "effect": 0.1, "depth": 40, "alt": 4}],
        }
    )
    cal = flat_calibration(0.93)
    cal["cells"].append({"cell_id": "allelic|LoF_NMD|cultured_fibroblast", "xs": 40, "ns": 40, "xf": 0, "nf": 1000, "sources_published_at": "2022-06-01"})
    c1 = by_id(run(raw, cal), "c1")
    assert c1.label == "discordant" and c1.lr_pos > 1.0 and c1.lr_neg < 1.0
    assert c1.lr == pytest.approx(max(min(c1.lr_pos * c1.lr_neg, 18.7), 1 / 18.7), abs=1e-3)


def test_hits_multiply_and_are_capped_but_contradictions_do_not_multiply():
    raw = single_lane_input(
        candidates=[
            {"id": "c1", "gene_symbol": "GENE_A", "variant": None, "prior": 0.3, "mechanism": "LoF_NMD", "s04_bin": None, "expected_fc": 0.5},
            {"id": "c2", "gene_symbol": "GENE_B", "variant": None, "prior": 0.3, "mechanism": "LoF_NMD", "s04_bin": None, "expected_fc": 0.5},
        ],
        row={"candidate_id": "c1", "p": 0.9, "effect": -0.03, "mu": 380.0, "phi": 0.02},
    )
    raw["lanes"].append(
        {
            "lane": "allelic",
            "pipeline": raw["lanes"][0]["pipeline"],
            "reference": dict(REFERENCE),
            "qc": {"dna_rna_concordance": 0.97},
            "rows": [{"candidate_id": "c1", "p": 0.9, "effect": 0.45, "depth": 400, "alt": 180}],
        }
    )
    cal = flat_calibration(0.93)
    cal["cells"].append({"cell_id": "allelic|LoF_NMD|cultured_fibroblast", "xs": 40, "ns": 40, "xf": 0, "nf": 200, "sources_published_at": "2022-06-01"})
    c1 = by_id(run(raw, cal), "c1")
    lrs = [lane.lr for lane in c1.lanes]
    assert len(lrs) == 2 and all(lr < 1 for lr in lrs) and c1.lr_neg == pytest.approx(min(lrs), abs=1e-4) and c1.lr_neg > lrs[0] * lrs[1]  # the strongest only


def test_skipped_without_lanes_emits_next_evidence_only():
    raw = single_lane_input()
    raw["lanes"] = []
    out = run(raw)
    assert out.verdict == "skipped" and out.abstentions == [] and all(c.lr == 1.0 for c in out.candidates)
    assert out.next_evidence and {entry.kind for entry in out.next_evidence} <= {"alternative_tissue_rna", "proteomics"}
    assert [c.posterior for c in out.candidates] == pytest.approx([c.prior for c in out.candidates], abs=1e-12)


def test_posterior_is_normalised_and_none_of_the_above_is_fixed():
    out = run(cal=example_calibration_raw())
    total = sum(c.posterior for c in out.candidates) + out.nota_posterior
    assert total == pytest.approx(1.0, abs=2e-3)  # the values are rounded to four places
    # ratio of the NOTA mass to its prior equals 1 / Z, so NOTA moves only through the normaliser
    z = 1 / (out.nota_posterior / out.nota_prior)
    numerators = sum(c.prior * c.lr for c in out.candidates) + out.nota_prior
    assert z == pytest.approx(numerators, abs=2e-3)


def test_at9_identical_inputs_give_an_identical_hash_and_match_the_golden():
    first, second = run(cal=example_calibration_raw()), run(cal=example_calibration_raw())
    assert first.output_hash() == second.output_hash() and len(first.output_hash()) == 64
    golden = read_json(EXAMPLES / "S07_output.golden.json")
    assert first.to_json_dict() == golden and sha256_hex(golden) == first.output_hash()
    assert S07Output.model_validate(golden).output_hash() == first.output_hash()
    (EXAMPLES / "S07_output.golden.json").read_bytes().decode("utf-8")


def test_golden_file_is_byte_stable():
    out = run(cal=example_calibration_raw())
    text = json.dumps(out.to_json_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert (EXAMPLES / "S07_output.golden.json").read_text(encoding="utf-8") == text


def test_every_output_string_passes_the_wording_lint():
    for raw, cal in (
        (None, example_calibration_raw()),
        (None, None),
        (single_lane_input(qc={"dna_rna_concordance": 0.5}), flat_calibration(0.93)),
        (single_lane_input(), flat_calibration(0.3)),
    ):
        out = run(raw, cal)
        assert lint_tree(out.to_json_dict()) == []
        assert out.research_use_only is True and out.notice == "Research use only." and out.evidence_provenance == "user-supplied, not recomputed"


def test_decision_rule_parameters_come_from_the_bundle_not_constants():
    raw = single_lane_input()
    raw["gate_power"], raw["contradict_power"] = 0.2, 0.55
    out = run(raw, flat_calibration(0.6))
    assert by_id(out, "c1").lanes[0].label == "contradicted"  # 0.6 clears a 0.55 contradiction level (the default 0.8 would give weakly_against)
    raw["gate_power"], raw["contradict_power"] = 0.7, 0.9
    out = run(raw, flat_calibration(0.6))
    assert by_id(out, "c1").lanes[0].code == POWER_CODE


def test_engine_config_switch_for_uncalibrated_hits():
    cfg = EngineConfig(uncalibrated_hit_lr=1.0)
    out = run(cal=None, config=cfg)
    assert by_id(out, "c3").lr == 1.0


def test_calibration_table_helpers():
    table = load_calibration(example_calibration_raw())
    assert isinstance(table, CalibrationTable)
    assert table.power_cal_lo(0.9907) == 0.93 and table.power_cal_lo(0.96) == 0.93 and table.power_cal_lo(0.8) == 0.78 and table.power_cal_lo(0.1678) == 0.0
    assert CalibrationTable.empty().power_cal_lo(0.99) is None
    ok = table.assess("expr|LoF_NMD|cultured_fibroblast", date(2026, 12, 23))
    assert ok.calibrated and ok.why == "calibrated" and ok.counts_available
    assert table.assess("expr|LoF_NMD|blood", date(2026, 12, 23)).why == "no_cell"
    assert table.assess("expr|LoF_NMD|cultured_fibroblast", date(2021, 1, 1)).why == "cell_sources_after_asof"
    assert example_input_raw()["case_id"] == "SYN-0007" and parse_model is not None
