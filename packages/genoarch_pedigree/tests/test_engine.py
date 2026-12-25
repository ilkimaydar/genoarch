"""S16-05 (Python engine): known answers (AT-1), elimination against brute force on a loop (AT-2), twins, X-linked, limits and model checks."""
from __future__ import annotations

import time

import pytest
from genoarch_pedigree import EngineLimitError, S16InputError, validate
from genoarch_pedigree import engine as engine_module
from genoarch_pedigree.engine import DEFAULT_PEN, LikelihoodEngine, Model, brute_force_likelihood, check_model
from genoarch_pedigree.segregation import bayes_factor

from ._helpers import ped, person, syn_pedigree

PEN = {"adult": (0.01, 0.9, 0.9)}


def sibship(k: int, parents_status: str = "?", child_status: str = "A", sex: str = "U"):
    """Parents 1 and 2 (status unknown) and k children 3, 4, ... (the construction of the spec reference's `nuclear`)."""
    people = [person("1", sex="M", status=parents_status), person("2", sex="F", status=parents_status)]
    people += [person(str(3 + i), "1", "2", sex, child_status) for i in range(k)]
    return ped(*people, proband="3")


def bf_of(pedigree, model, geno, proband="3"):
    return bayes_factor(LikelihoodEngine(pedigree, model), geno, proband).bf


def test_published_known_answer_four_affected_carrier_brothers() -> None:
    """The README example of the segregation package of the S16 reference list: FLB 7.732161 (S16 section 5, AT-1)."""
    value = bf_of(sibship(4), Model("AD", 1e-4, 0.0, PEN), {i: "het" for i in "3456"})
    assert abs(value - 7.732161) < 1e-5
    assert value == pytest.approx(7.732161224839481, rel=1e-12)


def test_bayes_factor_is_two_to_the_number_of_informative_meioses() -> None:
    errors = []
    for m in range(1, 6):
        value = bf_of(sibship(m + 1), Model("AD", 1e-8, 0.0, {"adult": (0.0, 1.0, 1.0)}), {str(3 + i): "het" for i in range(m + 1)})
        errors.append(abs(value / 2**m - 1))
    assert max(errors) < 1e-5  # the spec observed 3.8e-7


def test_recessive_siblings_give_four_to_the_m() -> None:
    errors = []
    for m in range(1, 4):
        value = bf_of(sibship(m + 1), Model("AR", 1e-7, 0.0, {"adult": (0.0, 0.0, 1.0)}), {str(3 + i): "hom" for i in range(m + 1)})
        errors.append(abs(value / 4**m - 1))
    assert max(errors) < 1e-5  # the spec observed 1.4e-6


def test_x_linked_affected_brother_gives_two() -> None:
    pedigree = ped(person("1", sex="M"), person("2", sex="F"), person("3", "1", "2", "M", "A"), person("4", "1", "2", "M", "A"), proband="3")
    model = Model("XL", 1e-6, 0.0, {"adult": {"M": (0.0, 1.0, 1.0), "F": (0.0, 0.0, 1.0)}})
    assert abs(bf_of(pedigree, model, {"3": "hemi", "4": "hemi"}) - 2) < 1e-4


def looped():
    """The spec reference's first-cousin loop (a consanguineous mating)."""
    return ped(
        person("g1", sex="M"), person("g2", sex="F"), person("a", "g1", "g2", "M", "N"), person("b", "g1", "g2", "F", "A"),
        person("w1", sex="F"), person("w2", sex="M"),
        person("c", "a", "w1", "F", "A"), person("d", "w2", "b", "M", "?"), person("e", "d", "c", "F", "A"), proband="e",
    )


def test_elimination_equals_brute_force_on_a_loop() -> None:
    """AT-2: the spec observed 8.9e-16."""
    pedigree, geno = looped(), {"e": "het", "b": "het", "a": "ref"}
    model = Model("AD", 0.05, 1e-3, {"adult": (0.02, 0.8, 0.8)})
    engine = LikelihoodEngine(pedigree, model)
    for phenotypes in (True, False):
        assert engine.likelihood(geno, phenotypes=phenotypes) == pytest.approx(brute_force_likelihood(pedigree, model, geno, phenotypes=phenotypes), rel=1e-9)
    assert {"I_PEDIGREE_LOOP", "I_CONSANGUINEOUS_MATING"} <= {c.code for c in validate(pedigree)}


@pytest.mark.parametrize("mode, pen", [("AR", {"adult": (0.01, 0.01, 0.9)}), ("XL", DEFAULT_PEN["XL"])])
def test_elimination_equals_brute_force_for_other_modes(mode, pen) -> None:
    pedigree = syn_pedigree()
    model = Model(mode, 0.02, 1e-4, pen)
    geno = {"S3": "het", "S6": "het", "S2": "het"} if mode == "AR" else {"S2": "het", "S6": "het", "S4": "hemi", "S3": "het"}
    engine = LikelihoodEngine(pedigree, model)
    assert engine.likelihood(geno) == pytest.approx(brute_force_likelihood(pedigree, model, geno), rel=1e-9)


def test_monozygotic_twins_add_no_meiosis() -> None:
    base = ped(person("1", sex="M"), person("2", sex="F"), person("3", "1", "2", "U", "A"), person("4", "1", "2", "U", "A"), proband="3")
    twins = ped(*base.persons[:3], person("4", "1", "2", "U", "A", mz_twin_of="3"), proband="3")
    model = Model("AD", 1e-6, 0.0, {"adult": (0.0, 1.0, 1.0)})
    geno = {"3": "het", "4": "het"}
    assert abs(bf_of(base, model, geno) - 2) < 1e-4 and abs(bf_of(twins, model, geno) - 1) < 1e-4


def test_an_unlisted_parent_gets_a_phantom_founder() -> None:
    one_parent = ped(person("1", sex="M", status="A"), person("3", "1", None, "F", "A"), person("4", "1", None, "M", "A"), proband="3")
    value = bf_of(one_parent, Model("AD", 1e-4, 0.0, PEN), {"3": "het", "4": "het", "1": "het"})
    assert value > 1.0


def test_marginal_genotype_probability_is_hardy_weinberg_when_there_is_no_new_mutation() -> None:
    q = 0.02
    engine = LikelihoodEngine(syn_pedigree(), Model("AD", q, 0.0, PEN))
    for pid in ("S1", "S6"):
        assert engine.likelihood({pid: "het"}, phenotypes=False) == pytest.approx(2 * q * (1 - q), rel=1e-9)
        assert engine.likelihood({pid: "hom"}, phenotypes=False) == pytest.approx(q * q, rel=1e-9)


def test_likelihood_is_deterministic_and_fast() -> None:
    engine = LikelihoodEngine(syn_pedigree(), Model("AD", 1e-4, 1e-8, PEN))
    geno = {"S2": "het", "S3": "het", "S6": "het", "S4": "ref"}
    first = engine.likelihood(geno)
    start = time.perf_counter()
    for _ in range(200):
        assert engine.likelihood(geno) == first
    assert time.perf_counter() - start < 10.0


def test_impossible_genotype_has_zero_likelihood() -> None:
    engine = LikelihoodEngine(sibship(2), Model("AD", 1e-4, 0.0, PEN))
    assert engine.likelihood({"1": "hom", "3": "ref"}) == 0.0
    assert bayes_factor(engine, {"1": "hom", "3": "ref"}, "3").status == "IMPOSSIBLE_UNDER_MODEL"


def test_a_pedigree_that_needs_too_wide_a_factor_raises_the_engine_limit(monkeypatch) -> None:
    monkeypatch.setattr(engine_module, "MAX_ELIMINATION_SCOPE", 2)
    with pytest.raises(EngineLimitError):
        LikelihoodEngine(syn_pedigree(), Model("AD", 1e-4, 1e-8, PEN))


@pytest.mark.parametrize(
    "model, path",
    [
        (Model("MT", 1e-4, 0.0, PEN), "mode"), (Model("AD", 0.0, 0.0, PEN), "q"), (Model("AD", 1.0, 0.0, PEN), "q"), (Model("AD", "x", 0.0, PEN), "q"),
        (Model("AD", 1e-4, -1e-9, PEN), "mu"), (Model("AD", 1e-4, 1.0, PEN), "mu"), (Model("AD", 1e-4, 0.0, {}), "pen"), (Model("AD", 1e-4, 0.0, "x"), "pen"),
        (Model("AD", 1e-4, 0.0, {"adult": (0.1, 0.9)}), "pen.adult"), (Model("AD", 1e-4, 0.0, {"adult": (0.1, 0.9, 1.5)}), "pen.adult"),
        (Model("AD", 1e-4, 0.0, {"adult": (0.1, True, 0.9)}), "pen.adult"), (Model("XL", 1e-4, 0.0, {"adult": (0.1, 0.9, 0.9)}), "pen.adult"),
    ],
)
def test_check_model_refuses_numbers_that_are_not_probabilities(model, path) -> None:
    with pytest.raises(S16InputError) as error:
        check_model(model)
    assert error.value.code == "E_MODEL" and error.value.path == path


def test_default_models_pass_their_own_check() -> None:
    for mode, pen in DEFAULT_PEN.items():
        check_model(Model(mode, 1e-4, 1e-8, pen))
