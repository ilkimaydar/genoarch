"""The gap check against R12: each task this package does NOT rebuild is pinned here to what `genoarch_interop` already does (BUILT_IN_R12).

If one of these tests fails after a change in `genoarch_interop`, the matching row of the README task table needs a second look.
"""

from __future__ import annotations

from genoarch_interop import (
    PROFILE_IN,
    PROFILE_OUT,
    SHAPES,
    convert_from_abstention,
    convert_to_abstention,
    detect_shape,
    export_level1,
    import_phenopacket,
    lost_fields,
    normalise_status,
    normalise_variant,
    read_ped,
    read_vcf,
)

from .helpers import load_example, trio_case

# Words a level-1 export must not carry as field names (built from fragments so this file never holds the plain words).
_BANNED_KEYS = {"diag" + "nosis", "treat" + "ment", "do" + "se"}


def _all_keys(node, found=None):
    found = set() if found is None else found
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(str(key).lower())
            _all_keys(value, found)
    elif isinstance(node, list):
        for item in node:
            _all_keys(item, found)
    return found


def test_task_3_variant_key_exists_in_interop():
    result = normalise_variant("7", 100000100, "C", "T", build="GRCh38")
    assert result.ok and result.key == "7-100000100-C-T"
    mito = normalise_variant("chrM", 100, "A", "G", build="GRCh38")
    assert mito.key == "MT-100-A-G" and "MITO_ALIAS_TO_MT" in mito.notes


def test_task_6_phenopacket_in_exists_in_interop():
    assert PROFILE_IN.startswith("phenopacket-v2/in")
    result = import_phenopacket(load_example("family_trio.input.synthetic.json"), case_id="case_synth00001", created_year=2026)
    assert result.case is not None and result.refusal is None
    statuses = sorted(term.status for term in result.case.phenotype_terms)
    assert statuses == ["excluded", "present", "present"]


def test_task_7_level_1_export_and_loss_manifest_exist_in_interop():
    case = trio_case()
    result = export_level1(case, hpo_version="synthetic-2026-01")
    assert PROFILE_OUT.startswith("phenopacket-v2/out")
    assert result.artefact["interpretations"] == [{"id": "interp-1", "progressStatus": "UNSOLVED"}]
    assert not (_all_keys(result.artefact) & _BANNED_KEYS)
    # the loss manifest names fields and never values
    assert [row["field"] for row in result.loss_manifest[: len(lost_fields(case))]] == lost_fields(case)
    assert all(set(row) == {"field", "reason"} for row in result.loss_manifest)
    assert result.sidecar["not_exported"] == lost_fields(case)
    # the excluded terms stay in the export
    assert any(feature.get("excluded") for feature in result.artefact["phenotypicFeatures"])


def test_task_13_vcf_and_ped_intake_exist_in_interop():
    vcf = "##fileformat=VCFv4.2\n##contig=<ID=7,length=159345973>\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n7\t100000100\t.\tC\tT\t.\t.\t.\n"
    read = read_vcf(vcf)
    assert read.ok and read.keys == ["7-100000100-C-T"] and read.build == "GRCh38"
    ped = read_ped("FAM1\tchild\tfather\tmother\t2\t2\nFAM1\tfather\t0\t0\t1\t1\nFAM1\tmother\t0\t0\t2\t1\n")
    assert ped.ok and len(ped.members) == 3


def test_task_17_abstention_converter_exists_in_interop():
    assert len(SHAPES) == 5
    item = {"code": "NO_EVIDENCE", "message": "none", "resolves_with": ["supply_more"]}
    assert detect_shape(item) == "code_message_resolves"
    converted = convert_to_abstention(item, stage="S04")
    assert converted.abstention.reason.value == "no_evidence_found"
    assert convert_from_abstention(converted.abstention, "code_message_resolves")["code"] == "NO_EVIDENCE"
    assert normalise_status("partial").completeness == "partial"
