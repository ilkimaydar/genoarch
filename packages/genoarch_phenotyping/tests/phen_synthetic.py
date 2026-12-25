"""SYNTHETIC fixtures for the 1d tests. Nothing here is engine output or the result of a calibration run.

`worked_example_calibration` is built so that the S01 worked example reproduces under it: stratum `text|n4-6|mid` has 412 calibration cases and
its quantile at alpha 0.1 is 0.93; stratum `terms|n1-3|low` has 120 cases and a quantile of 0.999. The scores are invented numbers that have those
properties and no others. `worked_example_ranking` and `variant_b_ranking` use `SYNTH:` disease ids and `GENE_` symbols, as the example does.
"""
from __future__ import annotations

from genoarch_phenotyping import GateCalibration, NextPhenotype, RankedDisease, Ranking

IC_CUTS = (6_000_000, 9_000_000)


def _text_n46_mid() -> tuple[float, ...]:
    below = [round(0.93 * i / 371, 6) for i in range(371)]
    above = [round(0.93 + 0.07 * j / 41, 6) for j in range(1, 41)]
    return tuple([*below, 0.93, *above])


def _terms_n13_low() -> tuple[float, ...]:
    below = [round(0.5 + 0.498 * i / 107, 6) for i in range(108)]
    above = [0.9995, 0.9996, 0.9997, 0.9998, 0.9999, 0.99991, 0.99992, 0.99993, 0.99994, 0.99995, 0.99996]
    return tuple([*below, 0.999, *above])


def worked_example_calibration() -> GateCalibration:
    """Strata for the worked example and its variant B, plus a few small ones that must merge into coarser strata."""
    strata = {
        "text|n4-6|mid": _text_n46_mid(),
        "terms|n1-3|low": _terms_n13_low(),
        "text|n1-3|low": tuple(round(0.3 + 0.6 * i / 59, 6) for i in range(60)),
        "text|n1-3|mid": tuple(round(0.2 + 0.7 * i / 59, 6) for i in range(60)),
        "text|n7-12|high": tuple(round(0.1 + 0.8 * i / 29, 6) for i in range(30)),
    }
    return GateCalibration(run_id="SYNTHETIC-NOT-A-CALIBRATION-RUN", ic_mass_cuts_ic6=IC_CUTS, strata=strata)


def _tail(first: int, count: int, top: float, bottom: float) -> list[RankedDisease]:
    step = (top - bottom) / (count - 1)
    return [RankedDisease(f"SYNTH:D{first + i}", round(top - step * i, 6), (f"GENE_{chr(68 + i % 20)}",)) for i in range(count)]


def worked_example_ranking() -> Ranking:
    """Posteriors 0.41, 0.22, 0.12, 0.08 then a tail below 0.07: four diseases are inside a set at quantile 0.93."""
    head = [
        RankedDisease("SYNTH:D1", 0.41, ("GENE_A",)), RankedDisease("SYNTH:D2", 0.22, ("GENE_B",)),
        RankedDisease("SYNTH:D3", 0.12, ("GENE_B", "GENE_C")), RankedDisease("SYNTH:D4", 0.08, ("GENE_A",)),
    ]
    next_phenotypes = (NextPhenotype("HP:0001999", "Abnormal facial shape", 0.31), NextPhenotype("HP:0011097", "Epileptic spasm", 0.24))
    return Ranking(tuple(head + _tail(5, 16, 0.05, 0.002)), n_universe=60, next_phenotypes=next_phenotypes)


def variant_b_ranking() -> Ranking:
    """Thirty-seven diseases with posterior at least 0.001, then a tail below it: a set of 37 at quantile 0.999."""
    inside = _tail(1, 37, 0.05, 0.0011)
    outside = _tail(38, 5, 0.0009, 0.0001)
    next_phenotypes = (
        NextPhenotype("HP:0001250", "Seizure", 0.42), NextPhenotype("HP:0000252", "Microcephaly", 0.37), NextPhenotype("HP:0001252", "Hypotonia", 0.33),
    )
    return Ranking(tuple(inside + outside), n_universe=500, next_phenotypes=next_phenotypes)
