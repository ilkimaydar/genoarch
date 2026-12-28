"""1d tests: conformal arithmetic, strata, the gate rules and messages. The calibration and rankings are SYNTHETIC (tests/phen_synthetic.py)."""
import math

import pytest
from genoarch_phenotyping import Gate, GateCalibration, NextPhenotype, RankedDisease, Ranking, ic_mass_ic6, ranking_from_analysis
from genoarch_phenotyping import constants as C
from genoarch_phenotyping.conformal import (
    ic_tertile,
    in_set,
    merge_candidates,
    n_terms_bin,
    q_hat,
    quantile_rank,
    stratum_label,
)
from genoarch_phenotyping.models import Abstain, Passthrough, S1aResult, S1bResult
from phen_synthetic import IC_CUTS, variant_b_ranking, worked_example_calibration, worked_example_ranking

MSG_1D_SPEC = ("These phenotypes do not separate the candidate diseases at your error budget ({N} diseases remain plausible). "
               "Examining {a}, {b} or {c} would narrow them most.")
FOUR = ["HP:0000252", "HP:0001250", "HP:0001263", "HP:0001290"]


def s1b(present=FOUR, abstain=None):
    return S1bResult(
        present=list(present), absent=[], passthrough=Passthrough(inheritance=[], onset=[], modifier=[]), folded=[], flags=[], unresolved=[], abstain=abstain,
    )


TEXT = S1aResult(terms=[])
MASS = 7_674_985


# -------------------------------------------------------------------------------------------------------------------- conformal arithmetic
@pytest.mark.parametrize(
    "n,alpha,k", [(99, 0.1, 90), (412, 0.1, 372), (9, 0.3, 7), (149, 0.18, 123), (119, 0.1, 108), (100, 0.05, 96), (5, 0.05, 6), (1, 0.5, 1)],
)
def test_quantile_rank_is_ceil_of_n_plus_one_times_one_minus_alpha(n, alpha, k):
    assert quantile_rank(n, alpha) == k


def test_quantile_rank_is_not_raised_by_float_noise():
    assert (149 + 1) * (1 - 0.18) > 123 and math.ceil((149 + 1) * (1 - 0.18)) == 124  # the naive form is one too high
    assert quantile_rank(149, 0.18) == 123


def test_q_hat_is_the_kth_smallest_score_or_one():
    scores = [i / 10 for i in range(1, 10)]
    assert q_hat(scores, 0.1) == 0.9 and q_hat(scores, 0.5) == 0.5
    assert q_hat([0.2, 0.4], 0.05) == 1.0


@pytest.mark.parametrize("alpha", [0.0, 1.0, -0.1, 1.5])
def test_q_hat_refuses_an_alpha_outside_zero_one(alpha):
    with pytest.raises(ValueError):
        q_hat([0.1], alpha)


def test_membership_uses_one_minus_posterior_with_a_tolerance_at_the_edge():
    assert in_set(0.07, 0.93) and in_set(0.08, 0.93) and not in_set(0.0699, 0.93) and in_set(0.0, 1.0)


def test_the_synthetic_calibration_has_the_quantiles_of_the_worked_example():
    cal = worked_example_calibration()
    assert len(cal.strata["text|n4-6|mid"]) == 412 and q_hat(cal.strata["text|n4-6|mid"], 0.1) == 0.93
    assert len(cal.strata["terms|n1-3|low"]) == 120 and q_hat(cal.strata["terms|n1-3|low"], 0.1) == 0.999


# ------------------------------------------------------------------------------------------------------------------------------- strata
@pytest.mark.parametrize("n,label", [(0, "n0"), (1, "n1-3"), (3, "n1-3"), (4, "n4-6"), (6, "n4-6"), (7, "n7-12"), (12, "n7-12"), (13, "n13+"), (80, "n13+")])
def test_n_terms_bins(n, label):
    assert n_terms_bin(n) == label


@pytest.mark.parametrize("mass,label", [(0, "low"), (5_999_999, "low"), (6_000_000, "mid"), (8_999_999, "mid"), (9_000_000, "high")])
def test_ic_mass_tertiles(mass, label):
    assert ic_tertile(mass, IC_CUTS) == label


def test_stratum_labels_have_the_form_of_the_worked_example():
    assert stratum_label("text", 4, MASS, IC_CUTS) == "text|n4-6|mid" and stratum_label("terms", 1, 1_510_000, IC_CUTS) == "terms|n1-3|low"


def test_merge_candidates_go_from_fine_to_coarse():
    assert merge_candidates("text|n4-6|mid") == ["text|n4-6|mid", "text|n4-6|*", "text|*|*", "*|*|*"]


def test_a_stratum_below_the_minimum_merges_into_a_coarser_one():
    cal = worked_example_calibration()
    label, scores = cal.scores_for("text|n1-3|high")
    assert label == "text|n1-3|*" and len(scores) == 120 and scores == sorted(scores)


def test_merging_can_reach_the_regime_and_then_everything():
    cal = worked_example_calibration()
    assert cal.scores_for("terms|n7-12|high")[0] == "terms|*|*"
    small = GateCalibration(run_id="X", ic_mass_cuts_ic6=IC_CUTS, strata={"text|n1-3|low": (0.5,) * 60, "terms|n1-3|low": (0.5,) * 60})
    assert small.scores_for("text|n1-3|low")[0] == "*|*|*"


def test_no_stratum_reaches_the_minimum_gives_none():
    cal = GateCalibration(run_id="X", ic_mass_cuts_ic6=IC_CUTS, strata={"text|n1-3|low": (0.5,) * 99})
    assert cal.scores_for("text|n1-3|low") is None


def test_the_minimum_is_the_spec_value():
    assert C.MIN_STRATUM_CAL == 100


def test_calibration_round_trips_and_validates():
    cal = worked_example_calibration()
    assert GateCalibration.from_dict(cal.to_dict()) == cal
    doc = cal.to_dict()
    with pytest.raises(ValueError):
        GateCalibration.from_dict({**doc, "format": "x"})
    with pytest.raises(ValueError):
        GateCalibration.from_dict({**doc, "ic_mass_cuts_ic6": [9, 1]})
    with pytest.raises(ValueError):
        GateCalibration.from_dict({**doc, "strata": {"text|n1-3|low": [1.5]}})


# ---------------------------------------------------------------------------------------------------------------------------- rule A
def test_the_worked_example_proceeds_with_the_spec_numbers():
    out = Gate(worked_example_calibration(), k_max=10).decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=0.1, ic_mass=MASS)
    assert out.verdict == "proceed" and out.reason_code == "SET_WITHIN_KMAX" and out.message == ""
    assert out.conformal_set.diseases == ["SYNTH:D1", "SYNTH:D2", "SYNTH:D3", "SYNTH:D4"] and out.conformal_set.genes == ["GENE_A", "GENE_B", "GENE_C"]
    assert (out.conformal_set.size, out.conformal_set.alpha, out.conformal_set.stratum) == (4, 0.1, "text|n4-6|mid")
    assert out.selection_record.model_dump() == {"stratum": "text|n4-6|mid", "n_cal": 412, "q_hat": 0.93, "alpha_spent": 0.1}


def test_variant_b_abstains_with_the_exact_message_of_the_spec():
    out = Gate(worked_example_calibration(), k_max=10).decide(s1b(["HP:0001263"]), s1a=None, ranking=variant_b_ranking(), alpha=0.1, ic_mass=1_510_000)
    assert out.verdict == "abstain" and out.reason_code == "SET_TOO_LARGE"
    assert out.message == MSG_1D_SPEC.format(N=37, a="Seizure", b="Microcephaly", c="Hypotonia")
    assert (out.conformal_set.size, out.conformal_set.stratum) == (37, "terms|n1-3|low") and out.conformal_set.diseases is None
    assert out.selection_record is None and [n.id for n in out.next_evidence] == ["HP:0001250", "HP:0000252", "HP:0001252"]


def test_the_message_constants_are_the_spec_strings():
    assert C.MSG_1D == MSG_1D_SPEC.replace("{a}", "{next_1}").replace("{b}", "{next_2}").replace("{c}", "{next_3}")
    assert C.MSG_1D_HEAD + C.MSG_1D_NEXT[3] == C.MSG_1D
    assert C.MSG_1A == "Not enough clinical text to extract phenotypes. Add findings or enter HPO terms directly."
    assert C.MSG_1B == "The findings contradict each other: {term} is recorded as both present and excluded. Resolve the conflict to continue."


@pytest.mark.parametrize("k_max,verdict", [(3, "abstain"), (4, "proceed"), (5, "proceed")])
def test_the_set_size_is_compared_with_k_max_inclusively(k_max, verdict):
    out = Gate(worked_example_calibration(), k_max=k_max).decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=0.1, ic_mass=MASS)
    assert out.verdict == verdict


def test_a_smaller_alpha_never_shrinks_the_set():
    gate = Gate(worked_example_calibration(), k_max=1000)
    sizes = [gate.decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=a, ic_mass=MASS).conformal_set.size for a in (0.5, 0.3, 0.1, 0.05, 0.01)]
    assert sizes == sorted(sizes)


def test_an_empty_set_is_not_a_proceed():
    ranking = Ranking(tuple(RankedDisease(f"SYNTH:D{i}", 0.001, ()) for i in range(1, 6)), n_universe=5)
    out = Gate(worked_example_calibration()).decide(s1b(), s1a=TEXT, ranking=ranking, alpha=0.1, ic_mass=MASS)
    assert out.verdict == "abstain" and out.reason_code == "SET_EMPTY" and out.conformal_set.size == 0


def test_a_ranking_that_ends_inside_the_set_is_refused():
    ranking = Ranking(tuple(RankedDisease(f"SYNTH:D{i}", 0.3, ()) for i in range(1, 4)), n_universe=50)
    with pytest.raises(ValueError, match="not exact"):
        Gate(worked_example_calibration()).decide(s1b(), s1a=TEXT, ranking=ranking, alpha=0.1, ic_mass=MASS)


def test_a_complete_ranking_inside_the_set_is_fine():
    ranking = Ranking(tuple(RankedDisease(f"SYNTH:D{i}", 0.3, ()) for i in range(1, 4)), n_universe=3)
    assert Gate(worked_example_calibration()).decide(s1b(), s1a=TEXT, ranking=ranking, alpha=0.1, ic_mass=MASS).conformal_set.size == 3


def test_the_open_world_warning_replaces_the_empty_message_on_proceed():
    ranking = worked_example_ranking()
    flagged = Ranking(ranking.diseases, ranking.n_universe, ranking.next_phenotypes, open_world_abstain=True)
    out = Gate(worked_example_calibration()).decide(s1b(), s1a=TEXT, ranking=flagged, alpha=0.1, ic_mass=MASS)
    assert out.verdict == "proceed" and out.message == C.MSG_OPEN_WORLD and "cannot be excluded" in out.message


def test_fewer_than_three_next_findings_shorten_the_message():
    ranking = variant_b_ranking()
    two = Ranking(ranking.diseases, ranking.n_universe, ranking.next_phenotypes[:2])
    none = Ranking(ranking.diseases, ranking.n_universe, ())
    gate = Gate(worked_example_calibration())
    args = {"s1a": None, "alpha": 0.1, "ic_mass": 1_510_000}
    assert gate.decide(s1b(["HP:0001263"]), ranking=two, **args).message.endswith("Examining Seizure or Microcephaly would narrow them most.")
    assert gate.decide(s1b(["HP:0001263"]), ranking=none, **args).message.endswith("(37 diseases remain plausible).")


# ----------------------------------------------------------------------------------------------------------------------------- upstream
def test_a_1a_abstention_stops_the_gate_and_asks_for_text():
    abstain = Abstain(code="TOO_LITTLE_TEXT", message=C.MSG_1A)
    out = Gate(worked_example_calibration()).decide(s1b([]), s1a=S1aResult(terms=[], abstain=abstain), ranking=None, alpha=0.1)
    assert out.verdict == "abstain" and out.reason_code == "UPSTREAM_ABSTAINED" and out.message == C.MSG_1A
    assert out.next_evidence[0].type == "text" and out.score is None and out.conformal_set is None


def test_a_1b_abstention_stops_the_gate_with_its_own_message():
    abstain = Abstain(code="CONTRADICTORY_FINDINGS", message=C.MSG_1B.format(term="Seizure (HP:0001250)"))
    out = Gate(worked_example_calibration()).decide(s1b([], abstain), s1a=None, ranking=worked_example_ranking(), alpha=0.1)
    assert out.reason_code == "UPSTREAM_ABSTAINED" and out.message.startswith("The findings contradict each other: Seizure")


def test_a_ranking_is_required_unless_upstream_abstained():
    with pytest.raises(ValueError, match="ranking is required"):
        Gate(worked_example_calibration()).decide(s1b(), s1a=TEXT, ranking=None, alpha=0.1)


# ---------------------------------------------------------------------------------------------------------------------- no calibration
def test_without_a_calibration_the_gate_abstains_and_says_so():
    out = Gate().decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=0.1, ic_mass=MASS, score=0.8)
    assert out.reason_code == "GATE_NOT_CALIBRATED" and out.verdict == "abstain" and out.score == 0.8 and out.message == C.MSG_NOT_CALIBRATED


def test_when_no_stratum_has_enough_cases_the_gate_is_not_calibrated():
    cal = GateCalibration(run_id="X", ic_mass_cuts_ic6=IC_CUTS, strata={"text|n4-6|mid": (0.5,) * 50})
    assert Gate(cal).decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=0.1, ic_mass=MASS).reason_code == "GATE_NOT_CALIBRATED"


# ---------------------------------------------------------------------------------------------------------------------------------- rule B
def test_rule_b_proceeds_at_or_above_tau():
    gate = Gate(tau=0.62, rule="B")
    ok = gate.decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=0.1, score=0.62)
    assert ok.verdict == "proceed" and ok.reason_code == "SCORE_AT_OR_ABOVE_TAU" and (ok.score, ok.threshold) == (0.62, 0.62)
    low = gate.decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=0.1, score=0.61)
    assert low.verdict == "abstain" and low.reason_code == "SCORE_BELOW_TAU" and low.message.startswith(C.MSG_1D_HEAD_NO_N)


def test_rule_b_needs_a_score_and_a_threshold():
    assert Gate(tau=0.62, rule="B").decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=0.1).reason_code == "GATE_NOT_CALIBRATED"
    assert Gate(rule="B").decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=0.1, score=0.9).reason_code == "GATE_NOT_CALIBRATED"


def test_the_threshold_and_k_max_come_from_the_calibration_when_it_names_them():
    cal = GateCalibration(run_id="X", ic_mass_cuts_ic6=IC_CUTS, strata={}, tau=0.7, k_max=3)
    gate = Gate(cal)
    assert (gate.tau, gate.k_max) == (0.7, 3) and Gate(cal, k_max=8, tau=0.5).k_max == 8 and Gate().k_max == C.DEFAULT_K_MAX


def test_a_bad_rule_or_alpha_is_refused():
    with pytest.raises(ValueError):
        Gate(rule="C")
    for alpha in (0.0, 1.0):
        with pytest.raises(ValueError):
            Gate(worked_example_calibration()).decide(s1b(), s1a=TEXT, ranking=worked_example_ranking(), alpha=alpha)


# ---------------------------------------------------------------------------------------------------------------------------- engine glue
def test_a_ranking_is_read_from_an_engine_analysis(mini_engine):
    analysis = mini_engine.analyze(["HP:0001250"], [], top_k=50, n_next=2, parts=("rank", "next"))
    ranking = ranking_from_analysis(analysis)
    assert ranking.n_universe == analysis["settings"]["n_universe"] and ranking.diseases[0].id == analysis["diseases"][0]["id"]
    assert all(isinstance(n, NextPhenotype) for n in ranking.next_phenotypes) and len(ranking.next_phenotypes) <= 2
    assert [d.posterior for d in ranking.diseases] == sorted((d.posterior for d in ranking.diseases), reverse=True)


def test_ic_mass_is_the_sum_of_term_information_content_in_millionths(mini_engine):
    kb = mini_engine.kb
    expected = sum(round(float(kb.ic[kb.term_index[i]]) * 1e6) for i in ("HP:0001250", "HP:0000545"))
    assert ic_mass_ic6(kb, ["HP:0001250", "HP:0000545"]) == expected
