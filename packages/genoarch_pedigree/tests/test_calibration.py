"""S16-11: null calibration by exact enumeration (AT-3) against the spec's calibration_exact.csv; nothing is calibrated empirically in v0."""
from __future__ import annotations

from dataclasses import replace

import pytest
from genoarch_pedigree import S16InputError
from genoarch_pedigree.calibration import calibration_summary, exact_distribution, markov_holds
from genoarch_pedigree.engine import LikelihoodEngine, Model

from ._helpers import load_csv, ped, person, syn_pedigree

ASSUMED = Model("AD", 1e-4, 0.0, {"adult": (0.01, 0.9, 0.9)})
TRUTHS = {
    "same as assumed (f0 0.01, f1 0.9)": ASSUMED,
    "weaker penetrance (f0 0.05, f1 0.5)": Model("AD", 1e-4, 0.0, {"adult": (0.05, 0.5, 0.5)}),
    "near-complete penetrance (f0 0.001, f1 0.99)": Model("AD", 1e-4, 0.0, {"adult": (0.001, 0.99, 0.99)}),
}


def nuclear_three():
    people = [person("1", sex="M"), person("2", sex="F")] + [person(str(3 + i), "1", "2", "U", "A") for i in range(4)]
    return ped(*people, proband="3"), ["4", "5", "6"]


def three_generation():
    """SYN-F1 (nine people, proband S6); the six typed relatives are the tested ones, S1 and S9 stay untyped."""
    return replace(syn_pedigree(), proband="S6"), ["S2", "S3", "S4", "S5", "S7", "S8"]


@pytest.mark.parametrize("label, build", [("nuclear: proband + 3 affected sibs", nuclear_three), ("SYN-F1 three-generation", three_generation)])
def test_every_row_of_the_calibration_table_is_reproduced(label, build) -> None:
    pedigree, tested = build()
    proband = pedigree.proband
    rows = [r for r in load_csv("calibration_exact.csv") if r["pedigree"] == label]
    assert len(rows) == 18
    for truth_label, truth in TRUTHS.items():
        summary = calibration_summary(exact_distribution(LikelihoodEngine(pedigree, ASSUMED), proband, tested, truth=truth))
        expected = [r for r in rows if r["alternative_truth"] == truth_label]
        assert len(expected) == 6 and summary["n_patterns"] == int(expected[0]["n_patterns"])
        assert summary["E_null_bf"] == pytest.approx(1.0, abs=1e-9) and summary["sum_p0"] == pytest.approx(1.0, abs=1e-9)
        assert summary["sum_p1"] == pytest.approx(1.0, abs=1e-9)
        assert summary["bf_max"] == pytest.approx(float(expected[0]["bf_max"]), rel=1e-9)
        assert summary["bf_min"] == pytest.approx(float(expected[0]["bf_min"]), rel=1e-6)
        for line, row in zip(summary["table"], expected):
            assert line["c"] == pytest.approx(float(row["c"]))
            assert line["P_null_bf_ge_c"] == pytest.approx(float(row["P_null_bf_ge_c"]), abs=1e-12)
            assert line["P_alt_bf_ge_c"] == pytest.approx(float(row["P_alt_bf_ge_c"]), abs=1e-12)
            assert line["markov_bound_1_over_c"] == pytest.approx(float(row["markov_bound_1_over_c"]), rel=1e-12)
        assert markov_holds(summary)


def test_the_markov_bound_holds_in_all_36_rows() -> None:
    """AT-3: no violation of 1/c in the 36 rows of the table."""
    rows = load_csv("calibration_exact.csv")
    assert len(rows) == 36 and all(float(r["P_null_bf_ge_c"]) <= float(r["markov_bound_1_over_c"]) + 1e-12 for r in rows)


def test_markov_check_detects_a_violation() -> None:
    assert markov_holds({"table": [{"P_null_bf_ge_c": 0.1, "markov_bound_1_over_c": 0.5}]})
    assert not markov_holds({"table": [{"P_null_bf_ge_c": 0.6, "markov_bound_1_over_c": 0.5}]})


def test_a_proband_whose_phenotype_is_impossible_under_the_model_is_refused() -> None:
    people = [person("a", sex="M"), person("b", sex="F"), person("c", "a", "b", "U", "N")]
    model = Model("AD", 1e-4, 0.0, {"adult": (0.0, 1.0, 1.0)})  # a carrier is always affected, so an unaffected proband cannot be a carrier
    with pytest.raises(S16InputError) as error:
        exact_distribution(LikelihoodEngine(ped(*people, proband="c"), model), "c", ["a", "b"])
    assert error.value.code == "E_PROBAND_IMPOSSIBLE" and error.value.path == "proband"


def test_the_analytic_bound_says_nothing_is_calibrated_empirically() -> None:
    from genoarch_pedigree import run

    body = "F1 a 0 0 1 2\nF1 b 0 0 2 1\nF1 c a b 2 2\n"
    out = run({"synthetic": True, "family": {"format": "ped", "body": body}, "proband_id": "c", "candidate": {"inheritance": "AD"},
               "genotypes": {"c": "het", "a": "het", "b": "ref"}})
    assert out["risk_ledger"]["guarantee"] == "none" and out["risk_ledger"]["n_cal"] == 0 and out["risk_ledger"]["alpha_spent"] == 0.0
