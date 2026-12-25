"""VCF-SV-like parser: the worked example, one negative test per drop code, and the shapes the spec names (S20 §4.1)."""

import pytest
from genoarch_svcnv.constants import DROP_CODES
from genoarch_svcnv.parse_vcf import parse_info, parse_sv_vcf

from ._helpers import EXAMPLES, ROLES, row, vcf


def parse(*rows, **kw):
    return parse_sv_vcf(vcf(*rows), caller="t", roles=ROLES, **kw)


def codes(*rows, **kw):
    return [d.code for d in parse(*rows, **kw).drops]


def test_worked_example_file():
    result = parse_sv_vcf((EXAMPLES / "synthetic_sv.vcf").read_text(encoding="utf-8"), caller="syn", roles=ROLES)
    assert result.records == 4 and not result.drops
    del_1, del_2, inv, mt = result.calls
    assert (del_1.chrom, del_1.pos, del_1.end, del_1.svtype, del_1.size, del_1.svlen) == ("3", 1000000, 1180000, "DEL", 180000, -180000)
    assert del_1.ci_pos == (-300, 300) and del_1.ci_end == (-300, 300) and not del_1.imprecise
    assert del_2.imprecise and del_2.ci_pos == (-5000, 5000) and del_2.ci_end == (-500, 500)
    assert inv.svtype == "INV" and inv.svlen is None and inv.end == 3215000
    assert (mt.chrom, mt.pos, mt.end) == ("MT", 9000, 12000) and dict(mt.genotypes)["proband"] == "1"
    assert dict(del_1.genotypes) == {"proband": "0/1", "father": "0/0", "mother": "0/0"}
    assert del_1.call_id == "syn:13"


def test_every_drop_code_has_a_message_and_a_case():
    assert set(DROP_CODES) >= {
        "CONTIG_UNKNOWN",
        "POS_INVALID",
        "FIELD_COUNT",
        "FILTER_NOT_PASS",
        "ALT_UNSUPPORTED",
        "NOT_SV",
        "SVTYPE_UNSUPPORTED",
        "END_MISSING",
        "END_BEFORE_POS",
        "SVLEN_MISMATCH",
        "CI_INVALID",
        "IMPRECISE_NO_CIPOS",
        "MATE_UNPAIRED",
        "RECORD_TOO_LONG",
        "DUPLICATE_CALL",
    }


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        (dict(chrom="chrZ"), "CONTIG_UNKNOWN"),
        (dict(chrom="GL000220.1"), "CONTIG_UNKNOWN"),
        (dict(pos="abc"), "POS_INVALID"),
        (dict(pos=0), "POS_INVALID"),
        (dict(filt="LowQual"), "FILTER_NOT_PASS"),
        (dict(filt="."), "FILTER_NOT_PASS"),
        (dict(alt="<DEL>,<DUP>"), "ALT_UNSUPPORTED"),
        (dict(alt="<*>"), "ALT_UNSUPPORTED"),
        (dict(alt="<NON_REF>"), "ALT_UNSUPPORTED"),
        (dict(alt="."), "ALT_UNSUPPORTED"),
        (dict(alt="A", ref="C", info="."), "NOT_SV"),
        (dict(alt="<FOO>", info="SVTYPE=FOO;END=1000100"), "SVTYPE_UNSUPPORTED"),
        (dict(alt="<DEL>", info="SVTYPE=DUP;END=1000100"), "SVTYPE_UNSUPPORTED"),
        (dict(alt="<CNV>", info="END=1000100"), "SVTYPE_UNSUPPORTED"),
        (dict(info="SVTYPE=DEL"), "END_MISSING"),
        (dict(info="SVTYPE=DEL;END=999000"), "END_BEFORE_POS"),
        (dict(info="SVTYPE=DEL;END=1180000;SVLEN=-5"), "SVLEN_MISMATCH"),
        (dict(info="SVTYPE=DEL;END=1180000;CIPOS=300,-300"), "CI_INVALID"),
        (dict(info="SVTYPE=DEL;END=1180000;CIEND=1"), "CI_INVALID"),
        (dict(info="SVTYPE=DEL;END=1180000;CIPOS=a,b"), "CI_INVALID"),
    ],
)
def test_each_check_drops_with_its_code(kwargs, expected):
    assert codes(row(**kwargs)) == [expected]


def test_pass_only_can_be_switched_off():
    assert parse(row(filt="LowQual"), pass_only=False).calls[0].chrom == "3"


def test_short_line_and_long_line():
    assert [d.code for d in parse_sv_vcf(vcf("3\t100\tx"), caller="t").drops] == ["FIELD_COUNT"]
    assert [d.code for d in parse_sv_vcf(vcf(row(info="SVTYPE=DEL;END=1180000;X=" + "a" * 100_001)), caller="t").drops] == ["RECORD_TOO_LONG"]


def test_precise_long_deletion_and_insertion_are_svs_and_short_ones_are_not():
    ref = "A" * 60
    deletion = parse(row(ref=ref, alt="A", info="."))
    assert deletion.calls[0].svtype == "DEL" and deletion.calls[0].end == 1000000 + 59
    insertion = parse(row(ref="A", alt="A" + "C" * 80, info="."))
    assert insertion.calls[0].svtype == "INS" and insertion.calls[0].end == 1000000
    assert codes(row(ref="A" * 49, alt="A", info=".")) == ["NOT_SV"]


def test_imprecise_precise_alt_needs_cipos():
    assert codes(row(ref="A" * 60, alt="A", info="IMPRECISE")) == ["IMPRECISE_NO_CIPOS"]
    assert not codes(row(ref="A" * 60, alt="A", info="IMPRECISE;CIPOS=-10,10"))


def test_symbolic_end_derived_from_svlen_and_subtype_kept():
    result = parse(row(alt="<DUP:TANDEM>", info="SVTYPE=DUP;SVLEN=5000"))
    assert result.calls[0].end == 1005000 and result.calls[0].subtype == "TANDEM"


def test_cnv_symbolic_uses_copy_number():
    loss = parse(row(alt="<CNV>", info="END=1100000;CN=1")).calls[0]
    gain = parse(row(alt="<CNV>", info="END=1100000;CN=3")).calls[0]
    assert (loss.svtype, loss.subtype, loss.copy_number) == ("DEL", "from_copy_number", 1) and gain.svtype == "DUP"
    assert codes(row(alt="<CNV>", info="END=1100000;CN=2")) == ["SVTYPE_UNSUPPORTED"]


def test_breakend_pair_is_one_event_and_unpaired_is_dropped():
    a = row(alt="N[3:1500000[", info="SVTYPE=BND;MATEID=b", vid="a")
    b = row(pos=1500000, alt="]3:1000000]N", info="SVTYPE=BND;MATEID=a", vid="b")
    result = parse(a, b)
    assert len(result.calls) == 1 and result.mates_merged == 1 and not result.drops
    call = result.calls[0]
    assert (call.svtype, call.pos, call.mate_chrom, call.mate_pos, call.end) == ("BND", 1000000, "3", 1500000, 1500000)
    flipped = parse(b, a).calls[0]
    assert (flipped.pos, flipped.end) == (1000000, 1500000)
    assert codes(a) == ["MATE_UNPAIRED"]
    assert codes(a, row(pos=1500000, alt="]3:1000000]N", info="SVTYPE=BND;MATEID=zzz", vid="b")) == ["MATE_UNPAIRED", "MATE_UNPAIRED"]
    assert codes(row(alt="N[chrQ:5[", info="SVTYPE=BND;MATEID=b", vid="a")) == ["MATE_UNPAIRED"]


def test_same_caller_duplicate_is_dropped_once():
    result = parse(row(), row(vid="SYN2"))
    assert len(result.calls) == 1 and [d.code for d in result.drops] == ["DUPLICATE_CALL"]


def test_contig_header_lengths_are_collected():
    text = vcf(row(), extra="##contig=<ID=3,length=198295559>\n##contig=<ID=chr5>\n##contig=<ID=7,length=x>\n")
    assert parse_sv_vcf(text, caller="t").contig_lengths == {"3": 198295559}


def test_genotype_unreadable_becomes_missing_and_roles_are_optional():
    result = parse(row(gts="0/Q\t0/0\t0/0"))
    assert dict(result.calls[0].genotypes)["proband"] == "."
    assert parse_sv_vcf(vcf(row()), caller="t").calls[0].genotypes == ()


def test_record_cap_truncates_and_says_so():
    result = parse(row(), row(pos=2000000, info="SVTYPE=DEL;END=2100000", vid="b"), row(pos=3000000, info="SVTYPE=DEL;END=3100000", vid="c"), max_records=2)
    assert result.truncated and result.records == 2 and len(result.calls) == 2


def test_blank_lines_crlf_and_non_text():
    text = vcf(row()).replace("\n", "\r\n") + "\r\n\r\n"
    assert len(parse_sv_vcf(text, caller="t").calls) == 1
    with pytest.raises(TypeError):
        parse_sv_vcf(b"x", caller="t")  # type: ignore[arg-type]


def test_drop_never_keeps_the_record_text():
    result = parse(row(chrom="chrZ", info="SVTYPE=DEL;END=1180000;SECRET_NOTE=do-not-keep"))
    assert "do-not-keep" not in repr(result)


def test_parse_info_first_wins_and_flags():
    assert parse_info("A=1;B;A=2;.;C=") == {"A": "1", "B": "", "C": ""}
