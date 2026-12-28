"""PII canary: identifiers planted in every input survive into no output, log or file. Only `client_only` may hold the caller's own ids."""

import builtins
import copy
import json

import pytest
from genoarch_interop import (
    attach_genotypes,
    export_level1,
    import_phenopacket,
    read_ped,
    read_vcf,
)
from genoarch_schema import CaseSpec

from .helpers import genomic_interpretation, phenopacket, trio_family, vcf_record

SEEDS = {
    name: f"ZQX{name.upper()}7"
    for name in (
        "id",
        "subject",
        "alt",
        "birth",
        "cause",
        "feature",
        "label",
        "evidence",
        "creator",
        "submitter",
        "update",
        "extref",
        "measure",
        "biosample",
        "file",
        "disease",
        "interp",
        "variantid",
        "variantlabel",
        "variantdesc",
        "rsid",
        "info",
        "family",
        "father",
        "mother",
        "sibling",
        "medical",
        "extension",
        "hgvsc",
        "attrkey",
        "extkey",
        "relkey",
    )
}


def seeded_phenopacket():
    p = phenopacket(
        present=("HP:0001250", "HP:0001263"),
        excluded=("HP:0001252",),
        subject=SEEDS["subject"],
        pid=SEEDS["id"],
        variants=[
            genomic_interpretation(
                vcf={**vcf_record(), "id": SEEDS["rsid"], "info": SEEDS["info"], "qual": 50, "filter": SEEDS["info"]}, subject=SEEDS["subject"]
            ),
            genomic_interpretation(hgvs=("hgvs.c", f"NM_000000.1:c.{SEEDS['hgvsc']}"), subject=SEEDS["subject"]),
        ],
    )
    p["subject"].update(
        {
            "alternateIds": [SEEDS["alt"]],
            "dateOfBirth": f"1970-01-01T00:00:00Z{SEEDS['birth']}",
            "vitalStatus": {"status": "DECEASED", "causeOfDeath": {"label": SEEDS["cause"]}},
            "timeAtLastEncounter": {"age": {"iso8601duration": "P6Y"}},
        }
    )
    p["phenotypicFeatures"][0].update(
        {
            "description": SEEDS["feature"],
            "type": {"id": "HP:0001250", "label": SEEDS["label"]},
            "evidence": [{"evidenceCode": {"id": "ECO:0000033"}, "reference": {"id": SEEDS["evidence"], "description": SEEDS["evidence"]}}],
        }
    )
    p["metaData"].update(
        {
            "createdBy": SEEDS["creator"],
            "submittedBy": SEEDS["submitter"],
            "updates": [{"timestamp": "2026-01-01T00:00:00Z", "comment": SEEDS["update"]}],
            "externalReferences": [{"id": SEEDS["extref"], "description": SEEDS["extref"]}],
        }
    )
    p["measurements"] = [{"description": SEEDS["measure"], "assay": {"id": "LOINC:1", "label": SEEDS["measure"]}}]
    p["biosamples"] = [{"id": SEEDS["biosample"], "individualId": SEEDS["subject"]}]
    p["files"] = [
        {
            "uri": f"file:///{SEEDS['file']}",
            "individualToFileIdentifiers": {SEEDS["subject"]: SEEDS["file"]},
            "fileAttributes": {SEEDS["attrkey"]: "v"},
        }
    ]
    p["diseases"] = [{"term": {"id": "MONDO:0000001", "label": SEEDS["disease"]}}]
    p["medicalActions"] = [{"treatment": {"agent": {"label": SEEDS["medical"]}}}]
    p["interpretations"][0]["id"] = SEEDS["interp"]
    p["interpretations"][0]["diagnosis"]["disease"]["label"] = SEEDS["disease"]
    descriptor = p["interpretations"][0]["diagnosis"]["genomicInterpretations"][0]["variantInterpretation"]["variationDescriptor"]
    descriptor.update(
        {
            "id": SEEDS["variantid"],
            "label": SEEDS["variantlabel"],
            "description": SEEDS["variantdesc"],
            "extensions": [{"name": SEEDS["extension"], "value": {SEEDS["extkey"]: SEEDS["extension"]}}],
        }
    )
    return p


def seeded_family():
    doc = trio_family(seeded_phenopacket())
    doc["id"] = SEEDS["family"]
    doc["relatives"][0]["subject"]["id"] = SEEDS["father"]
    doc["relatives"][1]["subject"]["id"] = SEEDS["mother"]
    doc["relatives"][0]["files"] = [{"uri": "file:///x", "individualToFileIdentifiers": {SEEDS["relkey"]: "x"}}]
    doc["relatives"].append({"id": "r3", "subject": {"id": SEEDS["sibling"]}, "metaData": doc["metaData"]})
    doc["pedigree"]["persons"] = [
        {
            "familyId": SEEDS["family"],
            "individualId": SEEDS["subject"],
            "paternalId": SEEDS["father"],
            "maternalId": SEEDS["mother"],
            "sex": "FEMALE",
            "affectedStatus": "AFFECTED",
        },
        {"familyId": SEEDS["family"], "individualId": SEEDS["father"], "paternalId": "0", "maternalId": "0", "sex": "MALE", "affectedStatus": "UNAFFECTED"},
        {"familyId": SEEDS["family"], "individualId": SEEDS["mother"], "paternalId": "0", "maternalId": "0", "sex": "FEMALE", "affectedStatus": "UNAFFECTED"},
        {
            "familyId": SEEDS["family"],
            "individualId": SEEDS["sibling"],
            "paternalId": SEEDS["father"],
            "maternalId": SEEDS["mother"],
            "sex": "MALE",
            "affectedStatus": "UNKNOWN_STATUS",
        },
    ]
    return doc


def leaks(text):
    return sorted(name for name, seed in SEEDS.items() if seed in text)


def test_the_seeds_are_in_the_input_so_the_canary_means_something():
    assert len(leaks(json.dumps(seeded_family()))) == len(SEEDS)


@pytest.mark.parametrize("make", [seeded_phenopacket, seeded_family], ids=["phenopacket", "family"])
def test_no_seed_survives_into_the_case_report_findings_or_export(make):
    result = import_phenopacket(make(), case_id="case_synth00001", created_year=2026)
    assert result.case is not None, result.refusal
    exported = export_level1(result.case, hpo_version="2026-12-09")
    outputs = [
        result.case.model_dump_json(),
        json.dumps(result.report),
        repr(result),
        repr(result.findings),
        exported.to_json(),
        repr(exported),
        repr(result.case),
    ]
    assert [leaks(o) for o in outputs] == [[]] * len(outputs)


@pytest.mark.parametrize("make", [seeded_phenopacket, seeded_family], ids=["phenopacket", "family"])
def test_no_seed_survives_into_a_refusal_or_a_report_mode_result(make):
    doc = make()
    doc["metaData"]["phenopacketSchemaVersion"] = "1.0.0"
    refused = import_phenopacket(doc, case_id="case_synth00001", created_year=2026)
    assert refused.refusal is not None and leaks(refused.refusal.model_dump_json() + repr(refused)) == []
    reported = import_phenopacket(make(), mode="report")
    assert reported.case is None and leaks(json.dumps(reported.report) + repr(reported)) == []


def test_only_client_only_holds_the_callers_own_ids():
    result = import_phenopacket(seeded_family(), case_id="case_synth00001", created_year=2026)
    assert set(result.client_only.id_map) == {SEEDS["subject"], SEEDS["father"], SEEDS["mother"], SEEDS["sibling"]}
    assert sorted(result.client_only.id_map.values()) == ["F", "M", "P", "S1"]


def test_an_exported_file_read_again_shows_none_of_the_seeds():
    case = import_phenopacket(seeded_family(), case_id="case_synth00001", created_year=2026).case
    exported = export_level1(case, hpo_version="2026-12-09")
    again = import_phenopacket(exported.artefact, case_id="case_synth00002", created_year=2026)
    assert leaks(again.case.model_dump_json() + json.dumps(again.report)) == []


def test_seeds_planted_in_vcf_headers_samples_and_ped_ids_stay_out_of_every_output():
    t = "\t"
    header = [
        "##fileformat=VCFv4.2",
        f"##reference=file:///{SEEDS['file']}.fa",
        f'##commandline="run --sample {SEEDS["subject"]}"',
        f"##fileDate={SEEDS['birth']}",
        f"##source={SEEDS['creator']}",
        f"##SAMPLE=<ID={SEEDS['subject']},Description={SEEDS['cause']}>",
        f"##PEDIGREE=<Name_0={SEEDS['father']}>",
        f'##INFO=<ID=DP,Number=1,Type=Integer,Description="{SEEDS["info"]}">',
        f"##custom={SEEDS['extension']}",
        "##contig=<ID=chr7,length=159345973>",
        t.join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", SEEDS["subject"], SEEDS["father"], SEEDS["mother"]]),
        t.join(["chr7", "100000100", SEEDS["rsid"], "C", "T", "50", SEEDS["info"], f"X={SEEDS['info']}", "GT", "0/1", "0/1", "0/0"]),
        t.join(["chr7", "100000200", ".", "C", "<DEL>", "50", "PASS", ".", "GT", "0/1", "0/0", "0/0"]),
    ]
    text = "\n".join(header) + "\n"
    fam = SEEDS["family"]
    ped_text = (
        f"{fam} {SEEDS['subject']} {SEEDS['father']} {SEEDS['mother']} 2 2\n"
        f"{fam} {SEEDS['father']} 0 0 1 1\n"
        f"{fam} {SEEDS['mother']} 0 0 2 1\n"
    )
    for include in (False, True):
        vcf = read_vcf(text, include_genotypes=include)
        ped = read_ped(ped_text)
        out = attach_genotypes(CaseSpec(case_id="case_synth00001", created_year=2026, requested_stages=["phenotype_rank"]), vcf, ped)
        assert (
            out.ok
            and leaks(repr(vcf) + json.dumps(vcf.to_dict()) + repr(ped) + json.dumps(ped.to_dict()) + out.case.model_dump_json() + json.dumps(out.warnings))
            == []
        )
        assert leaks(export_level1(out.case, hpo_version="2026-12-09").to_json()) == []
    assert set(read_vcf(text, include_genotypes=True).client_only.sample_map) == {SEEDS["subject"], SEEDS["father"], SEEDS["mother"]}
    assert set(read_ped(ped_text).client_only.id_map) == {SEEDS["subject"], SEEDS["father"], SEEDS["mother"]}


def test_refusals_of_every_input_kind_repeat_none_of_the_seeds():
    bad_vcf = read_vcf(f"##fileformat=VCFv3.3\n##x={SEEDS['file']}\n")
    bad_ped = read_ped(f"{SEEDS['family']} {SEEDS['subject']} 0 0\n")
    refused_ped = read_ped(f"{SEEDS['family']} {SEEDS['subject']} {SEEDS['father']} 0 1 2\n")
    for item in (bad_vcf, bad_ped, refused_ped):
        assert not item.ok and leaks(repr(item) + item.to_abstention().model_dump_json() + json.dumps(item.to_dict())) == []


def test_nothing_is_printed_logged_or_written_during_the_calls(capsys, caplog, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a file was opened")

    caplog.set_level(0)
    doc = seeded_family()
    monkeypatch.setattr(builtins, "open", refuse)
    result = import_phenopacket(copy.deepcopy(doc), case_id="case_synth00001", created_year=2026)
    export_level1(result.case, hpo_version="2026-12-09")
    import_phenopacket(copy.deepcopy(doc), mode="report")
    read_vcf("##fileformat=VCFv4.2\n")
    read_ped("")
    monkeypatch.undo()
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == "" and caplog.records == []


def test_the_input_documents_are_not_mutated():
    doc = seeded_family()
    before = copy.deepcopy(doc)
    import_phenopacket(doc, case_id="case_synth00001", created_year=2026)
    import_phenopacket(doc, mode="report")
    assert doc == before
