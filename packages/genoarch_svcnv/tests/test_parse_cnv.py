"""BED-like and TSV copy-number tables."""

import pytest
from genoarch_svcnv.parse_cnv import parse_cnv_table


def test_bed_coordinates_become_one_based():
    result = parse_cnv_table("chr3\t999999\t1180000\tDEL\n", caller="c")
    call = result.calls[0]
    assert (call.chrom, call.pos, call.end, call.svtype, call.source_kind) == ("3", 1000000, 1180000, "DEL", "cnv_bed")


def test_tsv_coordinates_are_taken_as_given():
    call = parse_cnv_table("3\t1000000\t1180000\tDUP\n", caller="c", coords="tsv1").calls[0]
    assert (call.pos, call.end, call.svtype) == (1000000, 1180000, "DUP")


def test_words_and_copy_numbers_give_direction():
    result = parse_cnv_table("1\t0\t100\tLOSS\n2\t0\t100\tgain\n3\t0\t100\tCN1\n4\t0\t100\tCN4\n5\t0\t100\tCNV\t0\n6\t0\t100\tCNV\t5\n", caller="c")
    assert [c.svtype for c in result.calls] == ["DEL", "DUP", "DEL", "DUP", "DEL", "DUP"]
    assert [c.copy_number for c in result.calls] == [None, None, 1, 4, 0, 5]


@pytest.mark.parametrize(
    "line, expected",
    [
        ("3\t10\tDEL", "CNV_FIELDS"),
        ("chrQ\t1\t100\tDEL", "CONTIG_UNKNOWN"),
        ("3\tx\t100\tDEL", "CNV_FIELDS"),
        ("3\t-5\t100\tDEL", "CNV_FIELDS"),
        ("3\t500\t100\tDEL", "END_BEFORE_POS"),
        ("3\t1\t100\tCNV\t2", "CNV_TYPE_UNSUPPORTED"),
        ("3\t1\t100\tCNV", "CNV_TYPE_UNSUPPORTED"),
        ("3\t1\t100\tWEIRD", "CNV_TYPE_UNSUPPORTED"),
    ],
)
def test_bad_rows_drop_with_a_code(line, expected):
    assert [d.code for d in parse_cnv_table(line + "\n", caller="c").drops] == [expected]


def test_named_columns_give_breakpoint_intervals():
    text = "#chrom\tstart\tend\ttype\tcopy_number\tcipos\tciend\n3\t999999\t1180000\tDEL\t1\t-300,300\t-100,100\n3\t5\t999\tDEL\t1\t5,1\t.\n"
    result = parse_cnv_table(text, caller="c")
    assert result.calls[0].ci_pos == (-300, 300) and result.calls[0].ci_end == (-100, 100) and result.calls[0].imprecise
    assert [d.code for d in result.drops] == ["CI_INVALID"]


def test_comments_track_lines_and_duplicates():
    text = "track name=x\nbrowser position y\n# comment\n3\t0\t100\tDEL\n3\t0\t100\tLOSS\n"
    result = parse_cnv_table(text, caller="c")
    assert len(result.calls) == 1 and [d.code for d in result.drops] == ["DUPLICATE_CALL"] and result.records == 2


def test_whitespace_separated_rows_and_arguments():
    assert parse_cnv_table("3 0 100 DEL\n", caller="c").calls[0].end == 100
    with pytest.raises(ValueError):
        parse_cnv_table("", caller="c", coords="bed1")
    with pytest.raises(TypeError):
        parse_cnv_table(None, caller="c")  # type: ignore[arg-type]


def test_record_cap():
    result = parse_cnv_table("3\t0\t100\tDEL\n3\t0\t200\tDEL\n3\t0\t300\tDEL\n", caller="c", max_records=2)
    assert result.truncated and len(result.calls) == 2
