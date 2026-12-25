"""Consent gate and export files (S08 section 4.1, 4.2 and section 5 (i); backlog tasks 4 and 5)."""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from genoarch_routing import (
    RoutingError,
    S08Input,
    attestation_is_live,
    build_genematcher_submission,
    build_mme_patient,
    build_payload,
    export_gate,
    gate_allows,
    generalise_terms,
    gov_export_decision,
    run_export,
    verify_hash,
    what_leaves,
)

from ._helpers import S08, SB7, load, load_clean

CONTACT = {"name": "CONTACT_NAME_TYPED_AT_EXPORT", "href": "CONTACT_HREF_TYPED_AT_EXPORT"}
SUBMITTER = {"submitterEmail": "TYPED_AT_EXPORT", "submitterFirstName": "TYPED", "submitterLastName": "AT_EXPORT", "submitterInstitution": "TYPED_INSTITUTION"}
GOV_EXAMPLES = Path(__file__).resolve().parents[2] / "genoarch_gov" / "examples" / "sf1_cgr"
CREATED = "2026-12-25T00:00:00Z"
DAY = date(2026, 12, 25)


def s08_input(**share) -> S08Input:
    raw = load_clean(S08, "example_r0.input.json")
    raw["share"] = dict(raw["share"], **share)
    return S08Input.model_validate(raw)


def attestation(**changes):
    base = dict(load_clean(SB7, "8d_input.synthetic.json")["consent"], scope="level2_phenotype_variant")
    base.update(changes)
    return base


def export(inp, **kwargs):
    args = dict(on=DAY, hpo_version="2026-09-01", created=CREATED, contact=CONTACT, submitter=SUBMITTER)
    args.update(kwargs)
    return run_export(inp, **args)


# ---- attestation liveness (check D4's four cases, on the SB7 reference day)
def test_attestation_liveness_cases():
    on = date(2026, 12, 23)
    live = attestation(scope="repository_deposit")
    assert attestation_is_live(live, scope="repository_deposit", on=on)
    assert not attestation_is_live(dict(live, expires_at="2026-12-01"), scope="repository_deposit", on=on)  # expired
    assert not attestation_is_live(dict(live, revoked_at="2026-12-10T09:30:00Z"), scope="repository_deposit", on=on)  # revoked
    assert not attestation_is_live(dict(live, scope="level1_terms"), scope="repository_deposit", on=on)  # wrong scope
    assert not attestation_is_live(None, scope="repository_deposit", on=on)
    assert attestation_is_live(dict(live, expires_at="2026-12-23"), scope="repository_deposit", on=on)  # the last day still counts
    assert not attestation_is_live({"scope": "repository_deposit"}, scope="repository_deposit", on=on)  # no expiry: fails closed
    assert not attestation_is_live(dict(live, expires_at="not a date"), scope="repository_deposit", on=on)


def test_governance_gate_is_composed_from_genoarch_gov():
    now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
    public = json.loads((GOV_EXAMPLES / "cgr_c0_public_case.synthetic.json").read_text(encoding="utf-8"))
    allowed = gov_export_decision(public, sharing_level=1, now=now)
    assert allowed["verdict"] == "allow" and gate_allows(allowed)
    too_high = gov_export_decision(public, sharing_level=2, now=now)
    assert too_high["verdict"] == "deny" and too_high["code"] == "GOV_SHARING_LEVEL" and not gate_allows(too_high)
    closed = json.loads((GOV_EXAMPLES / "cgr_controlled_access.synthetic.json").read_text(encoding="utf-8"))
    assert gov_export_decision(closed, sharing_level=1, now=now)["code"] == "GOV_CONTROLLED_ACCESS"
    assert gov_export_decision({"not": "a record"}, sharing_level=1, now=now)["verdict"] == "deny"  # fails closed
    assert gov_export_decision(public, sharing_level=1, now=now.replace(tzinfo=None))["verdict"] == "allow"  # a naive time is read as UTC
    assert not gate_allows({"verdict": "needs_human"}) and not gate_allows({})


# ---- payload, knobs and the "what leaves" diff
def test_the_default_payload_is_level_one_terms_and_genes_only():
    payload = build_payload(s08_input())
    assert payload == {
        "level": 1,
        "hpo_terms": ["HP:0000252", "HP:0001250", "HP:0001263"],
        "absent_terms": [],
        "genes": ["SYNTHG1"],
        "variants": [],
        "generalised": False,
    }


def test_absent_terms_and_gene_only_knobs():
    assert build_payload(s08_input(include_absent_terms=True))["absent_terms"] == ["HP:0001252"]
    only = build_payload(s08_input(gene_only=True, include_absent_terms=True))
    assert only["hpo_terms"] == [] and only["absent_terms"] == [] and only["genes"] == ["SYNTHG1"]


PARENTS = {
    "HP:0001250": ["HP:0000707"],
    "HP:0001263": ["HP:0001249", "HP:0000708"],
    "HP:0000252": ["HP:0000240"],
    "HP:0000707": ["HP:0000118"],
    "HP:0000118": ["HP:0000001"],
}


def test_generalising_terms_climbs_by_depth_and_stops_at_the_root():
    assert generalise_terms(["HP:0001250"], PARENTS, 1) == ["HP:0000707"]
    assert generalise_terms(["HP:0001250"], PARENTS, 2) == ["HP:0000118"]
    assert generalise_terms(["HP:0001250"], PARENTS, 9) == ["HP:0000001"]  # the root stops the climb
    assert generalise_terms(["HP:0001263"], PARENTS, 1) == ["HP:0000708"]  # several parents: the smallest identifier
    assert generalise_terms(["HP:0001250", "HP:0000707"], PARENTS, 1) == ["HP:0000118", "HP:0000707"]  # sorted, no repeats
    assert generalise_terms(["HP:0009999"], PARENTS, 3) == ["HP:0009999"]  # a term with no entry stays
    with pytest.raises(RoutingError):
        generalise_terms(["HP:0001250"], PARENTS, 0)


def test_generalising_without_a_parent_map_exports_nothing():
    with pytest.raises(RoutingError):
        build_payload(s08_input(generalise_hpo_depth=1))
    payload = build_payload(s08_input(generalise_hpo_depth=1), parents=PARENTS)
    assert payload["generalised"] is True and payload["hpo_terms"] == ["HP:0000240", "HP:0000707", "HP:0000708"]


def test_the_what_leaves_diff_lists_files_held_back_and_never_exported():
    inp = s08_input()
    diff = what_leaves(inp, build_payload(inp))
    assert diff["leaves"]["genes"] == ["SYNTHG1"] and "absent terms" in diff["held_back_by_settings"]
    assert "variants (level 2 only)" in diff["held_back_by_settings"] and "genes of candidates that are not plausible" in diff["held_back_by_settings"]
    assert {"case id", "dates", "free text", "VCF or genotype files"} <= set(diff["never_exported"])
    assert "No de-identification is claimed" in diff["note"]


# ---- the denial test (S08 section 5 (i))
def test_level_two_with_an_expired_attestation_is_denied_with_the_exact_s08_message():
    inp = s08_input(scope="level2_phenotype_variant", consent=attestation(expires_at="2026-12-01"))
    result = export(inp)
    expected = load(S08, "example_denied.output.json")["abstention"]
    assert result["output"]["status"] == "DENIED" and result["artefacts"] == {}
    assert result["output"]["abstention"]["detail"] == expected["detail"] and result["output"]["abstention"]["next_action"] == expected["next_action"]
    assert result["output"]["exports"] == {} and verify_hash(result["output"])


def test_level_two_with_a_live_attestation_adds_variants_to_a_sidecar_only():
    result = export(s08_input(scope="level2_phenotype_variant", consent=attestation(expires_at="2027-06-30")))
    assert result["output"]["status"] == "ANSWERED"
    assert result["artefacts"]["sidecar_variants"]["body"] == {"variants": ["7:g.1000200G>A"]}
    assert "7:g.1000200G>A" not in json.dumps(result["artefacts"]["mme"]) and "7:g.1000200G>A" not in json.dumps(result["artefacts"]["genematcher"])


def test_an_empty_payload_is_denied():
    raw = load_clean(S08, "example_r0.input.json")
    raw["hpo_present"], raw["candidates"] = [], []
    result = export(S08Input.model_validate(raw))
    assert result["output"]["abstention"]["reason"] == "payload_below_minimum" and result["output"]["status"] == "DENIED"


def test_an_identifier_shaped_gene_symbol_is_denied_and_nothing_is_written():
    raw = load_clean(S08, "example_r0.input.json")
    raw["candidates"][0]["gene_symbol"] = "someone" + chr(64) + "example" + chr(46) + "org"
    result = export(S08Input.model_validate(raw))
    assert result["output"]["abstention"]["reason"] == "identifier_detected" and result["artefacts"] == {}
    assert export_gate(S08Input.model_validate(raw), {"genes": ["A B"], "level": 1}, on=DAY)["reason"] == "identifier_detected"


def test_share_mode_none_is_skipped_without_files():
    raw = load_clean(S08, "example_r0.input.json")
    raw["share"] = {"mode": "none"}
    result = export(S08Input.model_validate(raw))
    assert result["output"]["status"] == "SKIPPED" and result["artefacts"] == {} and result["diff"] is None


# ---- the files
def test_the_three_files_carry_no_case_id_no_contact_from_the_account_and_no_disease_label():
    result = export(s08_input())
    assert result["output"]["status"] == "ANSWERED"
    blob = json.dumps(result["artefacts"], sort_keys=True)
    assert "SYN-0001" not in blob and "case_" not in blob.replace("case_level", "")
    pheno = result["artefacts"]["phenopacket"]["body"]
    assert pheno["interpretations"][0]["progressStatus"] == "UNSOLVED" and ("diag" + "nosis") not in json.dumps(pheno["interpretations"]).lower()
    assert [f["type"]["id"] for f in pheno["phenotypicFeatures"]] == ["HP:0000252", "HP:0001250", "HP:0001263"]
    ids = {a["export_id"] for a in result["artefacts"].values()}
    assert len(ids) == 1 and next(iter(ids)).startswith("exp_")
    assert set(result["output"]["exports"]) == {"phenopacket", "mme", "genematcher"}
    assert all(v.startswith("artefact:exp_") for v in result["output"]["exports"].values())


def test_the_mme_body_has_the_spec_shape_and_needs_a_typed_contact():
    body = build_mme_patient("exp_x", ["HP:0001250"], ["SYNTHG1"], CONTACT)["body"]
    assert body == {"patient": {"id": "exp_x", "contact": CONTACT, "features": [{"id": "HP:0001250"}], "genomicFeatures": [{"gene": {"id": "SYNTHG1"}}]}}
    assert build_mme_patient("exp_x", [], [], CONTACT)["media_type"] == "application/vnd.ga4gh.matchmaker.v1.0+json"
    for bad in (None, {}, {"name": "x"}, {"name": "x", "href": ""}, dict(CONTACT, extra="x")):
        with pytest.raises(RoutingError):
            build_mme_patient("exp_x", [], [], bad)


def test_the_genematcher_body_is_test_mode_genes_only_capped_at_ten_and_never_forwards():
    genes = ["G" + str(i) for i in range(12)]
    made = build_genematcher_submission("exp_x", genes, SUBMITTER)
    sub = made["body"]["phenoDB"]
    assert sub["test"] is True and len(sub["submission"]["resultList"]) == 10 and made["genes_dropped"] == 2
    assert "matchMakerExchangeMatch" not in json.dumps(made["body"])
    assert sub["submission"]["resultList"][0] == {"geneSymbol": "G0"} and made["media_type"] == "application/vnd.jhu.genematcher.v2.0+json"
    assert build_genematcher_submission("exp_x", ["G"], SUBMITTER, test=False)["body"]["phenoDB"]["test"] is False
    for bad in (None, {}, dict(SUBMITTER, extra="x"), {k: v for k, v in SUBMITTER.items() if k != "submitterEmail"}):
        with pytest.raises(RoutingError):
            build_genematcher_submission("exp_x", ["G"], bad)


def test_a_missing_contact_blocks_the_mme_file_instead_of_taking_one_from_the_account():
    with pytest.raises(RoutingError):
        export(s08_input(), contact=None)


def test_gene_only_shares_have_no_phenopacket_and_the_export_is_deterministic():
    result = export(s08_input(gene_only=True))
    assert "phenopacket" not in result["output"]["exports"] and result["artefacts"]["mme"]["body"]["patient"]["features"] == []
    assert export(s08_input()) == export(copy.deepcopy(s08_input()))


def test_the_export_id_differs_from_the_case_id_and_is_stable():
    first, second = export(s08_input()), export(s08_input())
    assert first["artefacts"]["mme"]["export_id"] == second["artefacts"]["mme"]["export_id"] != "SYN-0001"
