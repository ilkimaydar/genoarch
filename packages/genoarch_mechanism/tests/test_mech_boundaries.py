"""Section 4.5 and 4.6 numbers that the end-to-end tests reach at one point only: the 50-base window, the coverage floor of an implausible verdict
and the rule that a plausible verdict needs one family other than the network."""

import pytest
from genoarch_mechanism import S06Input, engine
from genoarch_mechanism.affected import AffectedSet
from genoarch_mechanism.engine import FamilyBuild, decide
from genoarch_mechanism.modules import eligible_for_variant_effect
from mech_helpers import gene_d_case, load_case, make_ctx, run, verdict_of

NONCODING = frozenset({"intron_variant"})


@pytest.mark.parametrize(("distance", "eligible"), [(None, False), (0, True), (50, True), (51, False)])
def test_a_coding_variant_is_eligible_only_within_fifty_bases_of_a_junction(distance, eligible):
    ok, _why = eligible_for_variant_effect("5-500000500-A-G", "missense_variant", distance, NONCODING)
    assert ok is eligible


@pytest.mark.parametrize(("coverage", "verdict"), [(0.79, "unassessable"), (0.8, "implausible")])
def test_an_implausible_verdict_needs_expression_coverage_of_at_least_point_eight(monkeypatch, coverage, verdict):
    monkeypatch.setattr(engine, "_coverage_of", lambda _expression: coverage)
    assert verdict_of(run(gene_d_case()), "GENE_D").verdict == verdict


def test_a_plausible_verdict_needs_a_family_other_than_the_network():
    case = load_case()
    case["params"]["min_families"] = 1
    inp = S06Input.model_validate(case)
    strong = {"llr": 6.0, "ci": (4.0, 8.0), "n_cal": 60, "bin_id": "bin-1", "evidence": [], "reason": None, "modules": []}
    aff = AffectedSet(tissues=(), cell_types=(), stage="childhood_onset", weights={}, coverage={}, mapping="exact", stratum=None, unmapped_terms=())
    network = FamilyBuild(name="network", **strong)
    alone = decide("GENE_A", {"network": network}, aff, inp, make_ctx(), {}, [])
    paired = decide("GENE_A", {"network": network, "expression": FamilyBuild(name="expression", **strong)}, aff, inp, make_ctx(), {}, [])
    assert alone.verdict == "unassessable" and paired.verdict == "plausible"
