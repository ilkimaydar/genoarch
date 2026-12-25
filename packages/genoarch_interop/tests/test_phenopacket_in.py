"""The Phenopacket importer (strict and report modes) on top of IMP01, with SYNTHETIC documents only."""

import copy
import inspect
import json

import pytest
from genoarch_interop import IMPORT_CODES, import_phenopacket
from genoarch_interop import phenopacket_in as pin
from genoarch_schema import Abstention, AbstentionReason, CaseSpec, from_phenopacket
from genoarch_schema.case import Member, VariantEntry

from .helpers import fixture_json, genomic_interpretation, meta, person, phenopacket, trio_family, vcf_record

CASE = {"case_id": "case_synth00001", "created_year": 2026}


def strict(doc, **kw):
    return import_phenopacket(doc, **{**CASE, **kw})


def codes(result):
    return [f.code for f in result.findings if f.severity == "refusal"]


def warns(result):
    return {f.code: f.count for f in result.findings if f.severity == "warning"}


def snv(pos=100000100, state="GENO:0000135", assembly="hg38", subject="SYN-P", status="CANDIDATE"):
    return genomic_interpretation(vcf=vcf_record(pos=pos, assembly=assembly), state=state, subject=subject, status=status)


# ---- what IMP01 already did, and what this layer adds -------------------------------------------------------------------------


def test_this_layer_composes_imp01_and_does_not_copy_it():
    assert pin.from_phenopacket is from_phenopacket
    assert "genoarch_schema" in inspect.getsourcefile(from_phenopacket)
    source = inspect.getsource(pin)
    assert "def from_phenopacket" not in source and "def to_phenopacket" not in source


def test_a_phenotype_only_file_gives_the_same_case_hash_as_imp01_alone():
    doc = phenopacket(present=("HP:0001250", "HP:0001263"), excluded=("HP:0001252",))
    ours = strict(doc)
    theirs = from_phenopacket(doc, case_id=CASE["case_id"], created_year=2026, requested_stages=["phenotype_rank"])
    assert ours.case.spec_hash() == theirs.case.spec_hash()
    assert ours.case.question_view() == theirs.case.question_view()
    assert [(t.hpo_id, t.status) for t in ours.case.phenotype_terms] == [("HP:0001250", "present"), ("HP:0001252", "excluded"), ("HP:0001263", "present")]


def test_the_minimal_file_imports_with_no_warnings_and_a_report():
    result = strict(phenopacket())
    assert result.refusal is None and result.case is not None and result.findings == []
    assert result.report["profile"] == "phenopacket-v2/in/1" and result.report["source_type"] == "Phenopacket" and result.report["refusals"] == []
    assert result.report["spec_hash"] == result.case.spec_hash()


# ---- refusals (SF4: Cohort, v1, contradiction, mixed builds, proband missing from the pedigree, caps) ----------------------------


def cohort():
    return {"id": "c", "members": [phenopacket()], "metaData": meta()}


def proband_missing():
    doc = trio_family()
    doc["pedigree"]["persons"] = doc["pedigree"]["persons"][1:]
    return doc


def duplicate_ids():
    doc = trio_family()
    doc["pedigree"]["persons"].append(person("SYN-F"))
    return doc


def parent_unlisted():
    doc = trio_family()
    doc["pedigree"]["persons"][0]["paternalId"] = "SYN-NOBODY"
    return doc


def relative_unlisted():
    doc = trio_family()
    doc["relatives"].append({"id": "x", "subject": {"id": "SYN-X"}, "metaData": meta()})
    return doc


def loop():
    doc = trio_family()
    doc["pedigree"]["persons"][1]["paternalId"] = "SYN-P"
    return doc


def too_many_people():
    doc = trio_family()
    doc["pedigree"]["persons"] += [person(f"SYN-X{i}") for i in range(10)]
    return doc


def too_many_relatives():
    doc = trio_family()
    doc["relatives"] += [{"id": f"r{i}", "subject": {"id": f"SYN-R{i}"}, "metaData": meta()} for i in range(11)]
    return doc


def over_variants(n=26):
    return phenopacket(variants=[snv(100000100 + 10 * i) for i in range(n)])


REFUSALS = [
    ("cohort", cohort, "E_COHORT"),
    ("v1-no-version", lambda: phenopacket(version=None), "E_VERSION"),
    ("v1-label", lambda: phenopacket(version="1.0.0"), "E_VERSION"),
    ("version-4-parts", lambda: phenopacket(version="2.0.2.1"), "E_VERSION"),
    ("version-3", lambda: phenopacket(version="3.0"), "E_VERSION"),
    ("version-20", lambda: phenopacket(version="20"), "E_VERSION"),
    ("contradiction", lambda: phenopacket(present=("HP:0001250",), excluded=("HP:0001250",)), "E_CONTRADICTION"),
    ("mixed-builds", lambda: phenopacket(variants=[snv(assembly="hg38"), snv(100000200, assembly="hg19")]), "E_ASSEMBLY"),
    ("proband-missing", proband_missing, "E_PEDIGREE"),
    ("duplicate-id", duplicate_ids, "E_PEDIGREE"),
    ("parent-unlisted", parent_unlisted, "E_PEDIGREE"),
    ("relative-unlisted", relative_unlisted, "E_PEDIGREE"),
    ("parent-loop", loop, "E_PEDIGREE"),
    ("no-pedigree-in-family", lambda: {k: v for k, v in trio_family().items() if k != "pedigree"}, "E_PEDIGREE"),
    ("61-present-terms", lambda: phenopacket(present=tuple(f"HP:{i:07d}" for i in range(1, 62))), "E_CAP_TERMS"),
    ("121-excluded-terms", lambda: phenopacket(present=(), excluded=tuple(f"HP:{i:07d}" for i in range(1, 122))), "E_CAP_TERMS"),
    ("26-variants", over_variants, "E_CAP_VARIANTS"),
    ("13-people", too_many_people, "E_CAP_PEDIGREE"),
    ("12-relatives", too_many_relatives, "E_CAP_PEDIGREE"),
    ("not-an-object", lambda: [1, 2], "E_DOCUMENT"),
    ("features-not-a-list", lambda: {**phenopacket(), "phenotypicFeatures": "none"}, "E_DOCUMENT"),
    ("proband-not-an-object", lambda: {"proband": 5, "metaData": meta()}, "E_DOCUMENT"),
    ("bad-hpo-id", lambda: phenopacket(present=("HP:12",)), "E_TERM"),
]


@pytest.mark.parametrize(("name", "make", "code"), REFUSALS, ids=[r[0] for r in REFUSALS])
def test_strict_mode_refuses_with_a_named_code(name, make, code):
    result = strict(make())
    assert result.case is None and result.report is None and result.client_only is None
    assert isinstance(result.refusal, Abstention) and result.refusal.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN
    assert result.refusal.code == code and code in IMPORT_CODES
    assert [a.action for a in result.refusal.resolves_with] == list(IMPORT_CODES[code][1])


@pytest.mark.parametrize(("name", "make", "code"), REFUSALS, ids=[r[0] for r in REFUSALS])
def test_report_mode_lists_the_same_refusal_and_makes_no_case(name, make, code):
    result = import_phenopacket(make(), mode="report")
    assert result.case is None and result.refusal is None and result.mode == "report"
    assert code in [r["code"] for r in result.report["refusals"]]


def test_exactly_25_variants_and_exactly_the_term_caps_are_accepted():
    assert strict(over_variants(25)).case is not None
    assert strict(phenopacket(present=tuple(f"HP:{i:07d}" for i in range(1, 61)), excluded=tuple(f"HP:{i:07d}" for i in range(100, 220)))).case is not None


def test_caps_equal_the_casespec_limits():
    assert pin.MAX_VARIANTS == CaseSpec.model_fields["variants"].metadata[0].max_length
    from genoarch_interop.pedigree import MAX_PEDIGREE

    assert MAX_PEDIGREE == CaseSpec.model_fields["pedigree"].metadata[0].max_length


def test_strict_mode_reports_the_first_refusal_in_the_fixed_order_and_report_mode_lists_all():
    doc = phenopacket(present=("HP:0001250",), excluded=("HP:0001250",), variants=[snv(assembly="hg38"), snv(100000200, assembly="hg19")])
    assert strict(doc).refusal.code == "E_CONTRADICTION"
    assert [r["code"] for r in import_phenopacket(doc, mode="report").report["refusals"]] == ["E_CONTRADICTION", "E_ASSEMBLY"]
    assert list(IMPORT_CODES)[:7] == ["E_DOCUMENT", "E_COHORT", "E_VERSION", "E_TERM", "E_CONTRADICTION", "E_PEDIGREE", "E_ASSEMBLY"]


def test_report_mode_never_makes_a_case_even_for_a_clean_file():
    result = import_phenopacket(trio_family(), mode="report")
    assert result.case is None and result.refusal is None and result.report["refusals"] == [] and result.report["spec_hash"] is None
    assert result.report["pedigree"] == {"members": 3}


def test_report_mode_needs_no_case_id_and_strict_mode_does():
    assert import_phenopacket(phenopacket(), mode="report").report["mode"] == "report"
    with pytest.raises(ValueError):
        import_phenopacket(phenopacket())
    with pytest.raises(ValueError):
        import_phenopacket(phenopacket(), mode="loose", **CASE)


def test_refusal_text_is_fixed_and_never_echoes_the_input():
    secret = "ZQXSECRETTERM"
    result = strict(phenopacket(present=("HP:" + secret,)))
    assert result.refusal.code == "E_TERM" and secret not in result.refusal.detail
    result = strict({**phenopacket(), "id": secret, "members": []})
    assert secret not in result.refusal.detail and secret not in repr(result)


# ---- version labels ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("label", ["2", "2.0", "2.0.2", "2.1", "2.0.0"])
def test_version_labels_two_dot_nought_and_friends_are_accepted_and_written_as_2_0(label):
    result = strict(phenopacket(version=label))
    assert result.case is not None and result.report["schema_version_read"] == label and result.report["schema_version_written"] == "2.0"


@pytest.mark.parametrize("label", ["", "two", "v2", "2.", "2.0.", "1", "1.0", "2.0.2.1", "02", "2.x", "2,0"])
def test_malformed_version_labels_are_refused(label):
    assert strict(phenopacket(version=label)).refusal.code == "E_VERSION"


def test_a_family_takes_its_version_from_any_block_and_refuses_a_bad_one_anywhere():
    doc = trio_family()
    doc["relatives"][0]["metaData"]["phenopacketSchemaVersion"] = "1.0.0"
    assert strict(doc).refusal.code == "E_VERSION"
    doc = trio_family()
    del doc["proband"]["metaData"]["phenopacketSchemaVersion"]
    assert strict(doc).case is not None  # the family block says 2.0


# ---- variants ----------------------------------------------------------------------------------------------------------------


def test_vcf_record_becomes_a_key_with_the_allelic_state_as_the_call_and_the_build_as_the_assembly():
    result = strict(phenopacket(variants=[snv(state="GENO:0000136")]))
    assert result.case.assembly == "GRCh38" and [(v.key, v.calls) for v in result.case.variants] == [("7-100000100-C-T", {"P": "hom"})]


@pytest.mark.parametrize(("state", "call"), [("GENO:0000135", "het"), ("GENO:0000136", "hom"), ("GENO:0000134", "hemi"), (None, "nocall")])
def test_geno_states_map_to_calls(state, call):
    assert strict(phenopacket(variants=[snv(state=state)])).case.variants[0].calls == {"P": call}


def test_an_unknown_allelic_state_is_a_nocall_with_a_warning():
    result = strict(phenopacket(variants=[snv(state="GENO:9999999")]))
    assert result.case.variants[0].calls == {"P": "nocall"} and warns(result) == {"ALLELIC_STATE_UNMAPPED": 1}


def test_the_position_may_be_a_decimal_string_as_protobuf_json_writes_it():
    assert strict(phenopacket(variants=[snv(pos="100000100")])).case.variants[0].key == "7-100000100-C-T"
    assert strict(phenopacket(variants=[genomic_interpretation(vcf=vcf_record(pos="1e5"))])).case.variants == []


def test_chr_prefix_bare_contigs_and_the_mitochondrion_are_read():
    doc = phenopacket(
        variants=[
            genomic_interpretation(vcf=vcf_record(chrom="7", pos=100000100)),
            genomic_interpretation(vcf=vcf_record(chrom="chrX", pos=2000000, ref="G", alt="A")),
            genomic_interpretation(vcf=vcf_record(chrom="chrM", pos=5000, ref="A", alt="G")),
            genomic_interpretation(vcf=vcf_record(chrom="MT", pos=8993, ref="T", alt="G")),
        ]
    )
    assert [v.key for v in strict(doc).case.variants] == ["7-100000100-C-T", "MT-5000-A-G", "MT-8993-T-G", "X-2000000-G-A"]


def test_hgvs_g_with_an_nc_accession_gives_a_key_and_the_build():
    result = strict(phenopacket(variants=[genomic_interpretation(hgvs=("hgvs.g", "NC_000007.14:g.100000100C>T"))]))
    assert result.case.variants[0].key == "7-100000100-C-T" and result.case.assembly == "GRCh38" and result.report["variants"]["from_hgvs_g"] == 1


def test_hgvs_g_and_a_vcf_record_that_name_different_builds_are_a_mixed_build():
    doc = phenopacket(variants=[genomic_interpretation(hgvs=("hgvs.g", "NC_000007.13:g.100000100C>T")), snv(100000200, assembly="hg38")])
    assert strict(doc).refusal.code == "E_ASSEMBLY"


def test_hgvs_c_is_never_converted_it_is_listed_as_unresolved_and_counted():
    result = strict(phenopacket(variants=[genomic_interpretation(hgvs=("hgvs.c", "NM_000000.1:c.100A>G"))]))
    assert result.case.variants == [] and result.case.assembly is None
    assert warns(result) == {"VARIANT_NEEDS_NORMALISATION": 1}
    assert result.report["variants"] == {"keyed": 0, "unresolved": 1, "unresolved_by_code": {"HGVS_NEEDS_TRANSCRIPT_SNAPSHOT": 1}, "from_hgvs_g": 0}


@pytest.mark.parametrize(
    ("variant", "code"),
    [
        (genomic_interpretation(), "VARIANT_NO_RECORD"),
        (genomic_interpretation(vcf=vcf_record(chrom="chrUn_x")), "E_CONTIG_UNKNOWN"),
        (genomic_interpretation(vcf=vcf_record(ref="N")), "E_ALLELE_AMBIGUOUS_BASE"),
        (genomic_interpretation(vcf=vcf_record(alt="<DEL>")), "E_SYMBOLIC_ALLELE"),
        (genomic_interpretation(vcf=vcf_record(ref="A", alt="AA")), "E_ALIGNMENT_UNVERIFIED"),
        (genomic_interpretation(vcf=vcf_record(assembly="T2T-CHM13v2.0")), "E_BUILD_UNSUPPORTED"),
        (genomic_interpretation(vcf=vcf_record(pos=159345974)), "E_POS_OUT_OF_RANGE"),
        (genomic_interpretation(subject="SYN-SOMEONE-ELSE", vcf=vcf_record()), "VARIANT_SUBJECT_MISMATCH"),
        (genomic_interpretation(hgvs=("hgvs.g", "chr7:g.100C>T")), "E_HGVS_NO_ACCESSION"),
        (genomic_interpretation(hgvs=("hgvs.g", "NC_000007.14:g.100del")), "HGVS_NEEDS_REFERENCE_SEQUENCE"),
    ],
)
def test_a_variant_without_a_usable_key_is_listed_as_unresolved_never_guessed(variant, code):
    result = strict(phenopacket(variants=[variant]))
    assert result.case is not None and result.case.variants == []
    assert result.report["variants"]["unresolved_by_code"] == {code: 1} and warns(result) == {"VARIANT_NEEDS_NORMALISATION": 1}


def test_an_unaligned_indel_is_keyed_when_the_caller_asserts_or_supplies_the_reference():
    doc = phenopacket(variants=[genomic_interpretation(vcf=vcf_record(ref="A", alt="AA"))])
    assert strict(doc, assume_left_aligned=True).case.variants[0].key == "7-100000100-A-AA"
    window = {"seq": "GCTTTTTT", "start": 100000093}

    def fetch(contig, start, end):
        return window["seq"][start - window["start"] : end - window["start"] + 1]

    doc = phenopacket(variants=[genomic_interpretation(vcf=vcf_record(pos=100000099, ref="TT", alt="T"))])
    assert strict(doc, reference=fetch).case.variants[0].key == "7-100000094-CT-C"


def test_a_causal_status_in_the_source_is_dropped_with_a_warning_not_carried():
    result = strict(phenopacket(variants=[snv(status="CAUSATIVE")]))
    assert warns(result) == {"VARIANT_STATUS_CAUSAL_IN_SOURCE": 1} and "CAUSATIVE" not in result.case.model_dump_json()


def test_duplicate_keys_merge_and_conflicting_calls_become_nocall():
    result = strict(phenopacket(variants=[snv(state="GENO:0000135"), snv(state="GENO:0000135")]))
    assert [(v.key, v.calls) for v in result.case.variants] == [("7-100000100-C-T", {"P": "het"})]
    result = strict(phenopacket(variants=[snv(state="GENO:0000135"), snv(state="GENO:0000136")]))
    assert result.case.variants[0].calls == {"P": "nocall"} and warns(result) == {"CALL_CONFLICT": 1}


# ---- families ----------------------------------------------------------------------------------------------------------------


def test_a_family_gets_a_pseudonymous_pedigree_and_the_map_goes_to_the_caller_only():
    result = strict(trio_family())
    assert [(m.id, m.father, m.mother, m.sex, m.affected) for m in result.case.pedigree] == [
        ("F", None, None, "M", "unaffected"),
        ("M", None, None, "F", "unaffected"),
        ("P", "F", "M", "F", "affected"),
    ]
    assert result.client_only.id_map == {"SYN-P": "P", "SYN-F": "F", "SYN-M": "M"}
    shown = repr(result) + result.case.model_dump_json() + json.dumps(result.report)
    assert not any(name in shown for name in ("SYN-P", "SYN-F", "SYN-M", "SYN-FAM"))


def test_relatives_variants_become_member_calls_and_segregation_is_flagged_when_it_cannot_be_derived():
    doc = trio_family(phenopacket(variants=[snv(100000100, subject="SYN-P"), snv(100000200, subject="SYN-P")]))
    doc["relatives"][0]["interpretations"] = [{"id": "i", "diagnosis": {"genomicInterpretations": [snv(100000100, subject="SYN-F")]}}]
    result = strict(doc)
    calls = {v.key: v.calls for v in result.case.variants}
    assert calls == {"7-100000100-C-T": {"F": "het", "P": "het"}, "7-100000200-C-T": {"P": "het"}}
    assert warns(result) == {"SEGREGATION_NOT_DERIVABLE": 1}


def test_a_relative_only_variant_gets_a_nocall_for_the_proband():
    doc = trio_family()
    doc["relatives"][1]["interpretations"] = [{"id": "i", "diagnosis": {"genomicInterpretations": [snv(subject="SYN-M")]}}]
    result = strict(doc)
    assert result.case.variants[0].calls == {"M": "het", "P": "nocall"} and "PROBAND_CALL_ADDED_NOCALL" in warns(result)


def test_consanguinity_true_adds_the_hpo_term_that_s19_maps_it_to():
    result = strict(trio_family(consanguinity=True))
    assert ("HP:0025820", "present") in [(t.hpo_id, t.status) for t in result.case.phenotype_terms] and result.report["consanguinity"] == "YES"
    assert strict(trio_family(consanguinity=False)).report["consanguinity"] == "NO"
    assert HP_CONSANGUINITY not in [t.hpo_id for t in strict(trio_family(consanguinity=False)).case.phenotype_terms]
    assert strict(trio_family()).report["consanguinity"] == "UNKNOWN"


HP_CONSANGUINITY = "HP:0025820"


def test_the_flag_spelling_in_the_schema_is_read_and_the_correct_spelling_is_accepted_with_a_warning():
    doc = trio_family()
    doc["consanguineousParents"] = True
    result = strict(doc)
    assert result.report["consanguinity"] == "YES" and warns(result) == {"CONSANGUINITY_SPELLING_NOT_IN_SCHEMA": 1}
    doc = trio_family()
    doc["consanguinousParents"] = "yes"
    result = strict(doc)
    assert result.report["consanguinity"] == "UNKNOWN" and warns(result) == {"CONSANGUINITY_UNREADABLE": 1}


def test_a_true_flag_with_the_term_excluded_is_a_contradiction():
    doc = trio_family(phenopacket(excluded=(HP_CONSANGUINITY,)), consanguinity=True)
    assert strict(doc).refusal.code == "E_CONTRADICTION"


def test_the_flag_on_a_single_phenopacket_is_not_read():
    result = strict({**phenopacket(), "consanguinousParents": True})
    assert HP_CONSANGUINITY not in [t.hpo_id for t in result.case.phenotype_terms]


def test_proband_sex_comes_from_the_proband_subject_not_the_pedigree():
    doc = trio_family(phenopacket(sex="MALE"))
    assert strict(doc).case.sex == "M"


# ---- warnings and vocabulary -------------------------------------------------------------------------------------------------


def test_a_feature_that_is_not_an_hpo_term_is_dropped_with_a_warning_by_imp01():
    result = strict(phenopacket(present=("HP:0001250", "MONDO:0000001")))
    assert [t.hpo_id for t in result.case.phenotype_terms] == ["HP:0001250"] and warns(result) == {"NON_HPO_FEATURE_DROPPED": 1}


def test_sex_values_outside_male_and_female_are_folded_with_a_warning():
    assert warns(strict(phenopacket(sex="OTHER_SEX"))) == {"SEX_FOLDED_TO_UNKNOWN": 1}
    assert warns(strict(phenopacket(sex="UNKNOWN_SEX"))) == {}
    assert strict(phenopacket(sex="OTHER_SEX")).case.sex == "unknown"


def test_a_vocabulary_newer_than_the_as_of_date_is_a_warning():
    result = strict(phenopacket(hp="2026-12-09"), knowledge_asof="2026-01-01")
    assert warns(result) == {"VOCAB_NEWER_THAN_ASOF": 1} and result.case.knowledge_asof == "2026-01-01"
    assert warns(strict(phenopacket(hp="2026-12-09"), knowledge_asof="2026-12-23")) == {}


# ---- the drop report ----------------------------------------------------------------------------------------------------------


def test_identifier_and_answer_bearing_paths_are_dropped_and_listed_for_the_whole_family():
    result = strict(fixture_json("phenopackets", "family_planted.synthetic.json"))
    report = result.report
    assert {
        "subject.id",
        "subject.dateOfBirth",
        "subject.alternateIds[]",
        "metaData.createdBy",
        "id",
        "relatives[].subject.id",
        "family.pedigree.persons[].individualId",
        "family.id",
    } <= set(report["identifier_class_dropped"])
    assert {"interpretations[].diagnosis.disease.id", "interpretations[].progressStatus"} <= set(report["answer_bearing_fields_ignored"])
    assert all(isinstance(n, int) and n > 0 for n in report["dropped"].values())
    assert not any(k.startswith("phenotypicFeatures[].type") for k in report["dropped"])  # the terms are used, not dropped


def test_the_report_holds_paths_and_counts_never_values():
    result = strict(fixture_json("phenopackets", "family_planted.synthetic.json"))
    text = json.dumps(result.report)
    for seed in ("SYN-I16", "ZQX", "1970-01-01", "SYN-ALT", "SYN-CURATOR"):
        assert seed not in text


def test_the_drop_report_is_capped_with_an_other_paths_bucket():
    doc = phenopacket(extra={f"unknownField{i}": 1 for i in range(300)})
    report = strict(doc).report
    assert len(report["dropped"]) <= 201 and report["dropped"].get("<other_paths>", 0) >= 100


# ---- run options and determinism ------------------------------------------------------------------------------------------------


def test_run_options_flow_into_the_case():
    result = strict(
        phenopacket(), requested_stages=["phenotype_rank", "variant_filter"], engine_mode="symmetric", universe=["OMIM"], f1_case_ref="f1_ref_000001"
    )
    case = result.case
    assert (
        case.requested_stages == ["phenotype_rank", "variant_filter"]
        and case.engine_mode == "symmetric"
        and case.universe == ["OMIM"]
        and case.f1_case_ref == "f1_ref_000001"
    )


def test_the_same_input_gives_the_same_bytes_twice_and_the_input_is_not_changed():
    doc = fixture_json("phenopackets", "family_planted.synthetic.json")
    before = copy.deepcopy(doc)
    a, b = strict(doc), strict(copy.deepcopy(doc))
    assert doc == before
    assert a.case.model_dump_json() == b.case.model_dump_json() and json.dumps(a.report, sort_keys=True) == json.dumps(b.report, sort_keys=True)


def test_the_case_passes_the_casespec_rules_again_after_a_dump_and_load():
    case = strict(trio_family(phenopacket(variants=[snv()]))).case
    assert CaseSpec.model_validate(case.model_dump(mode="json")).spec_hash() == case.spec_hash()
    assert all(isinstance(m, Member) for m in case.pedigree) and all(isinstance(v, VariantEntry) for v in case.variants)
