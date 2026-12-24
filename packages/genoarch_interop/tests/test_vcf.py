"""VCF and gVCF intake on tiny SYNTHETIC files: header allow-list, renamed samples, build check, no genotypes by default, unresolved records."""

import json

import pytest
from genoarch_interop import VCF_CODES, read_vcf
from genoarch_interop import vcf as vcfmod
from genoarch_schema import Abstention, AbstentionReason

from .helpers import check_golden, fixture_text

T = "\t"
TRIO = fixture_text("vcf", "trio_grch38.synthetic.vcf")
COLUMNS = T.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO"])


def tiny(*records, contigs=("##contig=<ID=chr7,length=159345973>",), version="VCFv4.2", columns=COLUMNS, extra=()):
    return "\n".join([f"##fileformat={version}", *contigs, *extra, columns, *[T.join(r) if isinstance(r, (list, tuple)) else r for r in records]]) + "\n"


def row(chrom="chr7", pos="100000100", ref="C", alt="T", *rest):
    return [chrom, pos, ".", ref, alt, "50", "PASS", ".", *rest]


# ---- the default read: keys, no genotypes -----------------------------------------------------------------------------------------------


def test_the_trio_file_gives_keys_and_no_genotypes_by_default():
    r = read_vcf(TRIO)
    assert r.ok and r.build == "GRCh38" and r.build_evidence == "lengths" and r.fileformat == "VCFv4.2"
    assert r.samples == () and r.genotype_columns_dropped == 3 and r.client_only.sample_map == {}
    assert all(v.calls == {} for v in r.variants)
    assert r.keys == [
        "1-1000101-T-G",
        "7-100000100-C-T",
        "7-100000200-C-G",
        "7-100000200-C-T",
        "7-100000300-CA-C",
        "7-100000501-C-T",
        "7-100000800-G-A",
        "MT-5000-A-G",
        "X-2000000-G-A",
    ]


def test_sample_names_are_never_read_into_the_result_by_default():
    r = read_vcf(TRIO)
    shown = repr(r) + json.dumps(r.to_dict())
    for name in ("SYN-P", "SYN-F", "SYN-M"):
        assert name not in shown


def test_genotypes_only_with_the_explicit_flag_and_samples_are_renamed_in_column_order():
    r = read_vcf(TRIO, include_genotypes=True)
    assert r.samples == ("V1", "V2", "V3") and r.genotype_columns_dropped == 0
    assert r.client_only.sample_map == {"SYN-P": "V1", "SYN-F": "V2", "SYN-M": "V3"}
    first = r.variants[0]
    assert first.key == "7-100000100-C-T" and first.calls == {"V1": "het", "V2": "het", "V3": "ref"}


def test_the_sample_map_stays_out_of_repr_to_dict_and_refusals():
    r = read_vcf(TRIO, include_genotypes=True)
    shown = repr(r) + json.dumps(r.to_dict())
    assert "SYN-P" not in shown and "SYN-F" not in shown
    refused = read_vcf(TRIO, include_genotypes=True, build="hg19")
    assert not refused.ok and "SYN-" not in repr(refused) + refused.to_abstention().detail


# ---- header allow-list --------------------------------------------------------------------------------------------------------------


def test_the_sanitised_header_is_rebuilt_from_allow_listed_parts():
    r = read_vcf(TRIO)
    assert r.sanitised_header == (
        "##fileformat=VCFv4.2",
        "##contig=<ID=chr1,length=248956422>",
        "##contig=<ID=chr7,length=159345973>",
        "##contig=<ID=chrX,length=156040895>",
        "##contig=<ID=chrM,length=16569>",
        "##INFO=<ID=DP,Number=1,Type=Integer>",
        "##INFO=<ID=END,Number=1,Type=Integer>",
        "##FORMAT=<ID=GT,Number=1,Type=String>",
        "##FORMAT=<ID=DP,Number=1,Type=Integer>",
        "##FILTER=<ID=LowQual>",
        "##ALT=<ID=DEL>",
        "##ALT=<ID=NON_REF>",
    )


def test_every_other_header_line_is_dropped_counted_by_class_and_never_echoed():
    r = read_vcf(TRIO)
    assert r.header_dropped == {"command_line": 1, "contig_noncanonical": 1, "date": 1, "other": 1, "path_like": 1, "sample_meta": 2, "source": 1}
    shown = repr(r) + json.dumps(r.to_dict())
    for text in (
        "synthetic-caller",
        "/home/syn",
        "synthetic-GRCh38.fa",
        "20260101",
        "synthetic-generator",
        "Total depth",
        "Low quality",
        "KI270302",
        "SYNTHETIC and holds",
    ):
        assert text not in shown, text


@pytest.mark.parametrize(
    ("line", "cls"),
    [
        ("##reference=file:///x/ref.fa", "path_like"),
        ("##assembly=https://example.invalid/a.fa", "path_like"),
        ("##bcftools_viewCommand=view x", "command_line"),
        ("##GATKCommandLine=<ID=x>", "command_line"),
        ("##fileDate=20260101", "date"),
        ("##source=tool", "source"),
        ("##SAMPLE=<ID=a>", "sample_meta"),
        ("##PEDIGREE=<Name_0=a>", "sample_meta"),
        ("##phasing=none", "other"),
        ("##INFO=<ID=bad id,Number=1,Type=Integer>", "other"),
        ("##INFO=<ID=DP,Number=1,Type=Weird>", "other"),
        ("##FORMAT=ID=GT", "other"),
        ("##contig=<ID=chrUn_x,length=5>", "contig_noncanonical"),
        ("##contig=<ID=chr7,length=abc>", "contig_noncanonical"),
    ],
)
def test_header_line_classes(line, cls):
    r = read_vcf(tiny(extra=(line,)))
    assert r.header_dropped == {cls: 1}


def test_descriptions_and_other_attributes_cannot_carry_text_through_an_allow_listed_line():
    line = '##INFO=<ID=DP,Number=1,Type=Integer,Description="SECRET, with comma",Source="SYN-ZQX",Version="9">'
    r = read_vcf(tiny(extra=(line,)))
    assert "##INFO=<ID=DP,Number=1,Type=Integer>" in r.sanitised_header and "SECRET" not in repr(r) and "ZQX" not in repr(r)


# ---- build check ------------------------------------------------------------------------------------------------------------------------


def test_the_build_comes_from_the_declared_tag_the_lengths_or_both():
    no_contigs = tiny(row(), contigs=())
    r = read_vcf(no_contigs, build="hg38")
    assert (r.build, r.build_evidence) == ("GRCh38", "declared")
    assert (read_vcf(tiny(row())).build, read_vcf(tiny(row())).build_evidence) == ("GRCh38", "lengths")
    assert read_vcf(tiny(row()), build="GRCh38.p14").build_evidence == "declared_and_lengths"


@pytest.mark.parametrize(
    ("build", "code"), [("hg19", "E_BUILD_CONFLICT"), ("T2T-CHM13v2.0", "E_BUILD_UNSUPPORTED"), ("b37", "E_BUILD_UNKNOWN"), ("hg18", "E_BUILD_UNSUPPORTED")]
)
def test_a_declared_build_that_is_wrong_unsupported_or_unknown_refuses_the_file(build, code):
    r = read_vcf(tiny(row()), build=build)
    assert not r.ok and r.code == code and r.variants == () and r.unresolved == ()


def test_no_evidence_for_a_build_refuses_the_file():
    r = read_vcf(tiny(row(), contigs=()))
    assert not r.ok and r.code == "E_BUILD_UNKNOWN" and VCF_CODES["E_BUILD_UNKNOWN"][1] == ("name_genome_build",)


def test_lengths_of_two_builds_and_lengths_of_an_unsupported_build_refuse_the_file():
    mixed = tiny(row(), contigs=("##contig=<ID=chr1,length=248956422>", "##contig=<ID=chr7,length=159138663>"))
    assert read_vcf(mixed).code == "E_BUILD_CONFLICT"
    assert read_vcf(fixture_text("vcf", "chm13_lengths.synthetic.vcf")).code == "E_BUILD_UNSUPPORTED"
    assert read_vcf(fixture_text("vcf", "no_build_evidence.synthetic.vcf")).code == "E_BUILD_UNKNOWN"


def test_a_header_length_that_matches_no_build_is_not_evidence():
    assert read_vcf(tiny(row(), contigs=("##contig=<ID=chr7,length=12345>",))).code == "E_BUILD_UNKNOWN"


def test_the_ucsc_hg19_mitochondrion_makes_mt_records_unresolved_but_not_the_rest():
    r = read_vcf(fixture_text("vcf", "hg19_chrm16571.synthetic.vcf"))
    assert r.ok and r.keys == ["7-100000100-C-T"] and [(u.record, u.code) for u in r.unresolved] == [(2, "E_MT_SEQUENCE_UNSUPPORTED")]


def test_the_rcrs_length_for_the_mitochondrion_is_accepted():
    r = read_vcf(fixture_text("vcf", "sites_only_grch37.synthetic.vcf"))
    assert r.ok and "MT-8993-T-G" in r.keys and r.build == "GRCh37"


def test_the_hg19_tag_on_a_mitochondrial_key_is_noted():
    r = read_vcf(tiny(row("chrM", "8993", "T", "G"), contigs=()), build="hg19")
    assert r.keys == ["MT-8993-T-G"] and r.counts["notes"]["MT_UCSC_HG19_TAG"] == 1 and r.counts["notes"]["BUILD_TAG_NORMALISED"] == 1


# ---- records ----------------------------------------------------------------------------------------------------------------------------


def test_unresolved_records_have_a_position_and_a_code_and_nothing_else():
    r = read_vcf(TRIO)
    assert [(u.record, u.allele, u.code) for u in r.unresolved] == [
        (4, 1, "E_ALIGNMENT_UNVERIFIED"),
        (8, 1, "E_SYMBOLIC_ALLELE"),
        (9, 1, "E_ALLELE_AMBIGUOUS_BASE"),
        (10, 1, "E_CONTIG_UNKNOWN"),
        (13, 0, "E_RECORD_MALFORMED"),
    ]
    assert all(set(u.to_dict()) == {"record", "allele", "code"} for u in r.unresolved)
    assert r.counts["unresolved_total"] == 5 and r.counts["unresolved:E_SYMBOLIC_ALLELE"] == 1


def test_a_multi_allelic_record_is_split_one_key_per_alt():
    r = read_vcf(TRIO, include_genotypes=True)
    pair = [v for v in r.variants if v.record == 2]
    assert [(v.allele, v.key) for v in pair] == [(1, "7-100000200-C-T"), (2, "7-100000200-C-G")]
    assert pair[0].calls == {"V1": "het", "V2": "het", "V3": "ref"} and pair[1].calls == {"V1": "het", "V2": "ref", "V3": "het"}


def test_trimming_lowercase_and_chr_prefix_are_noted_per_variant():
    r = read_vcf(TRIO)
    by = {v.key: v for v in r.variants}
    assert by["7-100000501-C-T"].notes == ("CHR_PREFIX_STRIPPED", "TRIMMED_COMMON_BASES") and "ALLELES_UPPERCASED" in by["7-100000800-G-A"].notes
    assert r.counts["notes"]["CHR_PREFIX_STRIPPED"] == 9


def test_a_repeat_shiftable_indel_is_keyed_when_asserted_or_with_the_reference():
    asserted = read_vcf(TRIO, assume_left_aligned=True)
    assert "7-100000400-A-AA" in asserted.keys and [v.alignment for v in asserted.variants if v.key == "7-100000400-A-AA"] == ["asserted"]
    seq = "C" * 200 + "A" * 5 + "G" * 100

    def fetch(contig, start, end):
        base = 100000000 - 150
        if contig != "7" or start < base or end > base + len(seq) - 1:
            raise IndexError
        return seq[start - base : end - base + 1]

    with_reference = read_vcf(tiny(row("chr7", "100000054", "A", "AA")), reference=fetch)  # the last A of a run of five, preceded by C
    assert with_reference.keys == ["7-100000049-C-CA"] and with_reference.variants[0].alignment == "reference"
    assert "LEFT_ALIGNED" in with_reference.variants[0].notes


def test_zero_alt_alleles_symbolic_and_star_are_unresolved_with_their_codes():
    text = tiny(row(alt="."), row(pos="100000101", alt="*"), row(pos="100000102", alt="<DUP>"), row(pos="100000103", alt="C"))
    r = read_vcf(text)
    assert [(u.record, u.code) for u in r.unresolved] == [(2, "E_SPANNING_DELETION"), (3, "E_SYMBOLIC_ALLELE"), (4, "E_NOT_A_VARIANT")]
    assert r.counts["reference_sites"] == 1 and r.keys == []


def test_pos_must_be_a_plain_positive_integer():
    r = read_vcf(tiny(row(pos="0"), row(pos="-5"), row(pos="1e5"), row(pos="abc"), row(pos="100000100")))
    assert [u.code for u in r.unresolved] == ["E_POS_INVALID"] * 4 and r.keys == ["7-100000100-C-T"]


def test_the_unresolved_list_is_capped_but_the_counts_are_not():
    text = tiny(*[row(pos=str(100000000 + i), alt="<DEL>") for i in range(vcfmod.UNRESOLVED_LIST_CAP + 100)])
    r = read_vcf(text)
    assert len(r.unresolved) == vcfmod.UNRESOLVED_LIST_CAP and r.counts["unresolved_total"] == vcfmod.UNRESOLVED_LIST_CAP + 100


# ---- gVCF ---------------------------------------------------------------------------------------------------------------------------------


def test_gvcf_reference_blocks_are_counted_and_never_become_variants():
    r = read_vcf(fixture_text("vcf", "gvcf_blocks.synthetic.g.vcf"))
    assert r.ok and r.keys == ["7-5000-G-A"] and r.unresolved == ()
    assert r.counts["reference_blocks"] == 3 and r.counts["reference_sites"] == 1 and r.counts["placeholder_alleles"] == 1
    assert r.header_dropped == {"other": 1} and r.fileformat == "VCFv4.3"


@pytest.mark.parametrize("alt", ["<*>", "<NON_REF>", "<*>,<NON_REF>"])
def test_a_placeholder_only_record_is_a_block_whatever_the_placeholder(alt):
    r = read_vcf(tiny(row(alt=alt)))
    assert r.keys == [] and r.unresolved == () and r.counts["reference_blocks"] == 1


def test_a_placeholder_beside_a_real_allele_is_skipped_and_the_real_allele_is_kept():
    r = read_vcf(tiny(row(alt="T,<NON_REF>")), include_genotypes=False)
    assert r.keys == ["7-100000100-C-T"] and r.counts["placeholder_alleles"] == 1 and r.unresolved == ()


# ---- genotypes ----------------------------------------------------------------------------------------------------------------------------


def gt_file(*samples, fmt="GT:DP", alt="T"):
    columns = T.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", *[f"S{i}" for i in range(len(samples))]])
    return tiny(row("chr7", "100000100", "C", alt, *([fmt] + [f"{s}:9" for s in samples])), columns=columns)


@pytest.mark.parametrize(
    ("gt", "call"),
    [
        ("0/0", "ref"),
        ("0/1", "het"),
        ("1/0", "het"),
        ("1/1", "hom"),
        ("0|1", "het"),
        ("1|1", "hom"),
        ("1", "hemi"),
        ("0", "ref"),
        ("./.", "nocall"),
        (".", "nocall"),
        ("./1", "nocall"),
        ("0/2", "ref"),
        ("2/2", "ref"),
    ],
)
def test_gt_to_call_for_the_first_allele(gt, call):
    assert read_vcf(gt_file(gt, alt="T,G"), include_genotypes=True).variants[0].calls == {"V1": call}


def test_gt_for_the_second_allele_of_a_multiallelic_record():
    r = read_vcf(gt_file("1/2", "0/2", "2/2", alt="T,G"), include_genotypes=True)
    second = [v for v in r.variants if v.allele == 2][0]
    assert second.calls == {"V1": "het", "V2": "het", "V3": "hom"}


def test_unreadable_polyploid_and_missing_gt_are_nocall_with_counts_never_guessed():
    r = read_vcf(gt_file("0/1/1", "x/y", "1/1"), include_genotypes=True)
    assert r.variants[0].calls == {"V1": "nocall", "V2": "nocall", "V3": "hom"} and r.counts["ploidy_unsupported"] == 1 and r.counts["gt_unreadable"] == 1
    assert read_vcf(gt_file("0/1", fmt="DP"), include_genotypes=True).variants[0].calls == {"V1": "nocall"}


def test_a_short_record_missing_a_sample_column_gets_nocall_for_it():
    columns = T.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", "A", "B"])
    r = read_vcf(tiny(row("chr7", "100000100", "C", "T", "GT", "0/1"), columns=columns), include_genotypes=True)
    assert r.variants[0].calls == {"V1": "het", "V2": "nocall"}


def test_twelve_samples_may_be_read_thirteen_may_not_but_may_be_dropped():
    def many(n):
        names = [f"S{i}" for i in range(n)]
        columns = T.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", *names])
        return tiny(row("chr7", "100000100", "C", "T", "GT", *["0/1"] * n), columns=columns)

    assert read_vcf(many(12), include_genotypes=True).ok
    assert read_vcf(many(13), include_genotypes=True).code == "E_CAP_SAMPLES"
    dropped = read_vcf(many(13))
    assert dropped.ok and dropped.genotype_columns_dropped == 13


def test_duplicate_sample_names_are_refused_only_when_genotypes_are_asked_for():
    columns = T.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", "A", "A"])
    text = tiny(row("chr7", "100000100", "C", "T", "GT", "0/1", "0/1"), columns=columns)
    assert read_vcf(text, include_genotypes=True).code == "E_VCF_DUPLICATE_SAMPLE" and read_vcf(text).ok


# ---- the file as a whole ------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("version", ["VCFv4.0", "VCFv4.1", "VCFv4.2", "VCFv4.3", "VCFv4.4", "VCFv4.5"])
def test_fileformat_versions_four_nought_to_four_five_are_accepted(version):
    assert read_vcf(tiny(row(), version=version)).fileformat == version


@pytest.mark.parametrize("version", ["VCFv3.3", "VCFv4.6", "VCFv5.0", "vcfv4.2", "VCF4.2", ""])
def test_other_versions_are_refused(version):
    assert read_vcf(tiny(row(), version=version)).code == "E_VCF_VERSION"


def test_structure_errors():
    assert read_vcf("").code == "E_VCF_VERSION" and read_vcf("##contig=<ID=1,length=5>\n").code == "E_VCF_VERSION"
    assert read_vcf("##fileformat=VCFv4.2\n").code == "E_VCF_COLUMNS"
    assert read_vcf("##fileformat=VCFv4.2\n" + T.join(row()) + "\n").code == "E_VCF_COLUMNS"
    assert read_vcf("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\n").code == "E_VCF_COLUMNS"
    assert read_vcf(tiny(row()) + "##late=header\n").code == "E_VCF_COLUMNS"
    assert read_vcf("##fileformat=VCFv4.2\n##fileformat=VCFv4.2\n" + COLUMNS + "\n").code == "E_VCF_VERSION"
    assert read_vcf(tiny(row(), columns=COLUMNS + T + "NOTFORMAT" + T + "S1")).code == "E_VCF_COLUMNS"


def test_the_record_cap_refuses_a_file_with_too_many_data_lines():
    text = tiny(*[row(pos=str(100000100 + i)) for i in range(5)])
    assert read_vcf(text, max_records=4).code == "E_CAP_RECORDS" and read_vcf(text, max_records=5).ok
    assert vcfmod.MAX_RECORDS == 200_000


@pytest.mark.parametrize("source", [None, 5, b"##fileformat=VCFv4.2\n", bytearray(b"x"), [5], [b"x"], object()])
def test_input_must_be_text_or_lines_of_text(source):
    assert read_vcf(source).code == "E_VCF_INPUT_TYPE"


def test_lines_may_come_as_an_iterable_and_with_windows_line_endings():
    text = tiny(row(), row(pos="100000200"))
    assert read_vcf(text.splitlines()).keys == read_vcf(text.replace("\n", "\r\n")).keys == read_vcf(iter(text.split("\n"))).keys == read_vcf(text).keys


def test_blank_lines_are_ignored_and_the_record_numbers_count_data_lines_only():
    text = tiny(row(), "", row(pos="100000200", alt="<DEL>"), "")
    assert [u.record for u in read_vcf(text).unresolved] == [2]


@pytest.mark.parametrize("junk", ["\x00\x01\x02", "#" * 50, "##fileformat=VCFv4.2\n#CHROM", "##=\n##x\n", "💥", "\n\n\n", "a\tb\tc\n"])
def test_garbage_never_raises(junk):
    assert read_vcf(junk).ok is False


def test_a_refusal_converts_to_an_imp01_abstention_and_a_read_does_not():
    a = read_vcf(tiny(row(), contigs=())).to_abstention()
    assert isinstance(a, Abstention) and a.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN and a.code == "E_BUILD_UNKNOWN"
    assert [x.action for x in a.resolves_with] == ["name_genome_build"]
    with pytest.raises(ValueError):
        read_vcf(TRIO).to_abstention()


def test_the_same_text_gives_the_same_bytes_and_a_golden_file_pins_the_read():
    a = json.dumps(read_vcf(TRIO, include_genotypes=True, assume_left_aligned=True).to_dict(), indent=1, sort_keys=True) + "\n"
    b = json.dumps(read_vcf(TRIO, include_genotypes=True, assume_left_aligned=True).to_dict(), indent=1, sort_keys=True) + "\n"
    assert a == b
    check_golden("vcf_trio_read.json", a)


def test_every_code_has_a_fixed_message_and_every_record_code_a_reason_text():
    for code, (message, actions) in VCF_CODES.items():
        assert code.startswith("E_") and message and all(a.islower() for a in actions)
    assert set(vcfmod.RECORD_CODES) == {"E_RECORD_MALFORMED", "E_MT_SEQUENCE_UNSUPPORTED"}
