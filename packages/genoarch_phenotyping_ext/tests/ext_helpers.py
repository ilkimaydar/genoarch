"""Shared builders for the tests: synthetic inputs on the mini fixture, a flat synthetic calibration and a stub ranker. Everything is SYNTHETIC."""
from __future__ import annotations

from datetime import date

from genoarch_phenotyping import GateCalibration, RankedDisease, Ranking
from genoarch_phenotyping_ext import ReleaseInfo, S01Input

SEIZURE, FEBRILE, FOCAL, INTELLECT, MYOPIA, LENS, ARACHNO = "HP:0001250", "HP:0002373", "HP:0007359", "HP:0001249", "HP:0000545", "HP:0001083", "HP:0001166"
ONSET = "HP:0003623"
NOTICE = "SYNTHETIC, not a real person"
# The mini fixture's ontology and annotation release is 2026-01-01.
REGISTRY = (
    ReleaseInfo("v2025-12-01", date(2025, 12, 1)),
    ReleaseInfo("v2026-01-01", date(2026, 1, 1)),
    ReleaseInfo("v2026-02-01", date(2026, 2, 1)),
    ReleaseInfo("v2026-03-01", date(2026, 3, 1)),
)
SHA = "0" * 63 + "1"


def make_input(**overrides) -> S01Input:
    """A synthetic case: typed terms only unless `clinical_text` is given."""
    doc = {"case_id": "SYNTH-T1", "hpo_terms": [{"id": SEIZURE}, {"id": INTELLECT}], "as_of_date": "2026-02-15", "alpha": 0.1,
           "consent": {"send_text_to_server": False}}
    doc.update(overrides)
    return S01Input.model_validate(doc)


def flat_calibration(value: float = 0.8, n: int = 150, run_id: str = "SYNTHETIC-TEST-CALIBRATION") -> GateCalibration:
    """A synthetic gate calibration: every stratum holds `n` equal scores, so q_hat is `value` whatever alpha is. Not a calibration run."""
    labels = [f"{regime}|{bin_}|{tertile}" for regime in ("terms", "text") for bin_ in ("n1-3", "n4-6", "n7-12", "n13+") for tertile in ("low", "mid", "high")]
    return GateCalibration(run_id=run_id, ic_mass_cuts_ic6=(1_000_000, 2_000_000), strata={label: tuple([value] * n) for label in labels})


def stub_ranking(weights: dict[str, float], genes: dict[str, tuple[str, ...]] | None = None) -> Ranking:
    """A ranking over the diseases of `weights` (posteriors proportional to the weights), highest first. SYNTHETIC."""
    total = sum(weights.values())
    genes = genes or {}
    rows = sorted(((d, w / total) for d, w in weights.items()), key=lambda kv: (-kv[1], kv[0]))
    return Ranking(tuple(RankedDisease(d, p, genes.get(d, ())) for d, p in rows), len(rows))
