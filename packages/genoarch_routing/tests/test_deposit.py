"""Step 8d: the deposit DRAFT package (SB7 section 4 8d; checks D1 to D7; tasks SB7-02, SB7-04, SB7-05)."""

from __future__ import annotations

import copy
import hashlib
import re
from datetime import date, datetime, timezone

import pytest
from genoarch_routing import (
    PLACEHOLDER_TEMPLATE,
    RoutingError,
    build_deposit_package,
    check_hgvsg,
    gov_export_decision,
    package_state,
    parse_day,
    refuses_genotype_files,
    render_table,
    scan_canaries,
    strip_label,
    verify_hash,
)

from ._helpers import ON, SB7, load, load_clean

FILE_NAME = "8d_clinvar_draft.synthetic.tsv"


def deposit_input():
    return load_clean(SB7, "8d_input.synthetic.json")


def built():
    return build_deposit_package(deposit_input(), on=ON)


# ---- D1: the table bytes, the hash and the row count
def test_d1_table_bytes_hash_and_row_count_match_the_fixture():
    result = built()
    expected = (SB7 / "8d_clinvar_draft.synthetic.tsv").read_bytes()
    assert result["files"] == {FILE_NAME: expected}
    entry = result["output"]["package"]["files"][0]
    assert entry == {"name": FILE_NAME, "rows": 2, "sha256": "sha256:" + hashlib.sha256(expected).hexdigest()}
    assert entry["sha256"] == load(SB7, "8d_output.synthetic.json")["package"]["files"][0]["sha256"]


def test_the_package_equals_the_fixture_field_by_field_except_the_hash_scheme():
    got = built()["output"]
    want = strip_label(load(SB7, "8d_output.synthetic.json"))
    for field in ("status", "cascade_status", "abstention", "pins", "knowledge_asof"):
        assert got[field] == want[field], field
    # The spec does not say how `package_id` is derived (UNVERIFIED): here it is 8 hex characters of the canonical hash of target and files.
    assert {k: v for k, v in got["package"].items() if k != "package_id"} == {k: v for k, v in want["package"].items() if k != "package_id"}
    assert re.fullmatch(r"pkg_[0-9a-f]{8}", got["package"]["package_id"]) and got["package"]["package_id"] == built()["output"]["package"]["package_id"]
    assert verify_hash(got)


# ---- D2: the class comes from the sign-off, byte for byte; the unsigned item is held back and absent
def test_d2_classification_comes_from_the_signoff_and_unsigned_items_are_held_back():
    result = built()
    text = result["files"][FILE_NAME].decode("utf-8")
    rows = [line.split("\t") for line in text.splitlines() if line and not line.startswith("#")]
    header, body = rows[0], rows[1:]
    assert [r[header.index("classification_as_signed")] for r in body] == ["LP", "VUS"]
    assert result["output"]["package"]["held_back"] == [{"item": "SYNTHG3 3:g.3000400G>A", "reason": "signoff_missing"}]
    assert "SYNTHG3" not in text and "3:g.3000400G>A" not in text


def test_a_class_string_is_copied_unchanged_even_when_it_is_not_a_class_name():
    inp = deposit_input()
    inp["signoffs"][0]["acmg_class"] = "Likely pathogenic (as the reviewer wrote it)"
    text = build_deposit_package(inp, on=ON)["files"][FILE_NAME].decode("utf-8")
    assert "\tLikely pathogenic (as the reviewer wrote it)\n" in text


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.update(status="withdrawn"),
        lambda s: s.update(actor_type="agent"),
        lambda s: s.update(subject="SYNTHG9 7:g.1000200G>A"),
    ],
)
def test_a_signoff_that_is_withdrawn_not_human_or_about_another_subject_holds_the_item_back(change):
    inp = deposit_input()
    change(inp["signoffs"][0])
    out = build_deposit_package(inp, on=ON)["output"]
    assert {"item": "SYNTHG1 7:g.1000200G>A", "reason": "signoff_missing"} in out["package"]["held_back"]
    assert out["package"]["files"][0]["rows"] == 1


def test_an_item_that_names_a_signoff_that_does_not_exist_is_held_back():
    inp = deposit_input()
    inp["items"][1]["signoff_id"] = "so_DOES_NOT_EXIST"
    assert {"item": "SYNTHG2 12:g.2000300C>T", "reason": "signoff_missing"} in build_deposit_package(inp, on=ON)["output"]["package"]["held_back"]


def test_an_invalid_hgvs_string_is_held_back_with_its_own_reason():
    inp = deposit_input()
    inp["items"][1]["variant"] = "not a variant"
    inp["signoffs"][1]["subject"] = "SYNTHG2 not a variant"
    out = build_deposit_package(inp, on=ON)["output"]
    assert {"item": "SYNTHG2 not a variant", "reason": "hgvsg_invalid"} in out["package"]["held_back"]
    assert out["package"]["files"][0]["rows"] == 1


def test_when_nothing_is_signed_the_run_abstains_with_the_sb7_wording():
    inp = deposit_input()
    inp["signoffs"] = []
    result = build_deposit_package(inp, on=ON)
    out = result["output"]
    assert result["files"] == {} and out["status"] == "ABSTAINED" and out["package"] is None
    assert out["abstention"]["reason"] == "signoff_missing" and out["abstention"]["detail"] == "No signed-off classification for 3 variants."
    assert out["abstention"]["statistic"] == {"unsigned": 3.0}
    assert len(out["held_back"]) == 3 and verify_hash(out)


# ---- D3: nothing about the case or the run reaches a file
def test_d3_canary_strings_appear_in_no_package_file():
    case = load(SB7, "case_record.synthetic.json")
    canaries = [case["display_label"], case["date_of_birth"], case["referring_clinic"], "CANARY-NOTE-9K", case["case_id"], case["run_id"]]
    result = built()
    blobs = dict(result["files"])
    blobs["package.json"] = repr(result["output"]).encode("utf-8")
    assert scan_canaries(blobs, canaries) == []
    assert scan_canaries({"leaky.tsv": ("x " + case["display_label"]).encode("utf-8"), "clean.tsv": b"x"}, canaries) == ["leaky.tsv"]
    assert scan_canaries({"a": b"abc"}, [""]) == []  # an empty canary matches nothing


def test_a_case_or_run_identifier_inside_a_cell_stops_the_build():
    inp = deposit_input()
    inp["items"][0]["gene_symbol"] = "SYN-0001"
    inp["signoffs"][0]["subject"] = "SYN-0001 7:g.1000200G>A"
    with pytest.raises(RoutingError):
        build_deposit_package(inp, on=ON)


def test_a_tab_inside_a_field_stops_the_build_instead_of_shifting_columns():
    inp = deposit_input()
    inp["signoffs"][0]["acmg_class"] = "LP\tPathogenic"
    with pytest.raises(RoutingError):
        build_deposit_package(inp, on=ON)


# ---- D4: the attestation
def test_d4_revoked_expired_or_wrong_scope_attestations_are_denied_with_no_package():
    denied = load(SB7, "8d_denied.synthetic.json")
    for change in (
        {"revoked_at": "2026-12-10T09:30:00Z"},
        {"expires_at": "2026-12-01"},
        {"scope": "level1_terms"},
        {"scope": "level2_phenotype_variant"},
    ):
        inp = deposit_input()
        inp["consent"] = dict(inp["consent"], **change)
        result = build_deposit_package(inp, on=ON)
        out = result["output"]
        assert out["status"] == "DENIED" and out["package"] is None and result["files"] == {}, change
        assert out["abstention"]["reason"] == "consent_missing"
        assert out["abstention"]["detail"] == denied["abstention"]["detail"] and out["abstention"]["next_action"] == denied["abstention"]["next_action"]
        assert out["abstention"]["resolves_with"] == "new_attestation" and out["abstention"]["statistic"] == {"live_attestations": 0.0}
    inp = deposit_input()
    inp["consent"] = None
    assert build_deposit_package(inp, on=ON)["output"]["status"] == "DENIED"


def test_the_denial_equals_the_fixture_except_for_the_attestation_echo_and_the_hash_scheme():
    inp = deposit_input()
    inp["consent"] = load(SB7, "8d_denied.synthetic.json")["attestation_state"]
    out = build_deposit_package(inp, on=ON)["output"]
    want = strip_label(load(SB7, "8d_denied.synthetic.json"))
    for field in ("status", "cascade_status", "abstention", "package", "pins", "knowledge_asof"):
        assert out[field] == want[field], field


def test_the_attestation_is_judged_on_the_day_asked_for():
    assert build_deposit_package(deposit_input(), on=date(2027, 6, 30))["output"]["status"] == "ANSWERED"  # the last day counts
    assert build_deposit_package(deposit_input(), on=date(2027, 7, 1))["output"]["status"] == "DENIED"


def test_a_governance_decision_that_does_not_allow_stops_the_build():
    now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    refused = gov_export_decision({"not": "a record"}, sharing_level=1, now=now)
    result = build_deposit_package(deposit_input(), on=ON, gov_decision=refused)
    assert result["output"]["status"] == "DENIED" and result["files"] == {}
    assert result["output"]["abstention"]["statistic"] == {"live_attestations": 0.0, "gate_stopped": 1.0}
    allowed = {"verdict": "allow", "code": "GOV_OK"}
    assert build_deposit_package(deposit_input(), on=ON, gov_decision=allowed)["output"]["status"] == "ANSWERED"


# ---- D5: never submitted, a person does every step
def test_d5_the_package_is_never_submitted_and_every_checklist_step_belongs_to_a_person():
    package = built()["output"]["package"]
    assert package["submitted"] is False and package["classification_source"] == "signoff"
    assert [step["owner"] for step in package["checklist"]] == ["person"] * 4
    assert {step["state"] for step in package["checklist"]} == {"needs_person"}
    with pytest.raises(RoutingError):
        package_state(dict(package, submitted=True), attestation=deposit_input()["consent"], signoffs=[], released_signoff_ids=[], on=ON)


# ---- D6: controlled-access targets take metadata only
def test_d6_genotype_files_are_refused_for_controlled_access_targets_only():
    assert refuses_genotype_files("ega_metadata", ["sample.vcf.gz"])
    assert refuses_genotype_files("dbgap_metadata", ["x.bam", "y.cram", "z.fastq.gz", "w.bed"])
    assert not refuses_genotype_files("ega_metadata", ["metadata.tsv"])
    assert not refuses_genotype_files("clinvar_table", ["draft.tsv"])
    assert not refuses_genotype_files("clinvar_table", ["sample.vcf"])  # a table target is not controlled access


def test_d6_r2_targets_are_skipped_not_built_and_unknown_targets_are_errors():
    for target in ("ega_metadata", "dbgap_metadata", "decipher_checklist"):
        inp = dict(deposit_input(), target=target)
        result = build_deposit_package(inp, on=ON)
        assert result["output"]["status"] == "SKIPPED" and result["files"] == {} and result["output"]["package"] is None
    with pytest.raises(RoutingError):
        build_deposit_package(dict(deposit_input(), target="somewhere_else"), on=ON)
    with pytest.raises(RoutingError):
        build_deposit_package(dict(deposit_input(), items="not a list"), on=ON)


# ---- D7: the loss manifest
def test_d7_the_loss_manifest_names_what_the_table_drops():
    manifest = built()["output"]["package"]["loss_manifest"]
    assert {"case id", "free text", "dates", "genotype files"} <= set(manifest)
    assert manifest == load(SB7, "8d_output.synthetic.json")["package"]["loss_manifest"]


def test_an_item_field_the_template_does_not_map_is_added_to_the_loss_manifest():
    inp = deposit_input()
    inp["items"][0]["internal_note"] = "kept out of the table"
    manifest = build_deposit_package(inp, on=ON)["output"]["package"]["loss_manifest"]
    assert "unmapped item field: internal_note" in manifest
    assert "kept out" not in build_deposit_package(inp, on=ON)["files"][FILE_NAME].decode("utf-8")


# ---- the placeholder template says what it is, and the table writer
def test_the_placeholder_template_says_it_is_not_an_archive_template():
    assert PLACEHOLDER_TEMPLATE["pin"]["version_label"] == "UNVERIFIED" and PLACEHOLDER_TEMPLATE["pin"]["pin_id"] == 90
    assert "NOT any archive's template" in PLACEHOLDER_TEMPLATE["header_comment"] and PLACEHOLDER_TEMPLATE["header_comment"].startswith("# SYNTHETIC")


def test_render_table_is_deterministic_lf_utf8_and_rejects_unknown_sources():
    rows = [({"gene_symbol": "G", "variant": "7:g.1A>T", "condition": {"mondo": "MONDO:1"}}, {"acmg_class": "VUS"})]
    first = render_table(PLACEHOLDER_TEMPLATE, rows)
    assert first == render_table(PLACEHOLDER_TEMPLATE, copy.deepcopy(rows)) and b"\r" not in first and first.endswith(b"\n")
    assert first.decode("utf-8").splitlines()[2] == "1\tG\t7:g.1A>T\tMONDO:1\tunknown\tVUS"  # a missing allele origin is written as `unknown`
    bad = dict(PLACEHOLDER_TEMPLATE, columns=[{"name": "x", "source": "item.__class__.__name__.x"}, {"name": "y", "source": "elsewhere"}])
    with pytest.raises(RoutingError):
        render_table(dict(bad, columns=[{"name": "y", "source": "elsewhere"}]), rows)


def test_check_hgvsg_names_the_rule_that_accepted_the_text():
    assert check_hgvsg("7:g.1000200G>A") == {"ok": True, "rule": "a10_pattern"}
    assert check_hgvsg("NC_000007.14:g.117559590A>T") == {"ok": True, "rule": "interop_gate"}
    for bad in ("", None, 5, "c.123A>T", "7:g.", "chr7 1000200 G A"):
        assert check_hgvsg(bad) == {"ok": False, "rule": None}


# ---- invalidation (SB7 section 7)
def test_a_package_is_invalidated_by_an_expired_revoked_or_withdrawn_input():
    inp = deposit_input()
    package = built()["output"]["package"]
    base = dict(attestation=inp["consent"], signoffs=inp["signoffs"], released_signoff_ids=["so_SYN_001", "so_SYN_002"])
    assert package_state(package, on=ON, **base) == {"state": "valid", "reason": None, "download_blocked": False}
    expired = package_state(package, on=date(2027, 7, 1), **base)
    assert expired == {"state": "invalidated", "reason": "attestation", "download_blocked": True}
    revoked = package_state(package, on=ON, **dict(base, attestation=dict(inp["consent"], revoked_at="2026-12-10T09:30:00Z")))
    assert revoked["reason"] == "attestation" and revoked["download_blocked"]
    withdrawn = [dict(inp["signoffs"][0], status="withdrawn"), inp["signoffs"][1]]
    assert package_state(package, on=ON, **dict(base, signoffs=withdrawn))["reason"] == "signoff_withdrawn"
    assert package_state(package, on=ON, **dict(base, signoffs=inp["signoffs"][:1]))["reason"] == "signoff_withdrawn"  # a missing record counts as withdrawn


def test_parse_day_takes_dates_timestamps_and_strings():
    assert parse_day(date(2026, 12, 23)) == parse_day(datetime(2026, 12, 23, 23, 59)) == parse_day("2026-12-23") == parse_day("2026-12-23T10:00:00Z") == ON
    with pytest.raises(ValueError):
        parse_day("not a date")


def test_building_is_deterministic():
    assert built() == build_deposit_package(copy.deepcopy(deposit_input()), on=ON)
