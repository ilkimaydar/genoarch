"""The rule modules against the spec's reference rules (`s21_rules.py`, copied unchanged) and against their own stated edge cases (tasks B2, B7, B8,
B9, B10)."""

import importlib.util
import itertools
import math
from fractions import Fraction

import pytest
from conftest import SPEC_DIR
from genoarch_landscape import epidemiology, frame, maturity, stoprule
from genoarch_landscape.dated import parse_iso_date
from genoarch_landscape.vocab import CLASS_BOUNDS_PER_100K, EPI_CLASSES, STRATA

_SPEC = importlib.util.spec_from_file_location("s21_rules_reference", SPEC_DIR / "s21_rules.py")
R = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(R)


def test_constants_equal_the_reference_constants():
    from genoarch_landscape import vocab

    assert (vocab.PUBS_MIN, vocab.INDIVIDUALIZED_MAX, vocab.CLUSTER_MAX, vocab.DISCORDANCE_RATIO) == (
        R.PUBS_MIN,
        R.INDIVIDUALIZED_MAX,
        R.CLUSTER_MAX,
        R.DISCORDANCE_RATIO,
    )
    assert dict(CLASS_BOUNDS_PER_100K) == R.CLASS_BOUNDS_PER_100K
    assert set(vocab.THERAPY_KINDS) == R.THERAPY_KINDS
    assert vocab.RUNGS == R.RUNGS
    assert [s for s, _ in vocab.STRATUM_RULES] == [s for s, _, _ in R.STRATA]
    assert [r for _, r in vocab.STRATUM_RULES] == [r for _, r, _ in R.STRATA]


# ----- epidemiology ----------------------------------------------------------------------------------------------------------------------------


def _rows(spec_rows):
    return [{"class": klass, "validated": validated} for klass, validated in spec_rows]


def test_band_equals_the_reference_for_every_pair_of_classes_and_validation_flags():
    for left, right in itertools.product(EPI_CLASSES, repeat=2):
        for flags in itertools.product((True, False, None), repeat=2):
            rows = _rows(zip((left, right), flags))
            assert epidemiology.band(rows) == R.band(rows)


def test_band_edge_cases():
    assert epidemiology.band([]) is None
    assert epidemiology.band(_rows([("Unknown", True), ("Not yet documented", True)])) is None
    assert epidemiology.band(_rows([(">1/1,000", True)])) == {"low": 100.0, "high": None}  # open-ended, never a closed number
    assert epidemiology.band(_rows([("1-9/100,000", True), ("6-9/10,000", True)])) == {"low": 1.0, "high": 90.0}
    # validated rows win over unvalidated ones; with no validated row all rows count
    assert epidemiology.band(_rows([("1-9/100,000", True), ("6-9/10,000", False)])) == {"low": 1.0, "high": 9.0}
    assert epidemiology.band(_rows([("1-9/100,000", False), ("6-9/10,000", False)])) == {"low": 1.0, "high": 90.0}
    assert epidemiology.band(_rows([("1-9/100,000", True), ("Unknown", True)])) == {"low": 1.0, "high": 9.0}  # a row without bounds adds nothing


def test_band_is_never_a_single_point_unless_the_class_is():
    for klass, (low, high) in CLASS_BOUNDS_PER_100K.items():
        out = epidemiology.band(_rows([(klass, True)]))
        assert out == {"low": low, "high": high}
        assert high is None or low < high


@pytest.mark.parametrize("pubmed,ot", [(None, 5), (5, None), (None, None), (0, 0), (1, 5), (1, 6), (6, 1), (5, 1), (100, 100), (0, 6), (6, 0), (0, 5)])
def test_discordance_equals_the_reference(pubmed, ot):
    assert epidemiology.discordant(pubmed, ot) == R.discordant(pubmed, ot)


def test_discordance_boundary_is_strictly_greater_than_five():
    assert epidemiology.discordant(10, 50) is False  # a ratio of exactly 5 is not discordant
    assert epidemiology.discordant(10, 51) is True
    assert epidemiology.discordant(51, 10) is True
    assert epidemiology.discordant(None, 10) is None  # a missing count is not a verdict


# ----- stop rule -------------------------------------------------------------------------------------------------------------------------------


def test_stop_rule_equals_the_reference_for_every_combination():
    for mapping, therapy in itertools.product(
        ("exact", "broader", "narrower", "ambiguous", "none"),
        (None, "THERAPY_FOUND", "NO_THERAPY_FOUND_IN_SCOPE", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT"),
    ):
        assert stoprule.stop_rule(mapping, therapy) == R.stop_rule(mapping, therapy)


def test_stop_rule_named_cases():
    assert stoprule.stop_rule("exact", "NO_THERAPY_FOUND_IN_SCOPE") == ("proceed", [])
    assert stoprule.stop_rule("exact", "THERAPY_FOUND") == ("proceed_with_context", ["THERAPY_RECORDED"])
    assert stoprule.stop_rule("broader", "THERAPY_FOUND") == ("proceed_with_context", ["THERAPY_RECORDED", "MAPPING_NOT_EXACT"])
    assert stoprule.stop_rule("ambiguous", "THERAPY_FOUND") == ("stop_for_review", ["AMBIGUOUS_MAPPING"])  # a found therapy never rescues an ambiguous mapping
    assert stoprule.stop_rule("none", None) == ("stop_for_review", ["OUT_OF_DOMAIN"])


# ----- frame -----------------------------------------------------------------------------------------------------------------------------------


def test_group_definition_equals_the_reference():
    for supported in ([], ["allele_selective_reduction"], ["gene_replacement"], ["allele_selective_reduction", "gene_replacement"], ["a", "b"]):
        assert frame.group_definition(supported) == R.group_definition(supported)
    assert frame.group_definition(()) is None


def test_frame_label_equals_the_reference_over_counts():
    for group in (None, "variant", "mechanism_group"):
        for n_variant, n_group in itertools.product([None] + list(range(0, 14)), [None, 0, 1, 2, 3, 9, 10, 25]):
            assert frame.classify(group, n_variant, n_group) == R.frame(group, n_variant, n_group)


def test_frame_thresholds_and_absence_wording():
    assert frame.classify("variant", 0, None) == ("individualized", "F1.few_observations", "absence_in_scope")
    assert frame.classify("variant", 2, None)[0] == "individualized"
    assert frame.classify("variant", 3, None)[0] == "cluster"
    assert frame.classify("variant", 9, None)[0] == "cluster"
    assert frame.classify("variant", 10, None)[0] == "broader"
    assert frame.classify("mechanism_group", 99, 4)[0] == "cluster"  # the group count is used for a mechanism group, never the variant count
    assert frame.classify(None, 1, 1) == ("not_assessable", "F0.no_count", "no_count")
    assert frame.classify("variant", None, 3) == ("not_assessable", "F0.no_count", "no_count")


def _row(rid, variant, consequence, classification):
    return frame.GeneListRow(rid, variant, consequence, classification)


def test_gene_list_join_counts_exact_variant_and_distinct_group_variants():
    rows = [
        _row("r1", "V1", "missense", "pathogenic"),
        _row("r2", "V1", "missense", "pathogenic"),
        _row("r3", "V2", "missense", "likely_pathogenic"),
        _row("r4", "V3", "missense", "uncertain_significance"),
        _row("r5", "V4", "nonsense", "pathogenic"),
        _row("r6", "V2", "missense", "pathogenic"),
    ]
    joined = frame.join_gene_list(rows, "V1", "missense")
    assert joined.n_variant_observations == 2  # two records of the exact variant
    assert joined.n_group_variants == 2  # V1 and V2 are the distinct pathogenic or likely pathogenic missense variants; V3 is uncertain, V4 is nonsense
    assert frame.join_gene_list([], "V1", "missense") == frame.JoinResult(0, 0)
    assert frame.join_gene_list(rows, "V9", "frameshift") == frame.JoinResult(0, 0)


# ----- maturity --------------------------------------------------------------------------------------------------------------------------------


def _facts(n_pubmed, gene, trials, designations, therapy, statuses):
    return maturity.MaturityFacts(n_pubmed, gene, trials, designations, therapy, statuses)


def _reference_output(n_pubmed, gene, trials, designations, therapy, lit, trial_status, des_status, therapy_status):
    return {
        "designations": {"us": {"status": des_status, "match_level_counts": {"M1": designations, "M2": 0, "M3": 0}}, "eu": {"status": "NOT_ASSESSED_LICENCE"}},
        "trials": {"status": trial_status, "by_key": [{"kind": "disease_terms", "n_interventional": trials}, {"kind": "gene_symbol", "n_interventional": 7}]},
        "literature": {"status": lit, "n_pubmed_tiab": n_pubmed},
        "maturity": {"inputs": {"orphanet_gene_association": gene}},
        "therapy_triage": {"status": therapy_status, "rows": [{"match_level": "M1", "kind": "approved_product_us"}] * therapy},
    }


def test_assess_equals_the_reference_over_a_grid():
    statuses = ("ASSESSED", "NOT_ASSESSED_ERROR")
    therapy_statuses = ("THERAPY_FOUND", "NO_THERAPY_FOUND_IN_SCOPE", "NOT_ASSESSED_LICENCE")
    n = 0
    for pub, gene, trials, des, ther in itertools.product((0, 4, 5, 90), (True, False), (0, 2), (0, 1), (0, 1)):
        for lit, trial_status, des_status, therapy_status in itertools.product(statuses, statuses, statuses, therapy_statuses):
            if (therapy_status == "THERAPY_FOUND") != (ther > 0):
                continue
            # a component that was not assessed carries no counts (rule S21-O-13), so its stored count is null or absent
            stored = (pub if lit == "ASSESSED" else None, trials if trial_status == "ASSESSED" else 0, des if des_status == "ASSESSED" else 0)
            ref = R.maturity(_reference_output(stored[0], gene, stored[1], stored[2], ther, lit, trial_status, des_status, therapy_status))
            mine = maturity.assess(_facts(stored[0] or 0, gene, stored[1], stored[2], ther, (lit, trial_status, des_status, therapy_status)))
            assert {k: mine[k] for k in ref} == ref
            n += 1
    assert n > 500


def test_unknown_gene_association_marks_the_floor_unless_k4():
    # deviation from the reference rule (see maturity.assess): the unknown Orphanet association feeds K1, so a stratum below K4 is a floor
    complete = ("ASSESSED", "ASSESSED", "ASSESSED", "NO_THERAPY_FOUND_IN_SCOPE")
    assert maturity.assess(_facts(0, None, 0, 0, 0, complete))["floor_only"] is True
    assert maturity.assess(_facts(0, False, 0, 0, 0, complete))["floor_only"] is False
    assert maturity.assess(_facts(0, None, 0, 0, 1, complete[:3] + ("THERAPY_FOUND",)))["floor_only"] is False  # K4 cannot be raised


def test_off_sequence_examples():
    complete = ("ASSESSED", "ASSESSED", "ASSESSED", "THERAPY_FOUND")
    got = maturity.assess(_facts(0, False, 0, 0, 1, complete))
    assert got["stratum"] == "K4" and got["off_sequence"] is True  # a therapy record with no literature and no trial
    clean = maturity.assess(_facts(9, False, 1, 1, 1, complete))
    assert clean["off_sequence"] is False
    assert maturity.assess(_facts(0, False, 0, 0, 0, ("ASSESSED",) * 3 + ("NO_THERAPY_FOUND_IN_SCOPE",)))["stratum"] == "K0"


def test_stratum_for_the_spec_example_outputs(spec):
    for raw in spec["landscape"]["outputs"]:
        if raw["status"] != "SUCCEEDED":
            continue
        want = R.maturity(raw)
        from genoarch_landscape.models import LandscapeOutput

        got = maturity.assess(maturity.facts_from_output(LandscapeOutput.model_validate(raw)))
        assert {k: got[k] for k in want} == want
        assert (raw["maturity"]["stratum"], raw["maturity"]["off_sequence"], raw["maturity"]["floor_only"]) == (
            want["stratum"],
            want["off_sequence"],
            want["floor_only"],
        )


@pytest.mark.parametrize("alpha,expected", [("0.10", 9), ("0.05", 19), ("0.2", 4), ("0.5", 1), ("0.3", 3), ("0.25", 3), ("0.01", 99), (0.1, 9)])
def test_min_cases_is_ceil_of_inverse_alpha_minus_one(alpha, expected):
    assert maturity.min_cases(alpha) == expected


@pytest.mark.parametrize("alpha", ["0", "1", "-0.1", "1.5", "0.0", "1.0"])
def test_min_cases_rejects_alpha_outside_the_open_interval(alpha):
    with pytest.raises(ValueError):
        maturity.min_cases(alpha)


def test_min_cases_is_exact_for_every_two_digit_alpha():
    for hundredths in range(1, 100):
        alpha = Fraction(hundredths, 100)
        assert maturity.min_cases(f"{hundredths / 100:.2f}") == math.ceil(1 / alpha) - 1


def test_merge_sparse_strata_walks_down_and_keeps_the_total():
    plan = maturity.merge_sparse_strata({"K4": 3, "K3": 2, "K2": 20, "K1": 0, "K0": 50})
    assert plan.minimum == 9
    assert plan.into == {"K4": "K2", "K3": "K2", "K2": "K2", "K1": "K0", "K0": "K0"}
    assert plan.merged_counts["K2"] == 25 and plan.merged_counts["K0"] == 50
    assert plan.below_minimum == ()
    assert sum(plan.merged_counts.values()) == 75


def test_merge_chain_and_the_lowest_stratum_that_stays_too_small():
    plan = maturity.merge_sparse_strata({"K4": 4, "K3": 4, "K2": 4, "K1": 4, "K0": 4})
    # K4 (4) joins K3 (8), which joins K2 (12, enough to stand); K1 (4) joins K0 (8, too small and nothing lower to join)
    assert plan.into == {"K4": "K2", "K3": "K2", "K2": "K2", "K1": "K0", "K0": "K0"}
    assert (plan.merged_counts["K2"], plan.merged_counts["K0"]) == (12, 8)
    assert plan.below_minimum == ("K0",)
    small = maturity.merge_sparse_strata({"K0": 2})
    assert small.below_minimum == ("K0",)  # nothing lower to merge into; the downstream stage must decide (UNVERIFIED)
    assert maturity.merge_sparse_strata({}, "0.5").minimum == 1


def test_merge_rejects_negative_counts_and_uses_the_given_alpha():
    with pytest.raises(ValueError):
        maturity.merge_sparse_strata({"K4": -1})
    assert maturity.merge_sparse_strata({"K4": 5, "K3": 0}, "0.5").into["K4"] == "K4"  # a minimum of 1 lets 5 cases stand
    small = maturity.merge_sparse_strata({"K4": 5, "K3": 0}, "0.10")  # a minimum of 9 sends the 5 cases all the way down
    assert small.into["K4"] == "K0" and small.merged_counts["K0"] == 5 and small.below_minimum == ("K0",)


def test_merge_properties_with_random_counts():
    hypothesis = pytest.importorskip("hypothesis")
    st = pytest.importorskip("hypothesis.strategies")

    @hypothesis.given(st.fixed_dictionaries({k: st.integers(0, 40) for k in STRATA}), st.sampled_from(["0.05", "0.10", "0.20", "0.50"]))
    @hypothesis.settings(max_examples=60, deadline=None, database=None)
    def check(counts, alpha):
        plan = maturity.merge_sparse_strata(counts, alpha)
        assert sum(plan.merged_counts.values()) == sum(counts.values())  # merging moves cases, never creates or drops them
        for name in STRATA:
            assert STRATA.index(plan.into[name]) <= STRATA.index(name)  # only downwards
            assert plan.into[plan.into[name]] == plan.into[name]
        for name, count in plan.merged_counts.items():
            assert count == 0 or count >= plan.minimum or name in plan.below_minimum

    check()


def test_parse_iso_date_is_strict():
    assert parse_iso_date("2026-12-25").isoformat() == "2026-12-25"
    for bad in ("2026-13-01", "2026-1-1", "26-12-25", "2026-12-25T00:00:00Z", "", "2026-02-30"):
        with pytest.raises(ValueError):
            parse_iso_date(bad)
