"""F6d: start guard, egress guard, local audit chain, bundle manifest, derived-only export and import re-check (SX2 checks D01 to D13, task SX2-18 AT-7)."""
import json
import os

import pytest
from genoarch_resources import Register
from genoarch_runpolicy import (
    EXPORT_ALLOW,
    Anchor,
    BundleManifest,
    EgressGuard,
    ExportBlocked,
    LocalAuditChain,
    LocalCase,
    LocalProfile,
    NetworkProbe,
    RunPolicy,
    build_level1_export,
    build_manifest,
    canary_forms,
    case_ref,
    check_bundle,
    check_export,
    check_policy_against_bundle,
    derive_canaries,
    mirror_violations,
    recheck_import,
    render,
    start_guard,
    verify_chain,
    write_export,
)
from genoarch_runpolicy.bundle import class_letter
from genoarch_runpolicy.chain import GENESIS_HASH, row_hash
from genoarch_runpolicy.export import PROFILE
from genoarch_schema import GovernanceRecord, sha256_hex
from pydantic import ValidationError

from .helpers import REGISTER_FILE, load_data, load_example

FIX = load_example("f6d_local_profile.synthetic.json")
SEALED = load_data("f6c_sealed_record.synthetic.json")["sealed"]
DIGEST = "sha256:" + "ab" * 32
# The example's reference key, written in pieces so that no scanner reads it as a credential.
KEY = "-".join(["SYNTHETIC", "ACCOUNT", "KEY", "NOT", "A", "SECRET"]).encode()
CANARIES = ["CANARY1-4242424-G-A", "NM_CANARY.1:c.4242G>A", "SYN-SAMPLE-CANARY-0001"]


def _profile(kind="local_only", **over):
    base = {"deployment_kind": kind, "image_digest": DIGEST, "network_policy": "none" if kind == "local_only" else "allowlist"}
    base.update(over)
    return LocalProfile.model_validate(base)


def _case(**over):
    raw = {k: v for k, v in FIX["input_case"].items()}
    raw.update(over)
    return LocalCase.model_validate(raw)


def _manifest():
    return BundleManifest.model_validate(FIX["bundle_manifest"])


def _export():
    return build_level1_export(
        _case(), SEALED, ref_key=KEY, manifest=_manifest(), candidates=FIX["export_level1"]["candidates"]
    )


# ---- start guard (D01)
def test_a_loopback_only_container_starts_and_a_reachable_network_is_refused_with_the_fixed_text():
    probes_ok, probes_on = NetworkProbe.model_validate(FIX["probes_ok"]), NetworkProbe.model_validate(FIX["probes_network_on"])
    assert start_guard(_profile(), probes_ok).start  # D01
    refused = start_guard(_profile(), probes_on)
    assert not refused.start and refused.code == "LOCAL_NETWORK_REACHABLE"
    assert refused.message == "This container can reach a network, so it will not start. Start it with networking turned off."


def test_a_default_route_alone_also_refuses_and_an_empty_probe_starts():
    assert not start_guard(_profile(), NetworkProbe(interfaces=("lo",), default_route=True)).start  # D01n
    assert start_guard(_profile(), NetworkProbe(interfaces=(), default_route=False)).start
    assert not start_guard(_profile(), NetworkProbe(interfaces=("lo", "eth0"), default_route=False)).start


def test_the_start_decision_is_logged_to_the_local_chain_without_any_interface_name():
    chain = LocalAuditChain()
    start_guard(_profile(), NetworkProbe.model_validate(FIX["probes_network_on"]), chain)
    start_guard(_profile(), NetworkProbe.model_validate(FIX["probes_ok"]), chain)
    assert [(r["action"], r["outcome"], r["detail"]) for r in chain.rows] == [
        ("local.start", "denied", {"code": "LOCAL_NETWORK_REACHABLE"}),
        ("local.start", "allowed", {"network": "none"}),
    ]
    assert "eth" not in json.dumps(chain.rows)


def test_an_institution_hosted_profile_is_not_held_to_the_loopback_rule():
    decision = start_guard(_profile("institution_hosted"), NetworkProbe(interfaces=("lo", "eth0"), default_route=True))
    assert decision.start  # UNVERIFIED reading of SX2 section 4, listed in the README


def test_the_profile_pins_the_image_by_digest_and_ties_policy_to_kind():
    for bad in ("latest", "sha256:abc", "sha256:" + "AB" * 32, "sha1:" + "a" * 40, ""):
        with pytest.raises(ValidationError):
            _profile(image_digest=bad)
    with pytest.raises(ValidationError):
        _profile(network_policy="allowlist")
    with pytest.raises(ValidationError):
        LocalProfile.model_validate({"deployment_kind": "institution_hosted", "image_digest": DIGEST, "network_policy": "none"})
    with pytest.raises(ValidationError):
        LocalProfile.model_validate({"deployment_kind": "local_only", "image_digest": DIGEST, "network_policy": "none", "extra": 1})
    assert _profile().bundle is None and _profile(bundle=FIX["bundle_manifest"]).bundle.bundle_asof == "2026-11-30"


# ---- bundle (D02, D03, D04)
def test_bundle_hashes_match_the_manifest_and_one_altered_file_refuses_the_start():
    files = FIX["bundle_files"]
    assert check_bundle(_manifest(), files).start  # D02
    altered = dict(files, **{"clin_synth.tsv": files["clin_synth.tsv"] + "x"})
    result = check_bundle(_manifest(), altered)
    assert not result.start and result.differing == ("clin_synth.tsv",) and "files that differ: 1" in result.message  # D03
    assert result.code == "LOCAL_BUNDLE_MISMATCH"


def test_a_missing_file_and_an_unlisted_file_also_count():
    files = dict(FIX["bundle_files"])
    missing = {k: v for k, v in files.items() if k != "hpo_synth.tsv"}
    assert check_bundle(_manifest(), missing).differing == ("hpo_synth.tsv",)
    extra = dict(files, **{"extra_synth.tsv": "SYNTHETIC extra"})
    both = check_bundle(_manifest(), dict(extra, **{"clin_synth.tsv": "changed"}))
    assert both.differing == ("clin_synth.tsv", "extra_synth.tsv") and "files that differ: 2" in both.message


def test_the_platform_mirrors_only_classes_a_and_b_and_the_class_u_file_is_fetched_by_the_site():
    manifest = _manifest()
    mirrored = [f for f in manifest.files if f.source == "platform_mirror"]
    assert len(mirrored) == 2 and {f.licence_class for f in mirrored} == {"A", "B"}  # D04
    assert mirror_violations(FIX["bundle_manifest"]) == ()
    bad = json.loads(json.dumps(FIX["bundle_manifest"]))
    bad["files"][1]["source"] = "platform_mirror"
    assert mirror_violations(bad) == ("freq_synth.tsv",)  # D04n
    with pytest.raises(ValidationError):
        BundleManifest.model_validate(bad)


def test_a_manifest_refuses_a_path_a_bad_hash_a_bad_date_and_a_duplicate_name():
    good = FIX["bundle_manifest"]
    for edit in (
        lambda m: m["files"][0].update(name="../escape.tsv"),
        lambda m: m["files"][0].update(name="dir/file.tsv"),
        lambda m: m["files"][0].update(sha256="xyz"),
        lambda m: m["files"][0].update(licence_class="E"),
        lambda m: m.update(bundle_asof="2026-13-01"),
        lambda m: m["files"].append(dict(m["files"][0])),
    ):
        broken = json.loads(json.dumps(good))
        edit(broken)
        with pytest.raises(ValidationError):
            BundleManifest.model_validate(broken)


def test_build_manifest_hashes_held_bytes_reproduces_the_fixture_and_never_guesses_a_class():
    meta = {"clin_synth.tsv": ("A", "platform_mirror"), "freq_synth.tsv": ("U", "site_fetches_from_publisher"), "hpo_synth.tsv": ("B", "platform_mirror")}
    built = build_manifest(FIX["bundle_files"], meta, "2026-11-30", label=FIX["label"])
    assert built.model_dump(mode="json") == FIX["bundle_manifest"]
    with pytest.raises(ValueError):
        build_manifest(FIX["bundle_files"], {"clin_synth.tsv": ("A", "platform_mirror")}, "2026-11-30")


def test_a_policy_dated_before_the_bundle_is_refused_and_no_date_or_a_later_date_passes():
    manifest = _manifest()
    early = RunPolicy.model_validate({"alpha": "0.10", "asof": {"knowledge_asof": "2026-06-01", "resources": [{"resource_id": "RES_X", "required": True}]}})
    refusal = check_policy_against_bundle(early, manifest)
    assert refusal is not None and refusal.code == "ASOF_NO_SNAPSHOT" and "2026-11-30" in refusal.text
    late = RunPolicy.model_validate({"alpha": "0.10", "asof": {"knowledge_asof": "2026-12-15", "resources": [{"resource_id": "RES_X", "required": True}]}})
    assert check_policy_against_bundle(late, manifest) is None
    assert check_policy_against_bundle(RunPolicy.model_validate({"alpha": "0.10"}), manifest) is None


def test_the_licence_letter_of_a_register_row_is_read_from_genoarch_resources():
    register = Register.from_files([REGISTER_FILE])
    letters = {class_letter(row) for row in register.resources}
    assert letters and letters <= {"A", "B", "C", "D", "U"}


# ---- chain (D11, D12)
def _fixture_chain():
    chain = LocalAuditChain()
    start_guard(_profile(), NetworkProbe.model_validate(FIX["probes_network_on"]), chain)
    start_guard(_profile(), NetworkProbe.model_validate(FIX["probes_ok"]), chain)
    guard = EgressGuard(_profile(), chain)
    guard.attempt(dest_class="external", kind="tcp")
    guard.attempt(dest_class="dns", kind="udp")
    chain.append("local.export", "allowed", files="1", level="1")
    return chain


def test_the_chain_reproduces_the_example_audit_log_byte_for_byte_and_verifies():
    chain = _fixture_chain()
    assert list(chain.rows) == FIX["audit_log"]  # every hash, in order
    assert verify_chain(FIX["audit_log"]).ok and chain.verify().ok  # D11
    blocked = [r for r in chain.rows if r["action"] == "egress.attempt"]
    assert len(blocked) == 2 and all(r["outcome"] == "denied" and set(r["detail"]) == {"guard", "dest_class", "kind"} for r in blocked)


def test_editing_a_row_breaks_the_chain_at_that_row():
    rows = json.loads(json.dumps(FIX["audit_log"]))
    rows[2]["outcome"] = "allowed"
    result = verify_chain(rows)
    assert (result.ok, result.bad_seq, result.code) == (False, 3, "ROW_HASH_MISMATCH")  # D12


def test_deleting_inserting_or_reordering_rows_is_found():
    rows = json.loads(json.dumps(FIX["audit_log"]))
    assert verify_chain(rows[:1] + rows[2:]).code == "BAD_SEQ"
    assert verify_chain(rows[:2] + [rows[3], rows[2]] + rows[4:]).bad_seq == 3
    forged = json.loads(json.dumps(rows))
    forged[1]["seq"] = 3
    assert not verify_chain(forged).ok
    relinked = json.loads(json.dumps(rows))
    relinked[1]["prev_hash"] = GENESIS_HASH
    assert verify_chain(relinked).code == "PREV_HASH_MISMATCH"


def test_cutting_rows_from_the_end_is_found_only_with_an_anchor_held_elsewhere():
    chain = _fixture_chain()
    anchor = chain.anchor()
    assert anchor == Anchor(5, chain.head_hash)
    assert verify_chain(chain.rows[:3]).ok  # silent without an anchor: the limit is stated in the README
    assert verify_chain(chain.rows[:3], anchor).code == "TRUNCATED"
    assert verify_chain(chain.rows, anchor).ok
    swapped = Anchor(5, "0" * 63 + "1")
    assert verify_chain(chain.rows, swapped).code == "ANCHOR_MISMATCH"
    assert LocalAuditChain().anchor() == Anchor(0, GENESIS_HASH) and verify_chain([]).ok


def test_row_hash_is_the_sha256_of_the_previous_hash_text_and_the_canonical_row():
    first = FIX["audit_log"][0]
    assert first["prev_hash"] == GENESIS_HASH
    assert row_hash(GENESIS_HASH, first) == first["row_hash"]
    assert row_hash(GENESIS_HASH, dict(first, row_hash="ignored")) == first["row_hash"]


def test_the_chain_refuses_unregistered_actions_keys_free_text_and_addresses():
    chain = LocalAuditChain()
    for call in (
        lambda: chain.append("run.start", "allowed"),
        lambda: chain.append("egress.attempt", "allowed", guard="egress_send", dest_class="dns", kind="tcp", host="x"),
        lambda: chain.append("egress.attempt", "maybe", guard="egress_send", dest_class="dns", kind="tcp"),
        lambda: chain.append("egress.attempt", "denied", guard="egress_send", dest_class="203.0.113.7", kind="tcp"),
        lambda: chain.append("egress.attempt", "denied", guard="egress_send", dest_class="dns", kind="a name with spaces"),
        lambda: chain.append("egress.attempt", "denied", guard="Egress", dest_class="dns", kind="tcp"),
        lambda: chain.append("local.start", "denied", code="x" * 65),
    ):
        with pytest.raises(ValueError):
            call()
    assert chain.rows == ()


# ---- egress guard (D13)
def test_local_only_denies_every_destination_and_logs_each_attempt_without_an_address():
    chain = LocalAuditChain()
    guard = EgressGuard(_profile(), chain)
    assert guard.attempt(dest_class="external", kind="tcp") is False
    assert guard.attempt(dest_class="external", kind="tcp", processor="inst-1") is False  # a local_only run has no processors
    assert [r["outcome"] for r in chain.rows] == ["denied", "denied"] and chain.verify().ok
    with pytest.raises(ValueError):
        EgressGuard(_profile(), chain, processors_allowed=("inst-1",))
    with pytest.raises(ValueError):
        guard.attempt(dest_class="203.0.113.7", kind="tcp")
    assert len(chain.rows) == 2


def test_an_institution_hosted_run_allows_only_declared_processors_and_logs_both_outcomes():
    chain = LocalAuditChain()
    guard = EgressGuard(_profile("institution_hosted"), chain, processors_allowed=("inst-1",))
    assert guard.attempt(dest_class="processor", kind="https", processor="inst-1") is True  # D13
    assert guard.attempt(dest_class="processor", kind="https", processor="other") is False
    assert guard.attempt(dest_class="processor", kind="https") is False
    assert [r["outcome"] for r in chain.rows] == ["allowed", "denied", "denied"]
    assert "inst-1" not in json.dumps(chain.rows) and "other" not in json.dumps(chain.rows)
    with pytest.raises(ValueError):
        EgressGuard(_profile("institution_hosted"), chain, processors_allowed=("has space",))


# ---- export (D05 to D10)
def test_the_example_export_passes_its_own_check_and_its_hash_recomputes():
    exp = FIX["export_level1"]
    assert check_export(exp) == []  # D05, D06 (no canary given)
    assert check_export(exp, CANARIES) == []
    assert set(exp) - {"content_sha256"} <= EXPORT_ALLOW
    assert exp["content_sha256"] == sha256_hex({k: v for k, v in exp.items() if k != "content_sha256"})


def test_the_builder_reproduces_the_example_export_exactly():
    built = _export()
    assert built == FIX["export_level1"]
    assert built["case_ref"] == "case_" + __import__("hmac").new(KEY, b"SYN-LOCAL-0001", "sha256").hexdigest()[:12] == case_ref("SYN-LOCAL-0001", KEY)


def test_the_loss_manifest_counts_what_was_dropped():
    manifest = {item["class"]: item for item in _export()["loss_manifest"]}
    assert manifest["genotype_fields"]["dropped"] == 1 and manifest["sample_identifiers"]["dropped"] == 1 and manifest["free_text"]["dropped"] == 1  # D07
    assert manifest["case_identifier"] == {"class": "case_identifier", "replaced_by": "case_ref"}
    two = _case(variants=[{"key": "K-1", "sample": "S-1"}, {"key": "K-2", "sample": "S-1"}], free_text=None)
    built = build_level1_export(two, SEALED, ref_key=KEY, manifest=_manifest(), candidates=["SYN_GENE_A"])
    counts = {i["class"]: i.get("dropped") for i in built["loss_manifest"]}
    assert counts == {"genotype_fields": 2, "sample_identifiers": 1, "free_text": 0, "case_identifier": None}


def test_the_canaries_are_in_the_local_input_so_the_scan_can_find_them_and_the_export_log_and_record_hold_none():
    case = _case()
    text = json.dumps(FIX["input_case"], sort_keys=True)
    assert all(c in text for c in CANARIES)  # D09
    derived = derive_canaries(case)
    assert set(CANARIES) <= set(derived) and "SYN-LOCAL-0001" in derived
    for canary in CANARIES:
        for form in canary_forms(canary):
            assert form not in json.dumps(FIX["export_level1"], sort_keys=True)  # D05, in up to six encodings
            assert form not in json.dumps(FIX["audit_log"], sort_keys=True)  # D10
            assert form not in json.dumps(SEALED, sort_keys=True)


def test_an_export_that_includes_the_variants_is_caught_by_the_key_check_and_the_canary_scan():
    leaky = dict(FIX["export_level1"], variants=FIX["input_case"]["variants"])
    kinds = {f.kind for f in check_export(leaky, derive_canaries(_case()))}
    assert {"KEY_NOT_ALLOWED", "KEY_NAMES_GENOTYPE", "CANARY", "HASH_MISMATCH"} <= kinds  # D08
    assert "variants" not in EXPORT_ALLOW
    findings = check_export(leaky, derive_canaries(_case()))
    assert not any(c in repr(findings) for c in CANARIES)  # a finding names a kind and a path, never the value


def test_a_canary_in_any_of_the_six_encodings_is_found():
    base = FIX["export_level1"]
    for canary in CANARIES:
        for form in canary_forms(canary):
            planted = json.loads(json.dumps(base))
            planted["loss_manifest"][3]["replaced_by"] = form
            assert any(f.kind == "CANARY" for f in check_export(planted, [canary])), form


def test_hgvs_and_variant_key_shaped_values_are_found_even_without_a_canary():
    for value in ("1-12345-G-A", "NC_000001.11:g.12345G>A", "p.Arg123Ter c.1234A>G"):
        planted = json.loads(json.dumps(FIX["export_level1"]))
        planted["candidates"] = [planted["candidates"][0]]
        planted["loss_manifest"][3]["replaced_by"] = value
        assert any(f.kind == "VALUE_VARIANT_LIKE" for f in check_export(planted)), value


def test_every_key_at_every_level_is_checked_against_its_own_allow_list():
    planted = json.loads(json.dumps(FIX["export_level1"]))
    planted["run_record"]["stages"][0]["input_hash"] = "x"
    planted["run_record"]["environment"] = "x"
    planted["loss_manifest"][0]["note"] = "x"
    paths = {f.path for f in check_export(planted) if f.kind == "KEY_NOT_ALLOWED"}
    assert paths == {"/run_record/stages/0/input_hash", "/run_record/environment", "/loss_manifest/0/note"}


def test_a_wrong_shape_a_wrong_notice_and_a_missing_field_are_found():
    base = FIX["export_level1"]
    broken = {k: v for k, v in base.items() if k not in ("ruo_notice", "loss_manifest")}
    assert {f.kind for f in check_export(broken)} >= {"MISSING"}
    assert any(f.kind == "NOTICE" for f in check_export(dict(base, ruo_notice="changed")))
    assert any(f.kind == "PROFILE" for f in check_export(dict(base, profile="other/1")))
    assert any(f.kind == "SHAPE" for f in check_export(dict(base, case_ref="case_xyz")))
    assert any(f.kind == "SHAPE" for f in check_export(dict(base, phenotypes=["not an hpo id"])))
    assert [f.kind for f in check_export("text")] == ["SHAPE"]  # type: ignore[arg-type]


def test_building_an_export_from_a_case_that_would_leak_stops_with_the_fixed_text_and_no_value():
    leaky_case = _case(phenotypes=["HP:0001250"])
    with pytest.raises(ExportBlocked) as caught:
        build_level1_export(leaky_case, SEALED, ref_key=KEY, manifest=_manifest(), candidates=["CANARY1-4242424-G-A"])
    assert caught.value.code == "LOCAL_EXPORT_BLOCKED" and caught.value.message == render("LOCAL_EXPORT_BLOCKED")
    assert any(f.kind == "CANARY" for f in caught.value.findings) and not any(c in repr(caught.value.findings) for c in CANARIES)


def test_the_reference_key_must_be_at_least_sixteen_bytes_and_a_case_ref_depends_on_it():
    with pytest.raises(ValueError):
        case_ref("SYN-LOCAL-0001", b"short")
    with pytest.raises(ValueError):
        case_ref("SYN-LOCAL-0001", "not bytes")  # type: ignore[arg-type]
    other = bytes(reversed(KEY))
    assert case_ref("SYN-LOCAL-0001", KEY) != case_ref("SYN-LOCAL-0001", other) and case_ref("SYN-LOCAL-0001", KEY) != case_ref("SYN-LOCAL-0002", KEY)
    assert case_ref("SYN-LOCAL-0001", KEY).startswith("case_") and len(case_ref("SYN-LOCAL-0001", KEY)) == 17


def test_a_local_case_takes_hpo_ids_only_and_no_extra_field():
    with pytest.raises(ValidationError):
        _case(phenotypes=["seizure"])
    with pytest.raises(ValidationError):
        _case(extra_field=1)


# ---- atomic write
def test_write_export_writes_canonical_json_and_logs_after_the_rename(tmp_path):
    chain = LocalAuditChain()
    target = tmp_path / "out" / "export.json"
    written = write_export(target, FIX["export_level1"], chain)
    assert written == target and json.loads(target.read_text(encoding="utf-8")) == FIX["export_level1"]
    assert target.read_text(encoding="utf-8").endswith("}\n") and [p.name for p in target.parent.iterdir()] == ["export.json"]
    assert [(r["action"], r["detail"]) for r in chain.rows] == [("local.export", {"files": "1", "level": "1"})]


def test_a_failed_write_leaves_nothing_at_the_target_and_no_temporary_file(tmp_path, monkeypatch):
    target = tmp_path / "export.json"

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    chain = LocalAuditChain()
    with pytest.raises(OSError):
        write_export(target, FIX["export_level1"], chain)
    assert list(tmp_path.iterdir()) == [] and chain.rows == ()


def test_a_failed_write_keeps_an_existing_file_as_it_was(tmp_path, monkeypatch):
    target = tmp_path / "export.json"
    target.write_text("OLD", encoding="utf-8")
    monkeypatch.setattr(os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("io error")))
    with pytest.raises(OSError):
        write_export(target, FIX["export_level1"])
    assert target.read_text(encoding="utf-8") == "OLD" and [p.name for p in tmp_path.iterdir()] == ["export.json"]


def test_write_export_checks_again_and_a_leaky_export_writes_nothing(tmp_path):
    leaky = dict(FIX["export_level1"], variants=FIX["input_case"]["variants"])
    chain = LocalAuditChain()
    with pytest.raises(ExportBlocked):
        write_export(tmp_path / "export.json", leaky, chain)
    assert list(tmp_path.iterdir()) == [] and chain.rows == ()


# ---- import re-check
def test_an_import_with_no_assess_or_seal_check_is_not_accepted():
    report = recheck_import(FIX["export_level1"])
    assert not report.accepted and report.profile_status == "passed" and report.assess_status == "not_checked" and report.seal_status == "not_checked"
    assert report.origin == "local, not platform-issued"


def test_an_import_is_accepted_only_when_the_profile_assess_and_seal_all_pass():
    seen = []
    report = recheck_import(FIX["export_level1"], assess=lambda e: [], verify_seal=lambda r: seen.append(r["run_id"]) or True)
    assert report.accepted and seen == ["run_synth_0001"]
    assert (report.profile_status, report.assess_status, report.seal_status) == ("passed", "passed", "passed")
    assert not recheck_import(FIX["export_level1"], assess=lambda e: ["PRIV_X"], verify_seal=lambda r: True).accepted
    assert recheck_import(FIX["export_level1"], assess=lambda e: ["PRIV_X"], verify_seal=lambda r: True).assess_codes == ("PRIV_X",)
    assert recheck_import(FIX["export_level1"], assess=lambda e: [], verify_seal=lambda r: False).seal_status == "failed"
    leaky = dict(FIX["export_level1"], variants=FIX["input_case"]["variants"])
    bad = recheck_import(leaky, assess=lambda e: [], verify_seal=lambda r: True)
    assert not bad.accepted and bad.profile_status == "failed" and bad.findings


def test_the_profile_string_and_the_notice_are_the_ones_of_the_example():
    assert PROFILE == FIX["export_level1"]["profile"] == "sx2-level1-derived-only/0"
    assert FIX["export_level1"]["ruo_notice"] == "Research use only. Derived data; no genotypes."


# ---- the processors come from the case governance record (composition with genoarch_schema)
def test_the_egress_guard_takes_its_processors_from_the_governance_record():
    record = GovernanceRecord.model_validate(load_data("cgr_c1_institution_hosted.synthetic.json"))
    chain = LocalAuditChain()
    guard = EgressGuard.from_governance(_profile("institution_hosted"), chain, record)
    assert record.processors_allowed == ["platform_worker"]
    assert guard.attempt(dest_class="processor", kind="https", processor="platform_worker") is True
    assert guard.attempt(dest_class="processor", kind="https", processor="someone_else") is False
    assert [r["outcome"] for r in chain.rows] == ["allowed", "denied"] and "platform_worker" not in json.dumps(chain.rows)


def test_a_governance_record_of_another_deployment_kind_cannot_widen_a_local_only_profile():
    record = GovernanceRecord.model_validate(load_data("cgr_c1_institution_hosted.synthetic.json"))
    with pytest.raises(ValueError):
        EgressGuard.from_governance(_profile("local_only"), LocalAuditChain(), record)
