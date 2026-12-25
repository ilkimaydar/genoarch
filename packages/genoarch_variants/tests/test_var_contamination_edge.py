"""VER11-024: the contamination cutoff sits at the run level, and its edge is pinned.

The cutoff is 0.03 (3 percent). A value of exactly 0.03 passes; a value above it abstains with CONTAMINATION. `tier_of_rows` alone does not read the
contamination row (the docstring says so): the pipeline applies the cutoff before the tier. Every input is SYNTHETIC.
"""

from genoarch_variants import Declared, LabQc, QcThresholds
from genoarch_variants.models import QcRow
from genoarch_variants.qc import tier_of_rows
from var_helpers import run_example


def contamination_run(value):
    return run_example("synthetic_single_grch38.vcf", declared=Declared(assay="WES", lab_qc=LabQc(contamination=value)))


def test_the_default_cutoff_is_three_percent():
    assert QcThresholds().contamination_cutoff == 0.03


def test_a_value_equal_to_the_cutoff_passes_and_is_attested_only():
    run = contamination_run(0.03)
    row = next(r for r in run.report.qc if r.metric == "contamination")
    assert row.state == "ok" and row.stratum == "attested"
    assert run.report.verdict == "pass" and run.variant_set is not None and run.report.abstentions == []


def test_a_value_just_above_the_cutoff_abstains_with_the_contamination_code_and_the_fixed_text():
    run = contamination_run(0.031)
    assert run.report.verdict == "abstained" and run.report.qc_tier is None and run.variant_set is None
    assert [a.code for a in run.report.abstentions] == ["CONTAMINATION"]
    assert run.report.abstentions[0].message.startswith("Estimated contamination is 3.1%, above the 3.0% limit.")


def test_tier_of_rows_alone_does_not_read_the_contamination_row_the_pipeline_does():
    rows = [QcRow(metric=m, value=1.0, state="ok") for m in ("titv", "het_hom_ratio", "indel_ratio", "f_roh", "variant_count", "mean_dp", "allele_balance_het")]
    rows.append(QcRow(metric="contamination", value=0.05, state="flagged"))
    assert tier_of_rows(rows, build_verified=True, capped=False) == "A"
    assert contamination_run(0.05).report.verdict == "abstained"
