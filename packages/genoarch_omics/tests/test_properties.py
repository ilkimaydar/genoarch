"""Property tests (hypothesis): whatever the counts, the power map and the p-values, the invariants of the rule hold."""

import pytest
from genoarch_omics import betainc, binom_cdf, cp_lower, cp_upper, lint_tree, nb_cdf, run_s07
from helpers import flat_calibration, load_bundle, load_calibration, single_lane_input

hypothesis = pytest.importorskip("hypothesis")
st = pytest.importorskip("hypothesis.strategies")
given, assume = hypothesis.given, hypothesis.assume


@st.composite
def scenario(draw):
    ns = draw(st.integers(30, 300))
    nf = draw(st.integers(30, 600))
    return {
        "power": draw(st.floats(0.0, 1.0)),
        "ns": ns,
        "xs": draw(st.integers(0, ns)),
        "nf": nf,
        "xf": draw(st.integers(0, nf)),
        "p": draw(st.floats(0.0, 1.0)),
        "mu": draw(st.floats(1.0, 3000.0)),
        "phi": draw(st.floats(0.01, 1.0)),
        "outlier": draw(st.booleans()),
        "released": draw(st.booleans()),
    }


def run_scenario(s, mechanism="LoF_NMD"):
    row = {"candidate_id": "c1", "p": s["p"], "effect": -0.5, "mu": s["mu"], "phi": s["phi"]}
    raw = single_lane_input(row=row, qc={"dna_rna_concordance": 0.97, "outlier_sample": s["outlier"]})
    raw["candidates"][0]["mechanism"] = mechanism
    cal = flat_calibration(s["power"], xs=s["xs"], ns=s["ns"], xf=s["xf"], nf=s["nf"], released=s["released"])
    return run_s07(load_bundle(raw), load_calibration(cal))


@given(scenario())
def test_lr_stays_within_the_cap_and_the_floor_and_the_posterior_sums_to_one(s):
    out = run_scenario(s)
    for candidate in out.candidates:
        assert 1 / 18.7 - 1e-3 <= candidate.lr <= 18.7 + 1e-9
        for lane in candidate.lanes:
            assert 1 / 18.7 - 1e-3 <= lane.lr <= 18.7 + 1e-9
    assert sum(c.posterior for c in out.candidates) + out.nota_posterior == pytest.approx(1.0, abs=5e-3)
    ranks = sorted(c.posterior_rank for c in out.candidates)
    assert ranks == list(range(1, len(ranks) + 1))
    ordered = sorted(out.candidates, key=lambda c: c.posterior_rank)
    assert all(a.posterior >= b.posterior - 1e-3 for a, b in zip(ordered, ordered[1:]))


@given(scenario())
def test_a_clean_result_below_the_power_gate_never_changes_a_rank(s):
    out = run_scenario(s)
    lane = out.candidates[0].lanes[0]
    if lane.outcome == "no_hit":
        assert lane.power_cal_lo is None or lane.power_cal_lo >= 0.5 or lane.lr == 1.0
    if lane.code == "S07-ABSTAIN-POWER":
        assert lane.lr == 1.0 and lane.outcome == "not_testable" and out.abstentions[0].code == "S07-ABSTAIN-POWER"


@given(scenario())
def test_contradiction_needs_a_calibrated_cell_and_power_of_at_least_the_contradiction_level(s):
    lane = run_scenario(s).candidates[0].lanes[0]
    if lane.label == "contradicted":
        assert lane.calibrated and lane.power_cal_lo >= 0.8 and lane.lr <= 0.48 and lane.outcome == "no_hit"
    if lane.label == "weakly_against":
        assert lane.calibrated and 0.5 <= lane.power_cal_lo and lane.lr <= 0.48
    if not lane.calibrated:
        assert lane.lr >= 1.0 and (lane.lr <= 4.3 or lane.outcome != "hit")


@given(scenario())
def test_a_mechanism_without_a_signature_is_never_scored(s):
    for mechanism in ("GoF_DN", "unknown"):
        out = run_scenario(s, mechanism)
        assert out.candidates[0].lr == 1.0 and out.candidates[0].label == "uninformative"


@given(scenario())
def test_outputs_are_deterministic_and_pass_the_wording_lint(s):
    first, second = run_scenario(s), run_scenario(s)
    assert first.output_hash() == second.output_hash() and lint_tree(first.to_json_dict()) == []


@given(st.integers(0, 400), st.integers(1, 400))
def test_clopper_pearson_brackets_the_observed_rate(k, n):
    assume(k <= n)
    low, high = cp_lower(k, n), cp_upper(k, n)
    assert 0.0 <= low <= k / n <= high <= 1.0


@given(st.integers(0, 60), st.floats(0.01, 0.99))
def test_binomial_cdf_is_monotone_in_k(k, p):
    assert binom_cdf(k, 60, p) <= binom_cdf(k + 1, 60, p) + 1e-12 and 0.0 <= binom_cdf(k, 60, p) <= 1.0


@given(st.integers(0, 500), st.floats(1.0, 500.0), st.floats(0.01, 2.0))
def test_negative_binomial_cdf_is_monotone_in_k(k, mu, phi):
    assert nb_cdf(k, mu, phi) <= nb_cdf(k + 1, mu, phi) + 1e-12 and 0.0 <= nb_cdf(k, mu, phi) <= 1.0


@given(st.floats(0.5, 20.0), st.floats(0.5, 20.0), st.floats(0.0, 1.0), st.floats(0.0, 1.0))
def test_incomplete_beta_is_monotone_in_x(a, b, x, y):
    low, high = sorted((x, y))
    assert betainc(a, b, low) <= betainc(a, b, high) + 1e-10


LANES = ("expression", "splicing", "allelic", "protein", "metabolite")
MECHANISMS = ("LoF_NMD", "LoF_other", "splice", "dosage", "GoF_DN", "unknown")


@st.composite
def any_lane_case(draw):
    lane = draw(st.sampled_from(LANES))
    mechanism = draw(st.sampled_from(MECHANISMS))
    depth = draw(st.integers(0, 400))
    row = {"candidate_id": "c1", "p": draw(st.floats(0.0, 1.0)), "effect": draw(st.floats(-3.0, 3.0))}
    if draw(st.booleans()):
        row.update(mu=draw(st.floats(0.0, 3000.0)), phi=draw(st.floats(0.01, 1.0)))
    if draw(st.booleans()):
        row.update(depth=depth, alt=draw(st.integers(0, depth)))
    raw = single_lane_input(
        lane=lane, mechanism=mechanism, row=row, qc={"dna_rna_concordance": draw(st.floats(0.0, 1.0)), "outlier_sample": draw(st.booleans())}
    )
    raw["candidates"][0]["expected_fc"] = draw(st.sampled_from([None, 0.25, 0.5, 0.9]))
    raw["candidates"][0]["s04_bin"] = draw(st.sampled_from([None, "low", "mid", "high"]))
    power = draw(st.floats(0.0, 1.0))
    cells = [
        {"cell_id": cell_id, "xs": 35, "ns": 40, "xf": 1, "nf": 200, "sources_published_at": "2022-06-01"}
        for cell_id in ("expr|LoF_NMD|cultured_fibroblast", "allelic|LoF_NMD|cultured_fibroblast", "splice|splice|cultured_fibroblast|s04_high")
    ]
    cal = flat_calibration(power)
    cal["cells"] = cells if draw(st.booleans()) else []
    return raw, cal


@given(any_lane_case())
def test_no_lane_and_mechanism_combination_breaks_the_invariants(case):
    raw, cal = case
    out = run_s07(load_bundle(raw), load_calibration(cal))
    assert out.verdict in ("complete", "partial", "abstained", "skipped")
    for candidate in out.candidates:
        assert 1 / 18.7 - 1e-3 <= candidate.lr <= 18.7 + 1e-9
        if candidate.mechanism in ("GoF_DN", "unknown"):
            assert candidate.lr == 1.0
        for lane in candidate.lanes:
            assert lane.lr >= 1.0 or (lane.outcome == "no_hit" and lane.calibrated)  # only a calibrated clean result can lower an LR
    assert sum(c.posterior for c in out.candidates) + out.nota_posterior == pytest.approx(1.0, abs=5e-3)
    assert lint_tree(out.to_json_dict()) == []
    for abstention in out.abstentions:
        assert abstention.reason in ("below_threshold", "no_evidence_found", "input_out_of_domain") and abstention.code.startswith("S07-ABSTAIN-")
