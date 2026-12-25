"""SF4 task 14 (MME): prepared, never sent; attestation gate; coordinates; gene ids from the crosswalk; MT refused; typed contact."""

from datetime import date

import pytest
from genoarch_interop_ext import Crosswalk, MmeRefused, Settings, prepare_mme_export
from genoarch_interop_ext.mme import INHERITANCE_HPO, MME_DISORDER_PREFIXES, ZYGOSITY
from genoarch_schema import canonical_json

from .helpers import check_golden, golden_json, live_attestation, load_example, trio_case

DAY = date(2026, 12, 25)
CONTACT = {"name": "Synthetic Reviewer", "href": "https://example.invalid/contact"}


@pytest.fixture(scope="module")
def xw():
    return Crosswalk.from_document(load_example("crosswalk.synthetic.json"))


@pytest.fixture(scope="module")
def case():
    return trio_case()


def prepare(case, **kw):
    args = {"contact": CONTACT, "attestation": live_attestation("level1_terms"), "on": DAY}
    args.update(kw)
    return prepare_mme_export(case, **args)


def test_level_one_carries_features_with_observed_and_no_variants(case):
    out = prepare(case)
    patient = out.artefact["body"]["patient"]
    assert out.artefact["prepared_not_sent"] is True and out.artefact["media_type"].startswith("application/vnd.ga4gh.matchmaker")
    assert patient["features"] == [{"id": "HP:0001250", "observed": "yes"}, {"id": "HP:0001252", "observed": "no"}, {"id": "HP:0001263", "observed": "yes"}]
    assert patient["sex"] == "FEMALE" and "genomicFeatures" not in patient and patient["id"].startswith("exp_") and case.case_id not in str(patient)
    assert {"field": "variants", "reason": "level_2_only"} in out.loss_manifest and {"field": "pedigree", "reason": "no_slot"} in out.loss_manifest
    assert out.sidecar["licence_status"] == "UNVERIFIED" and out.sidecar["level"] == 1


def test_variants_need_the_level_two_scope_and_use_zero_based_start(case, xw):
    with pytest.raises(MmeRefused) as info:
        prepare(case, include_variants=True, crosswalk=xw)
    assert info.value.code == "E_MME_ATTESTATION"
    out = prepare(case, include_variants=True, crosswalk=xw, attestation=live_attestation(), gene_for_variant={"7-100000100-C-T": "HGNC:9990001"})
    feature = out.artefact["body"]["patient"]["genomicFeatures"][0]
    assert feature["gene"] == {"id": "ENSG00000999001"} and feature["zygosity"] == ZYGOSITY["het"]
    assert feature["variant"] == {
        "assembly": "GRCh38",
        "referenceName": "7",
        "start": 100000099,
        "end": 100000100,
        "referenceBases": "C",
        "alternateBases": "T",
    }
    assert out.sidecar["level"] == 2 and out.sidecar["unresolved"] == []


def test_a_gene_without_ensembl_falls_back_to_entrez_and_never_to_a_symbol(case, xw):
    out = prepare(case, include_variants=True, crosswalk=xw, attestation=live_attestation(), gene_for_variant={"7-100000100-C-T": "HGNC:9990002"})
    assert out.artefact["body"]["patient"]["genomicFeatures"][0]["gene"] == {"id": "9990002"}
    none = prepare(case, include_variants=True, crosswalk=xw, attestation=live_attestation(), gene_for_variant={"7-100000100-C-T": "HGNC:9990003"})
    assert "genomicFeatures" not in none.artefact["body"]["patient"] and none.sidecar["unresolved"] == [{"variant_index": "0", "reason": "no_gene_id"}]
    unknown = prepare(case, include_variants=True, crosswalk=xw, attestation=live_attestation())
    assert unknown.sidecar["unresolved"][0]["reason"] == "no_gene_id"


def test_a_mitochondrial_variant_cannot_be_sent(case, xw):
    mt = type(case).model_validate({**case.model_dump(mode="json"), "variants": [{"key": "MT-100-A-G", "calls": {"P": "hom"}}], "pedigree": []})
    out = prepare(mt, include_variants=True, crosswalk=xw, attestation=live_attestation(), gene_for_variant={"MT-100-A-G": "HGNC:9990001"})
    assert "genomicFeatures" not in out.artefact["body"]["patient"] and out.sidecar["unresolved"] == [{"variant_index": "0", "reason": "E_CONTIG_UNKNOWN"}]


@pytest.mark.parametrize(
    ("attestation", "scope"),
    [
        (None, "x"),
        ({"scope": "level1_terms", "expires_at": "2026-12-24", "revoked_at": None}, "x"),
        ({"scope": "level1_terms", "expires_at": "2027-01-01", "revoked_at": "2026-12-01"}, "x"),
        (live_attestation("level2_phenotype_variant"), "wrong"),
    ],
)
def test_no_live_attestation_for_the_scope_means_no_export(case, attestation, scope):
    if scope == "wrong":  # a level-2 attestation is a different scope from the level-1 one and does not satisfy it
        pass
    with pytest.raises(MmeRefused) as info:
        prepare(case, attestation=attestation)
    assert info.value.code == "E_MME_ATTESTATION"


@pytest.mark.parametrize("contact", [None, {}, {"name": "x"}, {"name": "x", "href": " "}, {"name": "x", "href": "y", "email": "z"}])
def test_the_contact_is_typed_by_the_person_and_never_defaulted(case, contact):
    with pytest.raises(MmeRefused) as info:
        prepare(case, contact=contact)
    assert info.value.code == "E_MME_CONTACT"


def test_a_case_without_phenotype_terms_is_refused(case):
    empty = type(case).model_validate({**case.model_dump(mode="json"), "phenotype_terms": [], "variants": [], "pedigree": []})
    with pytest.raises(MmeRefused) as info:
        prepare(empty)
    assert info.value.code == "E_MME_NO_PHENOTYPE"


def test_disorders_follow_the_prefix_rule_and_the_rule_is_one_constant(case, monkeypatch):
    out = prepare(case, disorders=["MIM:999001", "Orphanet:999003", "MONDO:9990001", "MIM:999001"])
    assert out.artefact["body"]["patient"]["disorders"] == [{"id": "MIM:999001"}, {"id": "Orphanet:999003"}]
    assert {"field": "disorder", "reason": "prefix_not_allowed"} in out.loss_manifest
    monkeypatch.setattr("genoarch_interop_ext.mme.MME_DISORDER_PREFIXES", ("MIM:",))
    assert prepare(case, disorders=["MIM:999001", "Orphanet:999003"]).artefact["body"]["patient"]["disorders"] == [{"id": "MIM:999001"}]
    assert MME_DISORDER_PREFIXES == ("MIM:", "Orphanet:")


def test_inheritance_and_onset_use_the_hpo_ids_of_the_crosswalk_file(case):
    one = type(case).model_validate({**case.model_dump(mode="json"), "inheritance_models": ["AD"], "onset_hpo": "HP:0003593"})
    patient = prepare(one).artefact["body"]["patient"]
    assert patient["inheritanceMode"] == INHERITANCE_HPO["AD"] == "HP:0000006" and patient["ageOfOnset"] == "HP:0003593"
    two = type(case).model_validate({**case.model_dump(mode="json"), "inheritance_models": ["AD", "AR"]})
    out = prepare(two)
    assert "inheritanceMode" not in out.artefact["body"]["patient"] and {"field": "inheritance_models", "reason": "one_value_only"} in out.loss_manifest
    unknown_sex = type(case).model_validate({**case.model_dump(mode="json"), "sex": "unknown"})
    assert "sex" not in prepare(unknown_sex).artefact["body"]["patient"]


def test_another_status_option_is_not_built_and_the_export_is_deterministic(case, xw):
    with pytest.raises(Exception):
        prepare(case, settings=Settings(status_words="b"))
    first, second = prepare(case), prepare(case)
    assert first.content_sha256 == second.content_sha256 and canonical_json(first.to_dict()) == canonical_json(second.to_dict())


def test_the_export_matches_golden(case, xw):
    out = prepare(
        case,
        include_variants=True,
        crosswalk=xw,
        attestation=live_attestation(),
        gene_for_variant={"7-100000100-C-T": "HGNC:9990001"},
        disorders=["MIM:999001"],
    )
    check_golden("mme_export.json", golden_json({"synthetic_notice": "SYNTHETIC, not a real person", **out.to_dict()}))
