"""The HGVS gate: a versioned accession plus a build and a syntactically valid g. or c. string are accepted, everything else is refused with a code."""
import re

import pytest
from genoarch_interop import contigs as c
from genoarch_interop import hgvs_gate as hg
from genoarch_schema import Abstention, AbstentionReason

# A10's CaseSpec pattern, which S19 copied as `HgvsG` (s19_contract.py line 28), and S19's `HgvsC` (lines 29 to 32), written out here to compare against.
A10_OLD = re.compile(r"^(chr)?[\dXYM]+:g\.\d+[ACGT]+>[ACGT]+$")
_POS = r"(?:[-*]?\d+(?:[+-]\d+)?)"
_EDIT = r"(?:[ACGT]>[ACGT]|del[ACGT]*|dup[ACGT]*|ins[ACGT]+|delins[ACGT]+|inv|=)"
S19_HGVS_C = re.compile(rf"^(?:NM_\d{{6,9}}\.\d{{1,3}}:c|NR_\d{{6,9}}\.\d{{1,3}}:n|NC_\d{{6}}\.\d{{1,3}}:m)\.{_POS}(?:_{_POS})?{_EDIT}$")
CANON = [str(n) for n in range(1, 23)] + ["X", "Y", "MT"]


def real_looking(build, contig):
    """An `hgvs.g` string in the form Phenopacket Store files use (NC_ accession, g. coordinate), built from the NCBI-verified table."""
    accession = c.contig_accession(build, contig)
    return f"{accession}:{'m' if contig == 'MT' else 'g'}.{min(1000, c.contig_length(build, contig))}A>G"


def test_the_pattern_copied_from_a10_is_the_one_the_module_records():
    assert hg.A10_HGVS_G_PATTERN == A10_OLD.pattern


def test_a10_old_pattern_rejects_the_real_looking_nc_forms_the_gate_accepts():
    rejected, keyed = 0, 0
    for build in c.BUILDS:
        for contig in CANON:
            text = real_looking(build, contig)
            assert not A10_OLD.match(text), text
            rejected += 1
            gate = hg.gate_hgvs(text, build=build if contig == "MT" else None)
            assert gate.status == "keyed" and gate.key == f"{contig}-1000-A-G", text
            keyed += 1
    assert rejected == keyed == 50


def test_a10_old_pattern_accepts_a_form_with_no_accession_that_the_gate_refuses():
    text = "7:g.100000100CA>TG"
    assert A10_OLD.match(text)
    assert hg.gate_hgvs(text, build="hg38").code == "E_HGVS_NO_ACCESSION"
    assert A10_OLD.match("chrM:g.8993T>G") and hg.gate_hgvs("chrM:g.8993T>G", build="hg38").status == "refused"


@pytest.mark.parametrize("contig", CANON)
@pytest.mark.parametrize("build", ["GRCh37", "GRCh38"])
def test_every_canonical_contig_in_both_builds_is_keyed(build, contig):
    gate = hg.gate_hgvs(real_looking(build, contig), build=build)
    assert gate.status == "keyed" and gate.key == f"{contig}-1000-A-G" and gate.build == build and gate.coordinate_type in ("g", "m")


def test_the_accession_version_decides_the_build_without_a_declaration():
    assert hg.gate_hgvs("NC_000007.14:g.100000100C>T").build == "GRCh38"
    assert hg.gate_hgvs("NC_000007.13:g.100000100C>T").build == "GRCh37"
    assert hg.gate_hgvs("NC_000007.14:g.100000100C>T", build="hg38").status == "keyed"


def test_a_declared_build_that_disagrees_with_the_accession_is_refused_as_e_assembly():
    gate = hg.gate_hgvs("NC_000007.14:g.100000100C>T", build="hg19")
    assert gate.status == "refused" and gate.code == "E_HGVS_BUILD_CONFLICT" and gate.sf4_code == "E_ASSEMBLY"


def test_the_mitochondrial_accession_needs_a_declared_build():
    missing = hg.gate_hgvs("NC_012920.1:m.8993T>G")
    assert missing.code == "E_HGVS_BUILD_MISSING" and missing.s19_code == "PRIOR_VARIANT_ASSEMBLY_UNKNOWN"
    assert missing.resolves_with == ("name_genome_build",)
    assert hg.gate_hgvs("NC_012920.1:m.8993T>G", build="GRCh37").key == "MT-8993-T-G"


@pytest.mark.parametrize("text", [
    "NM_000000.1:c.100A>G", "NM_000000.1:c.-5A>G", "NM_000000.1:c.100+5A>G", "NM_000000.1:c.100-12A>G", "NM_000000.1:c.*20A>G", "NM_000000.1:c.100_101del",
    "NM_000000.1:c.100_102dup", "NM_000000.1:c.100_101insAT", "NM_000000.1:c.100_101delinsGG", "NR_000000.1:n.100A>G",
])
def test_c_and_n_strings_are_unresolved_never_converted(text):
    gate = hg.gate_hgvs(text, build="GRCh38")
    assert gate.status == "unresolved" and gate.code == "HGVS_NEEDS_TRANSCRIPT_SNAPSHOT" and gate.key is None
    assert gate.sf4_code == "VARIANT_NEEDS_NORMALISATION" and gate.resolves_with == ("supply_transcript_snapshot",)
    assert gate.to_abstention().reason is AbstentionReason.AMBIGUOUS_MAPPING


def test_a_c_string_without_a_build_is_refused_for_the_build_not_the_transcript():
    gate = hg.gate_hgvs("NM_000000.1:c.100A>G")
    assert gate.status == "refused" and gate.code == "E_HGVS_BUILD_MISSING"


@pytest.mark.parametrize(("text", "edit"), [
    ("NC_000007.14:g.100000100del", "deletion"), ("NC_000007.14:g.100000100_100000101del", "deletion"), ("NC_000007.14:g.100000100dup", "duplication"),
    ("NC_000007.14:g.100000100_100000101insA", "insertion"), ("NC_000007.14:g.100000100_100000101delinsAT", "delins"),
    ("NC_000007.14:g.100000100_100000103inv", "inversion"),
])
def test_genomic_indels_need_the_reference_and_are_unresolved(text, edit):
    gate = hg.gate_hgvs(text)
    assert gate.status == "unresolved" and gate.code == "HGVS_NEEDS_REFERENCE_SEQUENCE" and gate.edit_class == edit and gate.build == "GRCh38"
    assert gate.resolves_with == ("supply_reference_sequence",)


@pytest.mark.parametrize(("text", "code", "s19"), [
    ("NC_000007.14:g.100000100C>N", "E_HGVS_SYNTAX", "HOLD_SCHEMA"), ("NC_000007.14:g.0C>T", "E_HGVS_SYNTAX", "HOLD_SCHEMA"),
    ("NC_000007.14:g.100000200_100000100del", "E_HGVS_SYNTAX", "HOLD_SCHEMA"), ("NC_000007.14:g.100000100C>T extra", "E_HGVS_SYNTAX", "HOLD_SCHEMA"),
    ("NC_000007.14: g.100000100C>T", "E_HGVS_SYNTAX", "HOLD_SCHEMA"), ("NC_000007.14:g.100000100=", "E_HGVS_NOT_A_VARIANT", "HOLD_SCHEMA"),
    ("NC_000007.14:g.100000100C>C", "E_HGVS_NOT_A_VARIANT", "HOLD_SCHEMA"), ("chr7:g.100000100C>T", "E_HGVS_NO_ACCESSION", "HOLD_SCHEMA"),
    ("7:g.100000100C>T", "E_HGVS_NO_ACCESSION", "HOLD_SCHEMA"), ("garbage", "E_HGVS_NO_ACCESSION", "HOLD_SCHEMA"), ("", "E_HGVS_NO_ACCESSION", "HOLD_SCHEMA"),
    ("nc_000007.14:g.100000100C>T", "E_HGVS_NO_ACCESSION", "HOLD_SCHEMA"), ("NC_000007:g.100000100C>T", "E_HGVS_UNVERSIONED", "HOLD_SCHEMA"),
    ("NM_000000:c.100A>G", "E_HGVS_UNVERSIONED", "HOLD_SCHEMA"), ("ENST00000000001.1:c.100A>G", "E_HGVS_ACCESSION_UNSUPPORTED", "HOLD_SCHEMA"),
    ("NP_000000.1:p.Arg100Gly", "E_HGVS_PROTEIN_ONLY", "HOLD_SCHEMA"), ("NM_000000.1:p.Arg100Gly", "E_HGVS_PROTEIN_ONLY", "HOLD_SCHEMA"),
    ("NC_000007.14:c.100C>T", "E_HGVS_TYPE_MISMATCH", "HOLD_SCHEMA"), ("NM_000000.1:g.100C>T", "E_HGVS_TYPE_MISMATCH", "HOLD_SCHEMA"),
    ("NM_000000.1:n.100A>G", "E_HGVS_TYPE_MISMATCH", "HOLD_SCHEMA"), ("NC_000007.14:m.100C>T", "E_HGVS_TYPE_MISMATCH", "HOLD_SCHEMA"),
])
def test_refusals_carry_the_s19_reason_code(text, code, s19):
    gate = hg.gate_hgvs(text, build="GRCh38")
    assert gate.status == "refused" and gate.code == code and gate.s19_code == s19 and gate.key is None


def test_a_non_string_is_refused():
    for value in (None, 5, b"NC_000007.14:g.1C>T", ["NC_000007.14:g.1C>T"]):
        assert hg.gate_hgvs(value).code == "E_HGVS_INPUT_TYPE"


def test_unsupported_unknown_and_out_of_range():
    assert hg.gate_hgvs("NC_060931.1:g.100000100C>T").code == "E_HGVS_BUILD_UNSUPPORTED"
    assert hg.gate_hgvs("NC_000007.12:g.100000100C>T").code == "E_HGVS_BUILD_UNKNOWN"
    assert hg.gate_hgvs("NC_000007.14:g.159345973C>T").status == "keyed"
    assert hg.gate_hgvs("NC_000007.14:g.159345974C>T").code == "E_HGVS_POSITION_OUT_OF_RANGE"
    assert hg.gate_hgvs("NC_000007.14:g.100000100C>T", build="foo").code == "E_HGVS_BUILD_UNKNOWN"
    assert hg.gate_hgvs("NM_000000.1:c.100A>G", build="T2T-CHM13v2.0").code == "E_HGVS_BUILD_UNSUPPORTED"


def test_refusals_never_echo_the_input():
    secret = "SYN-SECRET-TEXT"
    for text in (secret, f"{secret}:g.1C>T", f"NC_000007.14:g.1C>{secret}", f"NM_000000.1:c.{secret}"):
        gate = hg.gate_hgvs(text, build="GRCh38")
        assert secret not in repr(gate) and secret not in str(gate.to_dict()) and secret not in gate.to_abstention().detail


def test_every_code_has_a_message_and_both_external_codes_where_stated():
    for code, (message, s19, sf4, actions) in hg.HGVS_CODES.items():
        assert message and (s19 is None or s19.isupper()) and (sf4 is None or sf4.isupper()) and all(a.islower() for a in actions)
        assert code.startswith("E_HGVS_")
    assert {hg.HGVS_CODES[k][1] for k in hg.HGVS_CODES} >= {"HOLD_SCHEMA", "PRIOR_VARIANT_ASSEMBLY_UNKNOWN"}
    assert hg.HGVS_CODES["E_HGVS_BUILD_CONFLICT"][2] == "E_ASSEMBLY"


def test_unresolved_codes_name_what_would_resolve_them():
    assert hg.UNRESOLVED_CODES["HGVS_NEEDS_TRANSCRIPT_SNAPSHOT"][1] == "supply_transcript_snapshot"
    assert hg.UNRESOLVED_CODES["HGVS_NEEDS_REFERENCE_SEQUENCE"][1] == "supply_reference_sequence"


def test_abstention_conversion_for_refused_and_unresolved_and_keyed():
    refused = hg.gate_hgvs("7:g.100C>T", build="hg38").to_abstention()
    assert isinstance(refused, Abstention) and refused.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN and refused.code == "E_HGVS_NO_ACCESSION"
    unresolved = hg.gate_hgvs("NC_000007.14:g.100del").to_abstention()
    assert unresolved.reason is AbstentionReason.AMBIGUOUS_MAPPING and unresolved.code == "HGVS_NEEDS_REFERENCE_SEQUENCE"
    with pytest.raises(ValueError):
        hg.gate_hgvs("NC_000007.14:g.100000100C>T").to_abstention()


def test_the_keyed_string_agrees_with_the_variant_key_library():
    from genoarch_interop.variant_key import normalise_variant

    gate = hg.gate_hgvs("NC_000023.11:g.2000000G>A")
    assert gate.key == normalise_variant("chrX", 2000000, "G", "A", build="GRCh38").key == "X-2000000-G-A"


@pytest.mark.parametrize("text", [
    "NM_000000.1:c.100A>G", "NM_123456789.12:c.-5_-3del", "NM_000000.1:c.100+5_100+6insAC", "NM_000000.1:c.*1dup", "NR_000000.1:n.100A>G",
    "NM_000000.1:c.100=", "NM_000000.1:c.100_101inv", "NM_000000.1:c.100delinsAT",
])
def test_every_c_string_s19_accepts_passes_the_gate_syntax_with_a_build(text):
    assert S19_HGVS_C.match(text)
    gate = hg.gate_hgvs(text, build="GRCh38")
    assert gate.code not in ("E_HGVS_SYNTAX", "E_HGVS_NO_ACCESSION", "E_HGVS_TYPE_MISMATCH"), gate.code


def test_the_gate_is_stricter_than_s19_for_m_strings_on_non_mitochondrial_accessions():
    assert S19_HGVS_C.match("NC_000007.14:m.100C>T")
    assert hg.gate_hgvs("NC_000007.14:m.100C>T").code == "E_HGVS_TYPE_MISMATCH"
