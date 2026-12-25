"""Attaching the keys and calls of a VCF and the people of a PED to a case."""
import json

import pytest
from genoarch_interop import ASSEMBLE_CODES, AttachResult, attach_genotypes, link_members, read_ped, read_vcf
from genoarch_schema import CaseSpec

from .helpers import fixture_text

T = "\t"
VCF = fixture_text("vcf", "trio_grch38.synthetic.vcf")
PED = fixture_text("ped", "trio.synthetic.ped")


def base_case(**kw):
    return CaseSpec(case_id="case_synth00001", created_year=2026, requested_stages=["phenotype_rank"], **kw)


def vcf_text(n_keys, samples=("SYN-P", "SYN-F", "SYN-M")):
    columns = T.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", *samples])
    rows = [T.join(["chr7", str(100000100 + 10 * i), ".", "C", "T", "50", "PASS", ".", "GT", *["0/1"] * len(samples)]) for i in range(n_keys)]
    return "\n".join(["##fileformat=VCFv4.2", "##contig=<ID=chr7,length=159345973>", columns, *rows]) + "\n"


def calls_by_key(case):
    return {v.key: v.calls for v in case.variants}


def test_a_trio_vcf_and_ped_become_variants_with_calls_by_member_a_pedigree_and_the_build():
    out = attach_genotypes(base_case(), read_vcf(VCF, include_genotypes=True, assume_left_aligned=True), read_ped(PED))
    assert out.ok and out.code is None and isinstance(out, AttachResult)
    case = out.case
    assert case.assembly == "GRCh38" and [m.id for m in case.pedigree] == ["F", "M", "P"]
    calls = calls_by_key(case)
    assert calls["7-100000100-C-T"] == {"F": "het", "M": "ref", "P": "het"} and calls["7-100000400-A-AA"] == {"F": "het", "M": "het", "P": "hom"}
    assert calls["X-2000000-G-A"] == {"F": "ref", "M": "ref", "P": "hemi"} and calls["7-100000800-G-A"]["P"] == "nocall"
    assert list(calls) == sorted(calls)


def test_without_genotypes_every_variant_has_only_a_nocall_for_the_proband():
    out = attach_genotypes(base_case(), read_vcf(VCF), read_ped(PED))
    assert out.ok and all(v.calls == {"P": "nocall"} for v in out.case.variants) and out.warnings["PROBAND_CALL_ADDED_NOCALL"] == len(out.case.variants)


def test_the_input_case_is_not_changed_and_the_result_is_a_new_valid_case():
    case = base_case()
    out = attach_genotypes(case, read_vcf(VCF, include_genotypes=True), read_ped(PED))
    assert case.variants == [] and case.pedigree == [] and case.assembly is None
    assert CaseSpec.model_validate(out.case.model_dump(mode="json")).spec_hash() == out.case.spec_hash() != case.spec_hash()


@pytest.mark.parametrize(("vcf", "ped", "code"), [
    (None, None, "E_VCF_NOT_READ"),
    (read_vcf("##fileformat=VCFv4.2\n"), None, "E_VCF_NOT_READ"),
    (read_vcf(VCF), read_ped(""), "E_PED_NOT_READ"),
])
def test_a_missing_or_refused_input_refuses_the_attachment(vcf, ped, code):
    out = attach_genotypes(base_case(), vcf, ped)
    assert not out.ok and out.case is None and out.code == code and code in ASSEMBLE_CODES


@pytest.mark.parametrize("existing", [{"assembly": "GRCh38"}, {"variants": [{"key": "7-100-C-T"}]}, {"pedigree": [{"id": "P"}]}])
def test_a_case_that_already_has_genotype_data_is_not_overwritten(existing):
    assert attach_genotypes(base_case(**existing), read_vcf(VCF), None).code == "E_CASE_HAS_GENOTYPES"


def test_more_than_25_distinct_keys_are_refused_and_exactly_25_are_accepted():
    assert attach_genotypes(base_case(), read_vcf(vcf_text(26), include_genotypes=True), read_ped(PED)).code == "E_CAP_VARIANTS"
    assert attach_genotypes(base_case(), read_vcf(vcf_text(25), include_genotypes=True), read_ped(PED)).ok


def test_one_sample_and_no_pedigree_is_the_proband_and_gets_no_pedigree():
    out = attach_genotypes(base_case(), read_vcf(vcf_text(2, samples=("SOLO",)), include_genotypes=True))
    assert out.ok and out.case.pedigree == [] and [v.calls for v in out.case.variants] == [{"P": "het"}, {"P": "het"}]


def test_several_samples_and_no_pedigree_needs_the_proband_sample_named():
    vcf = read_vcf(vcf_text(1), include_genotypes=True)
    assert attach_genotypes(base_case(), vcf).code == "E_PROBAND_SAMPLE_UNKNOWN"
    assert attach_genotypes(base_case(), vcf, proband_sample="NOT-A-SAMPLE").code == "E_PROBAND_SAMPLE_NOT_FOUND"
    out = attach_genotypes(base_case(), vcf, proband_sample="SYN-F")
    assert out.ok and out.case.variants[0].calls == {"P": "het"} and out.warnings == {"SAMPLE_NOT_IN_PEDIGREE": 2}


def test_links_connect_sample_names_to_pedigree_ids_and_unlinked_samples_are_dropped_with_a_count():
    vcf = read_vcf(vcf_text(1, samples=("SM1", "SM2", "SM3", "SM4")), include_genotypes=True)
    out = attach_genotypes(base_case(), vcf, read_ped(PED), links={"SM1": "SYN-P", "SM2": "SYN-F", "SM3": "SYN-M"})
    assert out.ok and out.warnings == {"SAMPLE_NOT_IN_PEDIGREE": 1} and out.case.variants[0].calls == {"F": "het", "M": "het", "P": "het"}


def test_link_members_maps_pseudonyms_to_member_ids():
    vcf = read_vcf(VCF, include_genotypes=True)
    mapping, warnings = link_members(vcf, read_ped(PED))
    assert mapping == {"V1": "P", "V2": "F", "V3": "M"} and warnings == {}


def test_conflicting_calls_for_one_key_become_a_nocall_and_agreeing_ones_merge():
    columns = T.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", "SYN-P"])
    head = ["##fileformat=VCFv4.2", "##contig=<ID=chr7,length=159345973>", columns]
    same = T.join(["chr7", "100000100", ".", "C", "T", "50", "PASS", ".", "GT", "0/1"])
    other = T.join(["chr7", "100000100", ".", "C", "T", "50", "PASS", ".", "GT", "1/1"])
    merged = attach_genotypes(base_case(), read_vcf("\n".join(head + [same, same]) + "\n", include_genotypes=True))
    assert merged.case.variants[0].calls == {"P": "het"} and merged.warnings == {}
    conflict = attach_genotypes(base_case(), read_vcf("\n".join(head + [same, other]) + "\n", include_genotypes=True))
    assert conflict.case.variants[0].calls == {"P": "nocall"} and conflict.warnings == {"CALL_CONFLICT": 1}


def test_a_proband_sex_that_disagrees_with_the_case_is_a_warning_not_a_change():
    out = attach_genotypes(base_case(sex="M"), read_vcf(VCF), read_ped(PED))
    assert out.ok and out.case.sex == "M" and out.warnings["PROBAND_SEX_DISAGREES"] == 1


def test_refusal_to_abstention_and_no_names_anywhere():
    a = attach_genotypes(base_case(), None).to_abstention()
    assert a.code == "E_VCF_NOT_READ"
    with pytest.raises(ValueError):
        attach_genotypes(base_case(), read_vcf(VCF), read_ped(PED)).to_abstention()
    out = attach_genotypes(base_case(), read_vcf(VCF, include_genotypes=True), read_ped(PED))
    shown = out.case.model_dump_json() + json.dumps(out.warnings)
    assert "SYN-" not in shown and "V1" not in shown


def test_the_result_is_deterministic():
    a = attach_genotypes(base_case(), read_vcf(VCF, include_genotypes=True), read_ped(PED))
    b = attach_genotypes(base_case(), read_vcf(VCF, include_genotypes=True), read_ped(PED))
    assert a.case.model_dump_json() == b.case.model_dump_json() and a.warnings == b.warnings
