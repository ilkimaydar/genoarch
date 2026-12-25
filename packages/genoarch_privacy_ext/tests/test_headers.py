"""F3-06: the VCF header policy. S02 names five free-text keys and gives no allow-list, so the allow-list is a parameter."""

import json

from genoarch_privacy_ext.headers import DEFAULT_HEADER_ALLOW, MAX_HEADER_LINES, S02_FREE_TEXT_HEADERS, plan_vcf_headers

AT = chr(64)
HEADER = [
    "##fileformat=VCFv4.2",
    "##source=SYNTHETICTOOL_1.0",
    "##commandline=synthtool --input synthetic_sample_name.bam",
    "##SAMPLE=<ID=SYNTHSAMPLEONE,Description=Invented>",
    "##PEDIGREE=<Name_0=SYNTHSAMPLEONE>",
    "##reference=file:///data/synthetic_ref.fa",
    "##contig=<ID=chr1,length=1000>",
    "##INFO=<ID=DP,Number=1,Type=Integer,Description=Depth>",
    "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSYNTHSAMPLEONE\tSYNTHSAMPLETWO",
    "1\t100\t.\tA\tG\t50\tPASS\t.\tGT\t0/1\t0/0",
]


def test_the_default_keeps_nothing_but_the_renamed_column_line():
    plan = plan_vcf_headers(HEADER)
    assert DEFAULT_HEADER_ALLOW == frozenset()
    assert plan.kept == ("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tsample_1\tsample_2",)
    assert plan.n_samples == 2
    assert [r.action for r in plan.rows] == ["drop"] * 8 + ["replace"]


def test_an_allow_list_keeps_only_its_keys_and_never_the_five_named_free_text_keys():
    plan = plan_vcf_headers(HEADER, allow={"fileformat", "contig", "source", "SAMPLE", "reference"})
    assert plan.kept[:2] == ("##fileformat=VCFv4.2", "##contig=<ID=chr1,length=1000>")
    assert len(plan.kept) == 3  # two meta lines and the column line
    dropped = {r.key: r.rule for r in plan.rows if r.action == "drop"}
    assert set(S02_FREE_TEXT_HEADERS) >= {k for k in dropped if k in S02_FREE_TEXT_HEADERS} and "source" in dropped
    assert all("S02 section 4.1" in dropped[k] for k in ("source", "commandline", "SAMPLE", "PEDIGREE", "reference"))


def test_key_matching_ignores_case():
    plan = plan_vcf_headers(["##FILEFORMAT=VCFv4.2", "##Source=x"], allow={"fileformat", "source"})
    assert plan.kept == ("##FILEFORMAT=VCFv4.2",)


def test_an_allowed_key_is_still_dropped_when_its_line_holds_an_identifier():
    lines = ["##INFO=<ID=DP,Description=see someone" + AT + "example.org>", "##INFO=<ID=DP,Description=Depth>"]
    plan = plan_vcf_headers(lines, allow={"INFO"})
    assert [r.action for r in plan.rows] == ["drop", "keep"]
    assert plan.rows[0].rule == "key is allowed, but the line holds an identifier-like pattern"


def test_rows_never_hold_a_header_value_and_odd_keys_are_not_echoed():
    lines = ["##" + "x" * 80 + "=secret_value_1", "##no_equals_sign_value", "#CHROM\tPOS", *HEADER[:3]]
    plan = plan_vcf_headers(lines)
    text = json.dumps([r.__dict__ for r in plan.rows])
    assert "secret_value_1" not in text and "xxxxxxxx" not in text and "SYNTHETICTOOL" not in text and "synthetic_sample_name" not in text
    assert plan.rows[0].key == "<header>" and plan.rows[1].key == "<header>"


def test_a_column_line_must_start_with_chrom_and_no_samples_means_none_renamed():
    assert plan_vcf_headers(["#POS\tCHROM"]).kept == ()
    plan = plan_vcf_headers(["#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"])
    assert plan.n_samples == 0 and plan.kept == ("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO",)


def test_reading_stops_at_the_first_data_line_and_the_size_is_capped():
    plan = plan_vcf_headers(["##fileformat=VCFv4.2", "1\t100\t.\tA\tG", "##contig=<ID=chr1>"], allow={"fileformat", "contig"})
    assert plan.kept == ("##fileformat=VCFv4.2",)
    import pytest

    with pytest.raises(ValueError):
        plan_vcf_headers(("##a=b" for _ in range(MAX_HEADER_LINES + 1)))


def test_the_plan_is_deterministic():
    assert plan_vcf_headers(HEADER, allow={"contig"}) == plan_vcf_headers(list(HEADER), allow=["contig"])
