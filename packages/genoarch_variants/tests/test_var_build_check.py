"""Genome-build detection (S02 sections 4.3 and 5): the exact binomial test, the n_min table, and every outcome of the decision."""

import json
import math
from pathlib import Path

import pytest
from genoarch_variants import Declared, binom_cdf, binom_sf, decide_build, n_min_table, round_sig, run_s02
from genoarch_variants.build_check import BuildTest, accepted_max
from genoarch_variants.models import BuildDesign, BuildEvidence, QcThresholds
from var_helpers import AT, EXAMPLES, TRIO, bundle, make_vcf, panel_vcf, snv_row

SPEC = EXAMPLES / "spec_copies" / "S02"


def brute_sf(n, k, p):
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))


@pytest.mark.parametrize("n", [1, 2, 3, 5, 10, 25])
@pytest.mark.parametrize("p", [0.005, 0.02, 0.05, 0.5])
def test_binomial_tails_match_brute_force(n, p):
    for k in range(0, n + 2):
        assert binom_sf(n, k, p) == pytest.approx(brute_sf(n, k, p), rel=1e-9, abs=1e-15)
        assert binom_cdf(n, k, p) == pytest.approx(sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(0, min(k, n) + 1)), rel=1e-9, abs=1e-15)


def test_n_min_table_reproduces_the_six_cells_of_the_spec():
    """S02 section 5: (eps0, p_cap) -> (n_min, accepted mismatches) at alpha = beta = 1e-6."""
    expected = {(0.005, 0.5): 40, (0.02, 0.5): 49, (0.05, 0.5): 70}
    for (eps0, cap), n_min in expected.items():
        assert n_min_table(eps0, cap)[0] == n_min
    assert [n_min_table(e, 0.5)[0] for e in (0.005, 0.02, 0.05)] == [40, 49, 70]
    assert [n_min_table(e, 0.5)[1] for e in (0.005, 0.02, 0.05)] == [5, 8, 15]
    assert [n_min_table(e, 0.7)[0] for e in (0.005, 0.02, 0.05)] == [80, 113, 180]
    assert [n_min_table(e, 0.7)[1] for e in (0.005, 0.02, 0.05)] == [6, 12, 26]


def test_p_reject_values_of_the_spec_worked_example():
    assert round_sig(binom_sf(3, 2, 0.02)) == 0.00118
    assert round_sig(binom_sf(4, 3, 0.02)) == 3.15e-05
    assert round_sig(binom_sf(5, 4, 0.02)) == 7.87e-07
    assert binom_sf(612, 3, 0.02) == pytest.approx(1.0, abs=1e-3)
    assert round_sig(binom_sf(598, 4, 0.02)) == 0.998


def test_accepted_max_is_the_largest_mismatch_count_that_is_not_rejected():
    n = 100
    m = accepted_max(n, 0.02, 1e-6)
    assert binom_sf(n, m, 0.02) > 1e-6 >= binom_sf(n, m + 1, 0.02)


def test_the_spec_example_numbers_are_consistent_with_the_engine():
    """Every evidence cell of both S02 example copies is reproduced by the exact test at eps0 0.02 (three significant digits)."""
    names = ["S02_worked_example.synthetic.json", "S02_abstention_build_conflict.synthetic.json"]
    for name in names:
        data = json.loads((SPEC / name).read_text(encoding="utf-8"))
        assert data["synthetic"] is True
        for build, item in data["build"]["evidence"].items():
            assert round_sig(binom_sf(item["hits"], item["mismatches"], 0.02)) == pytest.approx(item["p_reject"], rel=1e-9), (name, build)
            assert item["supported"] == (item["hits"] >= 49 and binom_sf(item["hits"], item["mismatches"], 0.02) > 1e-6), (name, build)


def test_a_clean_file_is_determined_and_verified():
    run = run_s02(panel_vcf("GRCh38", 60, mismatches=1), at=AT, run_id="run_b1", declared=Declared(assay="WES"), bundle=bundle())
    b = run.report.build
    assert run.report.verdict == "pass" and b.determined == "GRCh38" and b.verified is True and b.header_agrees is True
    assert b.evidence["GRCh38"].supported is True and b.design.n_min == 49


def test_a_file_with_a_rewritten_header_is_a_conflict_with_the_exact_message():
    run = run_s02(panel_vcf("GRCh37", 60, header_build="GRCh38"), at=AT, run_id="run_b2", declared=Declared(assay="WES"), bundle=bundle())
    assert run.report.verdict == "abstained" and run.variant_set is None
    [record] = run.report.abstentions
    assert record.code == "BUILD_CONFLICT"
    assert record.message.startswith("The file says GRCh38, but its reference alleles match GRCh37 (60 of 60 panel positions)")
    assert record.message.endswith("Nothing was sent off your device.")
    assert run.report.permits == {} and run.report.build.determined is None and run.report.build.verified is False


def test_a_declaration_that_contradicts_the_content_is_a_conflict_too():
    run = run_s02(panel_vcf("GRCh38", 60), at=AT, run_id="run_b3", declared=Declared(assay="WES", build="GRCh37"), bundle=bundle())
    assert run.report.abstentions[0].code == "BUILD_CONFLICT" and run.report.build.declared_from == "declaration"


def test_too_few_panel_sites_leave_the_build_undetermined_with_a_computed_number():
    run = run_s02(panel_vcf("GRCh38", 20), at=AT, run_id="run_b4", declared=Declared(assay="WES"), bundle=bundle())
    # S02 section 4.3 and 5: the header agrees but is not a declaration, and 20 < n_min, so the run abstains with the computed shortfall (49 - 20)
    [record] = run.report.abstentions
    assert run.report.verdict == "abstained" and record.code == "BUILD_UNDETERMINED" and "20 of at least 49" in record.message
    assert 29.0 in [item.quantity for item in record.resolves_with]
    assert run.report.build.determined is None and run.report.build.verified is False and run.variant_set is None


def test_the_same_few_sites_with_a_declared_build_pass_unverified_and_capped():
    run = run_s02(panel_vcf("GRCh38", 20), at=AT, run_id="run_b4d", declared=Declared(assay="WES", build="GRCh38"), bundle=bundle())
    assert run.report.verdict == "pass" and run.report.build.verified is False and run.report.build.determined == "GRCh38" and run.report.qc_tier in ("B", "C")


def test_no_header_no_declaration_and_too_few_sites_abstains_with_build_undetermined():
    text = make_vcf([snv_row(100, "G", "A"), snv_row(110, "C", "T")], contig_lengths=())
    run = run_s02(text, at=AT, run_id="run_b5", declared=Declared(assay="WES"), bundle=bundle())
    [record] = run.report.abstentions
    assert record.code == "BUILD_UNDETERMINED" and "at least 49" in record.message and record.message.endswith("Nothing was sent off your device.")
    assert 47.0 in [item.quantity for item in record.resolves_with]  # n_min 49 minus the 2 panel sites that matched


def test_chm13_is_detected_and_then_abstains_as_unsupported():
    run = run_s02(panel_vcf("CHM13", 60), at=AT, run_id="run_b6", declared=Declared(assay="WES"), bundle=bundle())
    assert run.report.verdict == "abstained" and run.report.abstentions[0].code == "BUILD_UNDETERMINED"
    assert "CHM13" in run.report.abstentions[0].message and run.report.build.determined == "CHM13"


def test_without_a_panel_the_declared_build_is_a_hypothesis():
    run = run_s02(panel_vcf("GRCh38", 60), at=AT, run_id="run_b7", declared=Declared(assay="WES"), bundle=bundle(panel=False))
    assert run.report.verdict == "pass" and run.report.build.verified is False and run.report.qc_tier != "A"


def test_decide_build_unit_cases():
    design = BuildDesign(eps0=0.02, alpha=1e-6, n_min=49)

    def ev(hits, mism, p, ok):
        return BuildEvidence(hits=hits, mismatches=mism, p_reject=p, supported=ok)

    only37 = BuildTest(design, {"GRCh37": ev(60, 0, 1.0, True), "GRCh38": ev(2, 2, 0.0004, False), "CHM13": ev(0, 0, 1.0, False)}, ("GRCh37",))
    assert decide_build(only37, header_build="GRCh37", declared_build=None).outcome == "determined"
    assert decide_build(only37, header_build="GRCh38", declared_build=None).outcome == "conflict"
    assert decide_build(only37, header_build=None, declared_build="GRCh38").outcome == "conflict"
    both = BuildTest(design, {"GRCh37": ev(60, 0, 1.0, True), "GRCh38": ev(60, 0, 1.0, True), "CHM13": ev(0, 0, 1.0, False)}, ("GRCh37", "GRCh38"))
    assert decide_build(both, header_build="GRCh37", declared_build=None).outcome == "undetermined"
    none_ok = BuildTest(design, {"GRCh37": ev(5, 5, 1e-8, False), "GRCh38": ev(5, 5, 1e-8, False), "CHM13": ev(0, 0, 1.0, False)}, ())
    assert decide_build(none_ok, header_build="GRCh38", declared_build=None).outcome == "undetermined"
    assert decide_build(None, header_build="GRCh38", declared_build=None).outcome == "declared_unverified"
    assert decide_build(None, header_build=None, declared_build=None).outcome == "undetermined"
    assert decide_build(None, header_build="CHM13", declared_build=None).outcome == "unsupported"


def test_a_file_with_only_a_header_cannot_pass_on_its_contig_lengths():
    """S02 section 4.3: with a panel and no declared build, a header-only file has no evidence for any build and abstains."""
    run = run_s02(make_vcf([]), at=AT, run_id="run_b8", declared=Declared(assay="WES"), bundle=bundle())
    assert run.report.verdict == "abstained" and run.report.abstentions[0].code == "BUILD_UNDETERMINED"
    assert "too few panel sites matched (0 of at least 49)" in run.report.abstentions[0].message
    assert run.report.build.determined is None and run.report.build.verified is False and run.report.permits == {}
    design = BuildDesign(eps0=0.02, alpha=1e-6, n_min=49)
    empty = BuildTest(design, {b: BuildEvidence(hits=0, mismatches=0, p_reject=1.0, supported=False) for b in ("GRCh37", "GRCh38", "CHM13")}, ())
    assert decide_build(empty, header_build="GRCh38", declared_build=None).outcome == "undetermined"
    assert decide_build(empty, header_build=None, declared_build="GRCh38").outcome == "declared_unverified"


def test_thresholds_are_named_and_versioned_and_change_the_design():
    default = QcThresholds()
    assert default.name == "s02-r1-defaults" and default.version == "0.1.0"
    stricter = QcThresholds(eps0=0.05)
    assert n_min_table(stricter.eps0, stricter.p_cap)[0] == 70


def test_trio_example_helpers_are_importable():
    assert len(TRIO) == 3 and Path(EXAMPLES / "synthetic_panel.tsv").exists()
