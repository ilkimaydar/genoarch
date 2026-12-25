"""Outlier tests against a reference cohort, tiers, findings and the contamination gate (S02 sections 4.6, 4.7 and 5)."""

import pytest
from genoarch_variants import (
    Declared,
    LabQc,
    QcThresholds,
    ReferenceSlices,
    conformal_p,
    holm_reject,
    min_reference_size,
    normalise_records,
    parse_vcf,
    run_s02,
)
from genoarch_variants.models import QcRow
from genoarch_variants.qc import TECHNICAL, QcReference, findings_from_rows, qc_rows_for_sample, tier_of_rows, worst_tier
from var_helpers import AT, EXAMPLES, bundle, make_vcf, run_example, snv_row

REFERENCE = ReferenceSlices.from_text((EXAMPLES / "synthetic_reference.tsv").read_text(encoding="utf-8"))
SEQ = REFERENCE.fetch("1", 1, 2400)
TRANSVERSION = {"A": "C", "G": "T", "C": "A", "T": "G"}
CALLER_HEADER = ["##source=SynCallerA v3.2.1", "##SYN_AlignerX=0.7.4"]  # the invented signature that gives the stratum caller SYN_CALLER_A
STRATUM = "WES|unassigned|SYN_CALLER_A"


def transversion_rows(n=90, dp=400):
    return [snv_row(p, SEQ[p - 1], TRANSVERSION[SEQ[p - 1]], dp=dp, ad=f"{dp // 2},{dp // 2}") for p in range(100, 100 + 3 * n, 3)]


def row(metric, state, **kw):
    return QcRow(metric=metric, value=1.0 if state != "unassessable" else None, state=state, **kw)


def full_rows(**states):
    return [
        row(m, states.get(m, "ok"))
        for m in ("titv", "het_hom_ratio", "indel_ratio", "f_roh", "variant_count", "mean_dp", "allele_balance_het", "contamination")
    ]


def test_minimum_reference_sizes_of_the_spec():
    assert min_reference_size(0.05, 8) == 159
    assert min_reference_size(0.01, 8) == 799
    assert min_reference_size(0.05, 1) == 19


def test_holm_step_down():
    assert holm_reject({"a": 0.001, "b": 0.02, "c": 0.5}, 0.05, 8) == {"a"}
    assert holm_reject({"a": 0.004, "b": 0.006}, 0.05, 8) == {"a", "b"}
    assert holm_reject({"a": 0.2}, 0.05, 8) == set()
    assert holm_reject({}, 0.05, 8) == set()


def test_conformal_p_is_the_split_conformal_rank_formula():
    reference = [float(i) for i in range(1, 200)]  # median 100
    assert conformal_p(100.0, reference) == pytest.approx(1.0)  # the median scores 0: every reference value scores at least as high, (1 + 199) / 200
    assert conformal_p(10_000.0, reference) == pytest.approx(1 / 200)
    assert conformal_p(-10_000.0, reference) == pytest.approx(1 / 200)
    assert 0 < conformal_p(130.0, reference) <= 1
    assert conformal_p(1.0, [5.0] * 10) is None  # no spread: a robust z is undefined


def test_a_small_stratum_is_unreferenced_with_the_needed_size_in_the_text():
    parsed = parse_vcf(make_vcf(transversion_rows(60, dp=40)))
    variants = normalise_records(parsed, build="GRCh38", reference=REFERENCE, th=QcThresholds()).variants
    small = QcReference(
        version="t",
        strata={
            STRATUM: {m: [float(i) for i in range(50)] for m in ("titv", "variant_count", "mean_dp", "allele_balance_het", "indel_ratio", "het_hom_ratio")}
        },
    )
    rows = qc_rows_for_sample(variants, "S1", stratum=STRATUM, reference=small, th=QcThresholds(), multi=False, attested_contamination=None)
    titv = next(r for r in rows if r.metric == "titv")
    assert titv.state == "unreferenced" and "at least 159" in titv.why and titv.n_ref == 50 and titv.p is None
    assert [r.metric for r in rows] == ["titv", "het_hom_ratio", "indel_ratio", "f_roh", "variant_count", "mean_dp", "allele_balance_het", "contamination"]


def test_f_roh_is_always_unassessable_in_this_release_so_tier_a_is_unreachable():
    run = run_example("synthetic_single_grch38.vcf")
    assert next(r for r in run.report.qc if r.metric == "f_roh").state == "unassessable"
    assert run.report.qc_tier == "B"


def test_tier_rules():
    assert tier_of_rows(full_rows(f_roh="ok"), build_verified=True, capped=False) == "A"
    assert tier_of_rows(full_rows(f_roh="unassessable"), build_verified=True, capped=False) == "B"
    assert tier_of_rows(full_rows(), build_verified=False, capped=False) == "B"
    assert tier_of_rows(full_rows(), build_verified=True, capped=True) == "B"
    assert tier_of_rows(full_rows(titv="flagged"), build_verified=True, capped=False) == "C"
    assert tier_of_rows(full_rows(titv="flagged", mean_dp="flagged"), build_verified=True, capped=False) is None
    # biology-sensitive checks never gate
    assert tier_of_rows(full_rows(het_hom_ratio="flagged", f_roh="flagged"), build_verified=True, capped=False) == "A"
    assert set(TECHNICAL) == {"titv", "indel_ratio", "variant_count", "mean_dp", "allele_balance_het"}


def test_biology_outliers_become_findings_and_do_not_block():
    found = findings_from_rows(full_rows(het_hom_ratio="flagged", f_roh="flagged", titv="flagged"))
    assert sorted(f.code for f in found) == ["F_ROH_OUTLIER", "HET_HOM_RATIO_OUTLIER"]
    assert all("does not block analysis" in f.text for f in found)


def test_worst_tier_over_samples():
    assert worst_tier(["A", "B"]) == "B" and worst_tier(["B", "C", "A"]) == "C" and worst_tier(["B", None]) is None and worst_tier([]) == "B"


def test_two_technical_failures_abstain_and_pass_nothing_on():
    declared = Declared(assay="WES", build="GRCh38")
    run = run_s02(make_vcf(transversion_rows(), extra_header=CALLER_HEADER), at=AT, run_id="run_q1", declared=declared, bundle=bundle())
    flagged = sorted(r.metric for r in run.report.qc if r.state == "flagged")
    assert run.report.verdict == "abstained" and run.variant_set is None
    assert run.report.abstentions[0].code == "QC_FAILED" and {"titv", "mean_dp"} <= set(flagged)
    assert run.report.abstentions[0].message.endswith("Nothing was sent off your device.")


def test_one_technical_failure_gives_tier_c_and_keeps_the_variants():
    rows = [snv_row(p, SEQ[p - 1], TRANSVERSION[SEQ[p - 1]], dp=42, ad="21,21") for p in range(100, 100 + 3 * 90, 3)]
    run = run_s02(make_vcf(rows, extra_header=CALLER_HEADER), at=AT, run_id="run_q2", declared=Declared(assay="WES", build="GRCh38"), bundle=bundle())
    flagged = [r.metric for r in run.report.qc if r.state == "flagged"]
    assert flagged == ["titv"] and run.report.verdict == "pass" and run.report.qc_tier == "C" and run.variant_set is not None


def test_contamination_above_the_cutoff_abstains_and_below_it_is_attested_only():
    high = run_example("synthetic_single_grch38.vcf", declared=Declared(assay="WES", lab_qc=LabQc(contamination=0.05)))
    assert high.report.verdict == "abstained" and high.report.abstentions[0].code == "CONTAMINATION" and high.variant_set is None
    assert high.report.abstentions[0].message.startswith("Estimated contamination is 5.0%, above the 3.0% limit.")
    low = run_example("synthetic_single_grch38.vcf", declared=Declared(assay="WES", lab_qc=LabQc(contamination=0.01)))
    row_ = next(r for r in low.report.qc if r.metric == "contamination")
    assert row_.state == "ok" and row_.stratum == "attested" and "never verified" in row_.why
    assert low.report.verdict == "pass"


def test_the_stratum_follows_the_declared_assay_and_the_caller_stamp():
    wes = run_example("synthetic_single_grch38.vcf")
    other = run_example("synthetic_single_grch38.vcf", declared=Declared(assay="WGS"))
    assert {r.stratum for r in wes.report.qc if r.stratum} == {STRATUM}
    assert all(r.state != "ok" for r in other.report.qc if r.metric in TECHNICAL)  # no WGS stratum exists in the synthetic cohort


def test_reference_loader_refuses_a_non_synthetic_cohort():
    with pytest.raises(ValueError):
        QcReference.from_text('{"version": "x", "strata": {}}')
