"""VER11-031 (documented gap): an empty gene list gives verdict 'abstained' with no abstention record.

The rule is that every abstention carries a reason. The SB1 section 5 code list and its schema enum (seven codes) name no code for "no gene was asked for",
so a record cannot be written without a spec decision (a new code, or a choice to raise an input error instead). The strict expected failure below records
the gap and will start to fail, loudly, the day a reason is added, so that the marker is removed then. The cases that behave are pinned beside it.
Every input is SYNTHETIC.
"""

import pytest
from genoarch_variants import ExonTable, coverage_for_run, parse_vcf
from var_helpers import EXAMPLES

SB1 = EXAMPLES / "spec_copies" / "SB1" / "data"
TABLE = ExonTable.from_text((SB1 / "synthetic_exons.tsv").read_text(encoding="utf-8"))


def parsed(name):
    return parse_vcf((SB1 / name).read_text(encoding="utf-8"), require_synthetic_marker=False)


def test_the_other_incomplete_inputs_do_carry_a_reason():
    plain = coverage_for_run(parsed("synthetic_plain.vcf"), TABLE, ["SYN_GENE_A"])
    assert plain.verdict == "abstained" and [a["code"] for a in plain.abstentions] == ["GVCF_NO_REFERENCE_BLOCKS"]
    unknown = coverage_for_run(parsed("synthetic_sample.g.vcf"), TABLE, ["SYN_GENE_NOT_IN_TABLE"])
    assert unknown.verdict == "abstained" and [a["code"] for a in unknown.abstentions] == ["GENE_NOT_RESOLVED"]


def test_an_empty_gene_list_today_gives_no_lens_and_the_verdict_abstained():
    result = coverage_for_run(parsed("synthetic_sample.g.vcf"), TABLE, [])
    assert result.verdict == "abstained" and result.lenses == [] and result.limitations == []


@pytest.mark.xfail(strict=True, reason="IMP83-N02 (VER11-031): SB1 section 5 and its schema enum have no code for an empty gene list; needs a spec decision")
def test_an_abstained_verdict_for_an_empty_gene_list_carries_a_reason():
    result = coverage_for_run(parsed("synthetic_sample.g.vcf"), TABLE, [])
    assert result.verdict == "abstained" and result.abstentions
