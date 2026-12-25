"""The VCF-style reader: the synthetic marker, structural failures with fixed reasons, pseudonyms, header counting and gVCF blocks (S02 sections 2,
4.1; SB1 section 4)."""

import io

import pytest
from genoarch_variants import SYNTHETIC_MARKER, VcfFormatError, parse_vcf
from var_helpers import make_vcf, snv_row


def code_of(text, **kwargs):
    with pytest.raises(VcfFormatError) as caught:
        parse_vcf(text, **kwargs)
    return caught.value.code


def test_marker_is_required_by_default():
    text = make_vcf([snv_row(100, "G", "A")], marker=False)
    assert code_of(text) == "SYNTHETIC_MARKER_MISSING"
    parsed = parse_vcf(text, require_synthetic_marker=False)
    assert parsed.synthetic is False and len(parsed.records) == 1


def test_marker_text_and_key_value_form_are_both_read():
    text = make_vcf([snv_row(100, "G", "A")])
    assert text.startswith("##" + SYNTHETIC_MARKER)
    assert parse_vcf(text).synthetic is True
    keyed = text.replace("##" + SYNTHETIC_MARKER, "##SYNTHETIC=" + SYNTHETIC_MARKER, 1)
    assert parse_vcf(keyed).synthetic is True


@pytest.mark.parametrize(
    "text, code",
    [
        ("", "EMPTY_FILE"),
        ("##SYNTHETIC, not a real person\n#CHROM\tPOS\n", "FILEFORMAT_MISSING"),
        ("##SYNTHETIC, not a real person\n##fileformat=VCFv4.2\n##contig=<ID=chr1,length=5>\n", "COLUMN_HEADER_MISSING"),
        ("##SYNTHETIC, not a real person\n##fileformat=VCFv4.2\nchr1\t5\t.\tA\tC\t1\tPASS\t.\n", "COLUMN_HEADER_MISSING"),
        ("##SYNTHETIC, not a real person\n##fileformat=VCFv4.2\n#CHROM\tPOS\tID\n", "COLUMN_HEADER_INVALID"),
        ("##SYNTHETIC, not a real person\n##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\n", "COLUMN_HEADER_INVALID"),
    ],
)
def test_structural_failures_have_fixed_codes(text, code):
    assert code_of(text) == code


def test_column_count_and_duplicate_sample_names():
    base = make_vcf([snv_row(100, "G", "A")])
    assert code_of(base + "chr1\t200\t.\tG\tA\t60\tPASS\t.\n") == "COLUMN_COUNT"
    dup = make_vcf([snv_row(100, "G", "A") + ["0/1:40:99:20,20"]], samples=("SAME", "SAME"))
    assert code_of(dup) == "DUPLICATE_SAMPLE_NAME"


def test_reason_text_never_holds_file_content():
    canary = "CANARY_SAMPLE_NAME_XYZ"
    dup = make_vcf([], samples=(canary, canary))
    with pytest.raises(VcfFormatError) as caught:
        parse_vcf(dup)
    assert canary not in str(caught.value) and canary not in caught.value.reason


def test_sample_names_become_pseudonyms_in_column_order():
    text = make_vcf([snv_row(100, "G", "A") + ["0/0:40:99:40,0"]], samples=("alpha_name", "beta_name"))
    parsed = parse_vcf(text)
    assert parsed.samples == ("S1", "S2")
    assert parsed.sample_map == {"S1": "alpha_name", "S2": "beta_name"}
    assert len(parsed.records[0].calls) == 2


def test_sources_may_be_text_a_list_of_lines_or_a_file_object():
    text = make_vcf([snv_row(100, "G", "A"), snv_row(110, "C", "T")])
    from_text = parse_vcf(text)
    from_list = parse_vcf(text.splitlines())
    from_file = parse_vcf(io.StringIO(text))
    assert [r.pos for r in from_text.records] == [r.pos for r in from_list.records] == [r.pos for r in from_file.records] == [100, 110]


def test_header_lines_are_counted_by_class_and_never_kept():
    canary = "CANARY_HEADER_PAYLOAD"
    header = [
        f"##source={canary}",
        f"##reference=file:///home/{canary}/ref.fa",
        f"##commandline=run --input {canary}",
        f"##SAMPLE=<ID={canary}>",
        f"##PEDIGREE=<Name_0={canary}>",
        f'##INFO=<ID=DP,Number=1,Type=Integer,Description="{canary}">',
        f"##somethingelse={canary}",
    ]
    seen = []
    parsed = parse_vcf(make_vcf([snv_row(100, "G", "A")], extra_header=header), header_hook=seen.append)
    assert sum(parsed.discarded.values()) >= 7
    assert canary not in repr(parsed.discarded) and canary not in repr(parsed.contigs)
    assert any(canary in line for line in seen)  # the hook (the SB1 2a classifier) sees the raw lines; nothing else keeps them


def test_contig_lengths_are_the_only_header_content_kept():
    parsed = parse_vcf(make_vcf([], contig_lengths=(("chr1", 248956422), ("chr2", 242193529))))
    assert parsed.contigs == {"chr1": 248956422, "chr2": 242193529}


def test_malformed_position_and_genotype_are_marked_not_raised():
    rows = [
        ["chr1", "notanumber", ".", "G", "A", 60, "PASS", ".", "GT:DP:GQ:AD", "0/1:40:99:20,20"],
        ["chr1", "0", ".", "G", "A", 60, "PASS", ".", "GT:DP:GQ:AD", "0/1:40:99:20,20"],
        ["chr1", "120", ".", "G", "A", 60, "PASS", ".", "GT:DP:GQ:AD", "x/y:40:99:20,20"],
        snv_row(130, "G", "A"),
    ]
    parsed = parse_vcf(make_vcf(rows))
    assert [r.malformed for r in parsed.records] == ["BAD_POS", "BAD_POS", "BAD_GENOTYPE", None]


def test_genotype_forms():
    rows = [snv_row(100, "G", "A", gt=gt) for gt in ("0/1", "1|0", "./.", "1", "1/1")]
    calls = [r.calls[0].gt for r in parse_vcf(make_vcf(rows)).records]
    assert calls[0] == (0, 1) and calls[1] == (1, 0) and calls[2] == (None, None) and calls[3] == (1,) and calls[4] == (1, 1)


def test_gvcf_reference_blocks_are_recognised():
    rows = [
        ["chr1", 100, ".", "A", "<*>", 0, ".", "END=150", "GT:DP:GQ:MIN_DP", "0/0:30:60:28"],
        ["chr1", 160, ".", "G", "A,<NON_REF>", 60, "PASS", ".", "GT:DP:GQ:AD", "0/1:40:99:20,20,0"],
        ["chr1", 170, ".", "C", "<NON_REF>", 0, ".", "END=180", "GT:DP:GQ:MIN_DP", "0/0:22:50:20"],
    ]
    parsed = parse_vcf(make_vcf(rows, fmt="GT:DP:GQ:MIN_DP"))
    assert parsed.has_ref_blocks is True
    assert [r.is_ref_block for r in parsed.records] == [True, False, True]
    assert parsed.records[0].end == 150 and parsed.records[0].calls[0].min_dp == 28
    assert parsed.variant_records[0].effective_alts == ("A",)


def test_a_file_with_no_sample_columns_is_read():
    lines = ["##SYNTHETIC, not a real person", "##fileformat=VCFv4.2", "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO", "chr1\t100\t.\tG\tA\t60\tPASS\t."]
    parsed = parse_vcf("\n".join(lines) + "\n")
    assert parsed.samples == () and len(parsed.records) == 1
