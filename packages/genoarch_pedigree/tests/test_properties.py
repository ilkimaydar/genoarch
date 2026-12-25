"""Property tests (hypothesis, seeded by the profile in conftest): round trips, exact elimination against brute force, relabelling invariance, null
calibration and the monotone points rule. Every pedigree is synthetic."""
from __future__ import annotations

import math
import random

from genoarch_pedigree import Pedigree, parse_family, parse_ped, run, to_family, to_ped, validate
from genoarch_pedigree.calibration import calibration_summary, exact_distribution
from genoarch_pedigree.engine import LikelihoodEngine, Model, brute_force_likelihood
from genoarch_pedigree.rules import points_from_bf
from genoarch_pedigree.segregation import bayes_factor
from hypothesis import given
from hypothesis import strategies as st

from ._helpers import family_request, ped, person, random_pedigree

SEEDS = st.integers(min_value=0, max_value=10_000)
PROB = st.floats(min_value=1e-5, max_value=0.2, allow_nan=False)
PEN = st.tuples(st.floats(0.0, 0.2), st.floats(0.3, 1.0), st.floats(0.3, 1.0))


def small_family(rng: random.Random, statuses: str = "AN?") -> Pedigree:
    """Two founders and one to three children, one of whom may have a child with an in-marrying spouse: at most six people."""
    people = [person("a", sex="M", status=rng.choice(statuses)), person("b", sex="F", status=rng.choice(statuses))]
    for index in range(rng.randint(1, 3)):
        people.append(person(f"k{index}", "a", "b", rng.choice("MF"), rng.choice(statuses)))
    if len(people) < 5 and rng.random() < 0.5:
        people += [person("s", sex="F", status=rng.choice(statuses)), person("g", "k0", "s", rng.choice("MF"), rng.choice(statuses))]
    return ped(*people, proband=people[2].id)


@given(SEEDS)
def test_ped_and_family_round_trips_keep_every_person(seed) -> None:
    pedigree = random_pedigree(random.Random(seed))
    assert parse_ped(to_ped(pedigree)).pedigree.persons == pedigree.persons
    assert parse_family(to_family(pedigree)).pedigree.persons == pedigree.persons


@given(SEEDS)
def test_clean_random_pedigrees_have_no_error_findings(seed) -> None:
    assert [c for c in validate(random_pedigree(random.Random(seed))) if c.severity == "error"] == []


@given(SEEDS, PROB, PROB, PEN, st.sampled_from(["AD", "AR"]))
def test_elimination_equals_brute_force(seed, q, mu, pen, mode) -> None:
    rng = random.Random(seed)
    pedigree = small_family(rng)
    geno = {p.id: rng.choice(["ref", "het", "hom"]) for p in pedigree.persons if rng.random() < 0.5}
    model = Model(mode, q, mu, {"adult": pen})
    engine = LikelihoodEngine(pedigree, model)
    for phenotypes in (True, False):
        exact = engine.likelihood(geno, phenotypes=phenotypes)
        assert 0.0 <= exact <= 1.0 + 1e-12
        assert math.isclose(exact, brute_force_likelihood(pedigree, model, geno, phenotypes=phenotypes), rel_tol=1e-9, abs_tol=1e-300)


@given(SEEDS)
def test_the_factor_does_not_depend_on_ids_or_input_order(seed) -> None:
    rng = random.Random(seed)
    pedigree = small_family(rng, "AN")
    geno = {p.id: "het" for p in pedigree.persons[:3]}
    model = Model("AD", 1e-3, 1e-6, {"adult": (0.01, 0.9, 0.9)})
    base = bayes_factor(LikelihoodEngine(pedigree, model), geno, pedigree.proband).bf
    names = {p.id: f"x{index}" for index, p in enumerate(pedigree.persons)}
    renamed = [person(names[p.id], names.get(p.father), names.get(p.mother), p.sex, p.status) for p in pedigree.persons]
    rng.shuffle(renamed)
    other = ped(*renamed, proband=names[pedigree.proband])
    value = bayes_factor(LikelihoodEngine(other, model), {names[k]: v for k, v in geno.items()}, names[pedigree.proband]).bf
    assert math.isclose(base, value, rel_tol=1e-9)


@given(SEEDS, PROB, st.tuples(st.floats(0.001, 0.1), st.floats(0.4, 0.99)))
def test_the_expected_factor_under_the_neutral_model_is_one(seed, q, rates) -> None:
    rng = random.Random(seed)
    people = [person("a", sex="M"), person("b", sex="F")] + [person(f"k{i}", "a", "b", "U", rng.choice("AN")) for i in range(rng.randint(2, 3))]
    pedigree = ped(*people, proband="k0")
    model = Model("AD", q, 0.0, {"adult": (rates[0], rates[1], rates[1])})
    summary = calibration_summary(exact_distribution(LikelihoodEngine(pedigree, model), "k0", [p.id for p in people if p.id != "k0"][:3]))
    assert math.isclose(summary["E_null_bf"], 1.0, abs_tol=1e-9) and math.isclose(summary["sum_p0"], 1.0, abs_tol=1e-9)
    assert all(row["P_null_bf_ge_c"] <= row["markov_bound_1_over_c"] + 1e-12 for row in summary["table"])


@given(st.floats(1e-12, 1e12), st.floats(1e-12, 1e12))
def test_points_are_monotone_bounded_and_truncated_toward_zero(a, b) -> None:
    low, high = sorted((a, b))
    assert points_from_bf(low) <= points_from_bf(high)
    for value in (low, high):
        points = points_from_bf(value)
        assert -4.0 <= points <= 5.0
        assert abs(points) <= abs(max(-4.0, min(5.0, 8 * math.log(value) / math.log(350)))) + 1e-9


@given(SEEDS)
def test_a_run_is_deterministic_and_an_output_never_scores_and_abstains_at_once(seed) -> None:
    rng = random.Random(seed)
    pedigree = small_family(rng, "AN")
    geno = {p.id: rng.choice(["ref", "het", "het"]) for p in pedigree.persons if rng.random() < 0.7}
    request = family_request(pedigree, geno)
    first = run(request)
    assert first == run(request)
    assert not (first["abstentions"] and first["segregation"] and first["segregation"].get("status") == "OK")
    assert first["verdict"] in {"complete", "partial", "abstained"} and first["research_use_only"] is True
