"""Task 6: isotonic curves, the conformal lower bound, the fitting recipe on SYNTHETIC rows, artefact validation and the registry."""

import hashlib
from datetime import date

import pytest
from genoarch_structure.calibration import (
    Bin,
    Calibrator,
    CalibratorRegistry,
    Stratum,
    conformal_lower,
    fit_c1,
    fit_isotonic,
    in_calibration_split,
    interpolate,
)
from genoarch_structure.geometry import PairRecord, PairResidue
from pydantic import ValidationError

from ._helpers import BUILDER


def test_interpolate_clips_and_interpolates_linearly():
    knots = [(0.0, 0.0), (10.0, 1.0)]
    assert interpolate(knots, -5) == 0.0
    assert interpolate(knots, 25) == 1.0
    assert interpolate(knots, 5) == pytest.approx(0.5)
    assert interpolate([(3.0, 0.2)], 99) == 0.2
    assert interpolate([(0.0, 0.1), (5.0, 0.1), (5.0, 0.4), (9.0, 0.4)], 5.0) in (0.1, 0.4)


def test_the_conformal_rank_rule():
    scores = [round(0.01 * i, 2) for i in range(1, 20)]  # n = 19, so k = 18 at alpha 0.10
    assert conformal_lower(0.9, scores, 0.10) == pytest.approx(0.9 - 0.18)
    assert conformal_lower(0.9, scores, 0.05) == pytest.approx(0.9 - 0.19)  # k = 19
    assert conformal_lower(0.9, scores, 0.01) == 0.0  # k = 20 > n: the bound is vacuous, never optimistic
    assert conformal_lower(0.9, [], 0.1) == 0.0  # no calibration data
    assert conformal_lower(0.9, scores, 1.0) == 0.9  # a budget of 1 asks for nothing
    assert conformal_lower(0.3, [0.5] * 19, 0.1) == 0.0  # clipped at zero
    assert conformal_lower(0.6, [-0.4] * 19, 0.1) == 0.6  # never above the estimate


def test_fit_isotonic_pools_violators_and_is_monotone():
    knots = fit_isotonic([1, 2, 3, 4], [0.0, 1.0, 0.0, 1.0])
    ys = [k[1] for k in knots]
    assert ys == sorted(ys)
    assert knots[0] == (1, 0.0) and knots[-1] == (4, 1.0)
    assert (2, 0.5) in knots and (3, 0.5) in knots  # the violating pair is pooled to its mean
    assert fit_isotonic([5, 5, 5], [0.0, 1.0, 1.0]) == [(5, pytest.approx(2 / 3))]
    with pytest.raises(ValueError):
        fit_isotonic([], [])
    with pytest.raises(ValueError):
        fit_isotonic([1, 2], [1.0])


def test_the_calibration_split_is_deterministic_and_roughly_even():
    ids = [f"pair-{i}" for i in range(400)]
    first = [in_calibration_split(i, 50) for i in ids]
    assert first == [in_calibration_split(i, 50) for i in ids]
    assert 140 < sum(first) < 260
    assert in_calibration_split("x", 0) is False and in_calibration_split("x", 100) is True


def synthetic_pairs(count: int = 60) -> list[PairRecord]:
    """Pairs whose success follows an invented curve through a hash, so the data are reproducible and need no random generator."""
    pairs = []
    for n in range(count):
        residues = []
        for r in range(30):
            x = (n * 7 + r * 13) % 100 + 0.5
            u = int(hashlib.sha256(f"{n}:{r}".encode()).hexdigest()[:8], 16) / 16**8
            y = 1 if u < x / 100 else 0
            residues.append(PairResidue(position=r + 1, window_plddt=x, lddt=0.9 if y else 0.3, y=y))
        pairs.append(PairRecord(pair_id=f"pair-{n}", pdb_released=date(2024, 1, 1), model_created=date(2023, 1, 1), residues=residues))
    return pairs


BINS = [Bin(name="low", lower=0, upper=50, low=True), Bin(name="high", lower=50, upper=100)]


def fit(pairs=None, **kw) -> Calibrator:
    return fit_c1(
        pairs or synthetic_pairs(),
        predictor="alphafold_db",
        bins=BINS,
        short_sequence=False,
        tau=0.7,
        window_angstrom=10.0,
        calibration_id="SYN-FIT-0",
        created=date(2026, 12, 25),
        data="SYNTHETIC rows from a hash",
        **kw,
    )


def test_fit_c1_on_synthetic_rows_gives_a_monotone_curve_and_strata_and_is_reproducible():
    one, two = fit(), fit()
    assert one == two
    knots = one.curves["alphafold_db"]
    assert [k[1] for k in knots] == sorted(k[1] for k in knots)
    assert set(one.strata) <= {"alphafold_db|low|long", "alphafold_db|high|long"} and one.strata
    assert all(s.n == len(s.scores) for s in one.strata.values())
    assert one.synthetic is True and one.estimand == "p_local_lddt_ge_tau"
    assert one.p_hat("alphafold_db", 95.0) > one.p_hat("alphafold_db", 5.0)
    high = one.p_lower("alphafold_db|high|long", one.p_hat("alphafold_db", 95.0), 0.1)
    assert 0.0 <= high <= one.p_hat("alphafold_db", 95.0)


def test_fit_c1_refuses_an_empty_fit_part():
    with pytest.raises(ValueError):
        fit(synthetic_pairs(3), calibration_percent=100)


def test_artefact_validation_refuses_what_would_give_a_wrong_bound():
    base = BUILDER.c1_artefact().model_dump(mode="json")
    bad_curve = {**base, "curves": {"alphafold_db": [[0.0, 0.9], [10.0, 0.1]]}}
    with pytest.raises(ValidationError):
        Calibrator.model_validate(bad_curve)
    gap = {**base, "bins": {"plddt": [{"name": "a", "lower": 0, "upper": 40}, {"name": "b", "lower": 50, "upper": 100}]}}
    with pytest.raises(ValidationError):
        Calibrator.model_validate(gap)
    with pytest.raises(ValidationError):
        Stratum(n=3, scores=[0.1, 0.2])
    with pytest.raises(ValidationError):
        Stratum(n=2, scores=[0.2, 0.1])
    with pytest.raises(ValidationError):
        Bin(name="x", lower=5, upper=5)
    with pytest.raises(ValidationError):
        Calibrator.model_validate({**base, "curves": {"alphafold_db": []}})


def test_bin_edges_belong_to_the_upper_bin_except_the_last_closes():
    cal = BUILDER.c1_artefact()
    assert cal.bin_of("plddt", 49.99).name == "very_low"
    assert cal.bin_of("plddt", 50.0).name == "low"
    assert cal.bin_of("plddt", 100.0).name == "very_high"
    assert cal.bin_of("plddt", 100.5) is None
    assert cal.bin_of("nothing", 5.0) is None


def test_the_hand_built_artefact_gives_the_numbers_the_examples_quote():
    cal = BUILDER.c1_artefact()
    assert cal.p_hat("alphafold_db", 38.5) == 0.12
    assert cal.p_lower("alphafold_db|very_low|long", 0.12, 0.10) == 0.04
    assert cal.p_hat("unknown", 1.0) is None and cal.p_lower("unknown|x|y", 0.5, 0.1) is None
    site = BUILDER.c2_artefact()
    assert site.p_hat("p2rank", 6.1) == 0.41 and site.p_lower("p2rank|E1|small", 0.41, 0.10) == 0.3


def test_the_registry_never_replaces_an_id_and_finds_by_estimand_and_curve():
    one, two = BUILDER.c1_artefact(), BUILDER.c2_artefact()
    registry = CalibratorRegistry([one, two])
    assert len(registry) == 2 and registry.ids() == sorted([one.calibration_id, two.calibration_id])
    with pytest.raises(ValueError):
        registry.register(one)
    assert registry.find("p_local_lddt_ge_tau", "alphafold_db").calibration_id == one.calibration_id
    assert registry.find("p_local_lddt_ge_tau", "esmfold") is None
    assert registry.find("p_true_ligand_site", "fpocket").calibration_id == two.calibration_id
    assert registry.get("missing") is None
