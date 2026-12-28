"""The Provenance Run Crate export: structure, the rules it enforces, the sidecar, versions, determinism and golden files."""
import copy
import json

import pytest
from genoarch_prov import (
    CONTEXTS,
    NOTICE,
    SIDECAR_NAME,
    CrateError,
    build_run_crate,
    build_sidecar,
    dump_json,
    execution_manifest,
    local_inputs_manifest,
    validate_run_crate,
    write_run_crate,
)
from genoarch_prov.crate import crate_spec_uri, profile_uri
from prov_helpers import check_golden, example_chain, example_events, example_record


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    log, chained = example_chain(tmp_path_factory.mktemp("crate") / "p.jsonl")
    record = example_record()
    crate, sidecar = build_run_crate(record, events=chained)
    return record, chained, crate, sidecar


def entities(crate):
    return {e["@id"]: e for e in crate["@graph"]}


def of_type(crate, kind):
    return sorted(e["@id"] for e in crate["@graph"] if e.get("@type") == kind)


def props(entity):
    return {p["name"]: p["value"] for p in entity.get("additionalProperty", [])}


def test_the_example_crate_has_the_expected_entities(built):
    _, _, crate, _ = built
    assert crate["@context"] == "https://w3id.org/ro/crate/1.3/context" and len(crate["@graph"]) == 25
    assert of_type(crate, "CreateAction") == ["#act-toy_float_reduce_fsum", "#act-toy_float_reduce_naive", "#act-toy_live_fetch", "#act-toy_permutation_null"]
    assert len(of_type(crate, "SoftwareApplication")) == 7 and len(of_type(crate, "Dataset")) == 1 + 4 + 5 and of_type(crate, "File") == [SIDECAR_NAME]


def test_the_descriptor_and_root_follow_the_ro_crate_shape(built):
    record, _, crate, _ = built
    by_id = entities(crate)
    descriptor, root = by_id["ro-crate-metadata.json"], by_id["./"]
    assert descriptor == {"@id": "ro-crate-metadata.json", "@type": "CreativeWork", "about": {"@id": "./"}, "conformsTo": {"@id": "https://w3id.org/ro/crate/1.3"}}
    assert root["@type"] == "Dataset" and root["name"] == f"UDP run {record['run_id']}" and root["datePublished"] == record["finished_at"][:10]
    assert [c["@id"] for c in root["conformsTo"]] == ["https://w3id.org/ro/wfrun/provenance/0.6", "#udp-run-profile"]
    assert NOTICE in root["description"] and record["label"] in root["description"] and "4 of 6 stages produced an output" in root["description"]
    assert SIDECAR_NAME in [h["@id"] for h in root["hasPart"]] and len(root["hasPart"]) == 1 + 5 and len(root["mentions"]) == 4
    assert "license" not in root  # an owner decision: no licence is asserted for a run crate


def test_the_root_carries_run_status_hash_scheme_and_the_provenance_range(built):
    record, chained, crate, _ = built
    root_props = props(entities(crate)["./"])
    assert root_props["run_id"] == record["run_id"] and root_props["run_status"] == "PARTIAL" and root_props["knowledge_asof"] == "2026-11-30"
    assert root_props["hash_scheme"] == "sha256" and root_props["profile_hash"] == record["profile_hash"]
    assert (root_props["prov_event_seq_first"], root_props["prov_event_seq_last"], root_props["prov_chain_head"]) == (1, len(chained), chained[-1]["hash"])


def test_each_action_has_instrument_times_objects_and_result(built):
    record, _, crate, _ = built
    by_id = entities(crate)
    action = by_id["#act-toy_float_reduce_naive"]
    stage = next(s for s in record["stage_runs"] if s["stage"] == "toy_float_reduce_naive")
    assert action["instrument"] == {"@id": "#stage-toy_float_reduce_naive"} and by_id["#stage-toy_float_reduce_naive"]["@type"] == "SoftwareApplication"
    assert (action["startTime"], action["endTime"]) == (stage["started_at"], stage["finished_at"])
    assert action["result"] == [{"@id": "#output-toy_float_reduce_naive"}]
    assert {"@id": "#output-toy_permutation_null"} in action["object"]  # the upstream output it consumed
    assert by_id["#output-toy_float_reduce_naive"]["identifier"] == [{"@type": "PropertyValue", "name": "sha256", "value": stage["output_hash"]}]
    action_props = props(action)
    assert action_props["tries"] == 1 and action_props["determinism_class"] == "tolerance" and action_props["seed"] == stage["seed"]
    assert props(by_id["#act-toy_live_fetch"])["tries"] == 2 and props(by_id["#stage-toy_float_reduce_naive"])["container_digest"].startswith("sha256:")


def test_pins_become_web_datasets_with_hash_retrieval_date_and_no_content_url(built):
    _, _, crate, _ = built
    pins = [e for e in crate["@graph"] if e["@id"].startswith("https://") and e["@type"] == "Dataset"]
    assert len(pins) == 5 and all(e["@type"] == "Dataset" and e["sdDatePublished"] == "2026-12-23" and "contentUrl" not in e for e in pins)
    pin = entities(crate)["https://example.invalid/udp-synthetic/synthetic_release_db"]
    assert pin["identifier"][0]["name"] == "sha256" and len(pin["identifier"][0]["value"]) == 64 and pin["version"] == "synthetic-synthetic_release_db"
    assert props(pin) == {"licence_class": "B", "asof_status": "exact", "pin_kind": "release_tag", "artifact_retained": True}
    assert "https://example.invalid/udp-synthetic/synthetic_live_api_expired" not in entities(crate)


@pytest.mark.parametrize("letter", ["A", "B", "C", "D", "U"])
def test_no_licence_class_ever_exports_content(letter):
    record = example_record()
    for pin in record["resource_pins"]:
        pin["licence_class"] = letter
    crate, _ = build_run_crate(record)
    assert "contentUrl" not in json.dumps(crate)


def test_the_sidecar_lists_the_absent_stages_with_their_reasons_and_the_withheld_pin(built):
    _, _, _, sidecar = built
    absent = {a["stage"]: a for a in sidecar["absent"]}
    assert set(absent) == {"toy_lookup_release", "toy_gpu_predict"}
    assert absent["toy_lookup_release"]["status"] == "ABSTAINED" and absent["toy_lookup_release"]["abstention"]["reason"] == "no_evidence_found"
    assert absent["toy_gpu_predict"]["denial"]["code"] == "insufficient_credits" and absent["toy_gpu_predict"]["credits"] == {"reserved": 0, "settled": 0}
    assert sidecar["withheld_pins"] == [{"resource": "synthetic_live_api_expired", "reason": "refused"}]
    record_order = ["toy_live_fetch", "toy_permutation_null", "toy_float_reduce_fsum", "toy_float_reduce_naive"]
    assert [s["stage"] for s in sidecar["stages"]] == record_order
    assert sidecar["notice"] == NOTICE and sidecar["ledger"] == {"ceiling": 30, "spent": 5, "refunded": 1} and sidecar["run"]["status"] == "PARTIAL"


def test_the_sidecar_is_listed_as_a_file_with_its_own_hash(built):
    import hashlib

    _, _, crate, sidecar = built
    entry = entities(crate)[SIDECAR_NAME]
    assert entry["@type"] == "File" and entry["identifier"][0]["value"] == hashlib.sha256(dump_json(sidecar).encode("utf-8")).hexdigest()


def test_the_execution_manifest_fills_only_the_items_this_package_owns(built):
    record, chained, _, sidecar = built
    manifest = sidecar["execution_manifest"]
    assert manifest == execution_manifest(record, chained)
    assert manifest["run"]["run_id"] == record["run_id"]
    assert manifest["asof"] == {"requested": "2026-11-30", "pin_modes": {"approximate": 1, "exact": 4, "refused": 1}}
    assert manifest["code"]["stage_versions"]["toy_gpu_predict"] == "1.0.0" and manifest["containers"]["toy_live_fetch"].startswith("sha256:")
    assert set(manifest["random"]["seeds"]) == {"toy_float_reduce_fsum", "toy_float_reduce_naive", "toy_live_fetch", "toy_permutation_null"}
    modes = {d["stage"]: (d["deterministic"], d["replay_mode"]) for d in manifest["determinism"]}
    assert modes["toy_permutation_null"] == (True, "recompute") and modes["toy_float_reduce_naive"] == (False, "recompute_within_tolerance")
    assert modes["toy_live_fetch"] == (False, "stored_output") and len(manifest["outputs"]) == 4
    assert manifest["prov"] == {"event_seq_first": 1, "event_seq_last": len(chained)}
    assert "M14" not in json.dumps(manifest) and "M03 pins" in manifest["owned_elsewhere"]


def test_input_hashes_are_available_locally_and_never_exported(built):
    record, _, crate, sidecar = built
    local = local_inputs_manifest(record)
    hashes = list(local["case_input_hashes"].values()) + [v["input_hash"] for v in local["stage_inputs"].values() if v["input_hash"]]
    exported = json.dumps(crate) + json.dumps(sidecar)
    assert len(hashes) >= 5 and all(h not in exported for h in hashes)
    assert "case_ref" not in exported and "governance_id" not in exported and record["request"]["case_ref"] not in exported
    assert record["request"]["governance_id"] not in exported


@pytest.mark.parametrize("version", sorted(CONTEXTS))
def test_each_supported_ro_crate_version_builds_and_validates(version):
    crate, sidecar = build_run_crate(example_record(), ro_crate_version=version)
    assert crate["@context"] == CONTEXTS[version] == f"https://w3id.org/ro/crate/{version}/context"
    assert entities(crate)["ro-crate-metadata.json"]["conformsTo"] == {"@id": crate_spec_uri(version)} and validate_run_crate(crate, sidecar) == []


def test_the_profile_version_is_a_parameter():
    crate, sidecar = build_run_crate(example_record(), profile_version="0.5")
    assert entities(crate)["./"]["conformsTo"][0] == {"@id": profile_uri("0.5")} and entities(crate)[profile_uri("0.5")]["version"] == "0.5"
    assert validate_run_crate(crate, sidecar) == []


@pytest.mark.parametrize("bad", ["2.0", "1.0", "", None, 1.3])
def test_an_unknown_ro_crate_version_is_refused(bad):
    with pytest.raises(CrateError, match="ro_crate_version"):
        build_run_crate(example_record(), ro_crate_version=bad)


def test_the_export_is_pure_and_byte_stable(built):
    record, chained, crate, sidecar = built
    before = copy.deepcopy(record)
    again_crate, again_sidecar = build_run_crate(record, events=chained)
    assert record == before and dump_json(again_crate) == dump_json(crate) and dump_json(again_sidecar) == dump_json(sidecar)
    assert dump_json(crate).endswith("}\n") and dump_json({"b": 1, "a": "\u00e9"}) == '{\n  "a": "\u00e9",\n  "b": 1\n}\n'


def test_write_run_crate_writes_two_files_and_the_same_bytes_every_time(built, tmp_path):
    record, chained, crate, sidecar = built
    first = write_run_crate(tmp_path / "new" / "dir", record, events=chained)
    second = write_run_crate(tmp_path / "other", record, events=chained)
    assert [p.name for p in first] == ["ro-crate-metadata.json", "udp-run-sidecar.json"]
    assert [p.read_bytes() for p in first] == [p.read_bytes() for p in second] == [dump_json(crate).encode("utf-8"), dump_json(sidecar).encode("utf-8")]
    assert b"\r" not in first[0].read_bytes()


def test_golden_crate_and_sidecar(built):
    _, _, crate, sidecar = built
    check_golden("ro-crate-metadata.json", dump_json(crate))
    check_golden("udp-run-sidecar.json", dump_json(sidecar))


def test_events_for_another_run_are_ignored_and_a_missing_log_leaves_out_the_range():
    record = example_record()
    stranger = [{**e, "seq": i, "run_id": "run_other", "hash": "a" * 64} for i, e in enumerate(example_events(), start=1)]
    crate, sidecar = build_run_crate(record, events=stranger)
    plain, _ = build_run_crate(record)
    assert dump_json(crate) == dump_json(plain) and "prov_event_seq_first" not in json.dumps(plain) and sidecar["execution_manifest"]["prov"] is None


def test_a_record_without_a_label_has_no_label_in_the_description():
    record = example_record()
    del record["label"]
    crate, _ = build_run_crate(record)
    assert entities(crate)["./"]["description"].startswith(NOTICE)


@pytest.mark.parametrize("change,reason", [({"url": None}, "no_absolute_url"), ({"url": "relative/path"}, "no_absolute_url"), ({"sha256": None}, "no_sha256"),
                                           ({"retrieved": None}, "no_retrieval_date"), ({"asof_mode": "refused"}, "refused")])
def test_a_pin_that_cannot_be_described_fully_stays_in_the_sidecar(change, reason):
    record = example_record()
    record["resource_pins"][0].update(change)
    crate, sidecar = build_run_crate(record)
    name = record["resource_pins"][0]["resource"]
    assert {"resource": name, "reason": reason} in sidecar["withheld_pins"] and validate_run_crate(crate, sidecar) == []
    assert not any(e["@id"].endswith("/" + name) for e in crate["@graph"])


def test_a_run_with_no_successful_stage_exports_no_action():
    record = example_record()
    for stage in record["stage_runs"]:
        if stage["status"] == "SUCCEEDED":
            stage["status"], stage["output_hash"] = "FAILED", None
    crate, sidecar = build_run_crate(record)
    assert of_type(crate, "CreateAction") == [] and sidecar["stages"] == [] and len(sidecar["absent"]) == 6 and validate_run_crate(crate, sidecar) == []
    assert entities(crate)["./"]["mentions"] == []


@pytest.mark.parametrize("drop", ["run_id", "status", "request", "stage_runs"])
def test_a_record_missing_a_top_level_field_is_refused(drop):
    record = example_record()
    del record[drop]
    with pytest.raises(CrateError, match=drop):
        build_run_crate(record)


@pytest.mark.parametrize("drop", ["stage", "version", "status", "determinism_class"])
def test_a_stage_run_missing_a_field_is_refused(drop):
    record = example_record()
    del record["stage_runs"][0][drop]
    with pytest.raises(CrateError, match=drop):
        build_run_crate(record)


@pytest.mark.parametrize("drop", ["started_at", "finished_at"])
def test_a_successful_stage_without_its_times_is_refused(drop):
    record = example_record()
    next(s for s in record["stage_runs"] if s["status"] == "SUCCEEDED")[drop] = None
    with pytest.raises(CrateError, match=drop):
        build_run_crate(record)


def test_a_record_without_any_time_is_refused():
    record = example_record()
    record["started_at"] = record["finished_at"] = None
    with pytest.raises(CrateError, match="started_at"):
        build_run_crate(record)


def test_build_sidecar_alone_matches_the_one_built_with_the_crate(built):
    record, chained, _, sidecar = built
    assert build_sidecar(record, chained) == sidecar


@pytest.mark.parametrize("bad", [["1.3"], {"1.3": 1}, b"1.3", 13])
def test_a_version_that_is_not_text_is_refused_without_a_type_error(bad):
    with pytest.raises(CrateError, match="ro_crate_version"):
        build_run_crate(example_record(), ro_crate_version=bad)


@pytest.mark.parametrize("bad", ["", "v0.6", "0.6-beta", "0.6\n", "1.2.3.4.5", "0..6", ".6", None, 0.6, ["0.6"]])
def test_a_profile_version_must_be_dot_separated_numbers(bad):
    with pytest.raises(CrateError, match="profile_version"):
        build_run_crate(example_record(), profile_version=bad)


@pytest.mark.parametrize("good", ["0.6", "1", "10.20.30", "0.0.1.2"])
def test_plain_numeric_profile_versions_are_accepted(good):
    crate, sidecar = build_run_crate(example_record(), profile_version=good)
    assert entities(crate)["./"]["conformsTo"][0] == {"@id": profile_uri(good)} and validate_run_crate(crate, sidecar) == []


def mangled(change):
    record = example_record()
    change(record)
    return record


@pytest.mark.parametrize("record", [
    pytest.param(None, id="none"), pytest.param([], id="list"), pytest.param("run", id="string"), pytest.param(5, id="int"),
    pytest.param(mangled(lambda r: r.update(request="not a mapping")), id="request-not-a-mapping"),
    pytest.param(mangled(lambda r: r.update(stage_runs="not a list")), id="stage-runs-not-a-list"),
    pytest.param(mangled(lambda r: r.update(stage_runs=[1, 2])), id="stage-runs-not-mappings"),
    pytest.param(mangled(lambda r: r.update(resource_pins="not a list")), id="pins-not-a-list"),
    pytest.param(mangled(lambda r: r.update(resource_pins=[{"url": "https://example.invalid/x"}])), id="pin-without-a-resource"),
    pytest.param(mangled(lambda r: r.update(resource_pins=[5])), id="pin-not-a-mapping"),
])
def test_a_record_of_the_wrong_shape_is_a_crate_error_in_every_public_function(record):
    for function in (build_run_crate, build_sidecar, execution_manifest, local_inputs_manifest):
        with pytest.raises(CrateError):
            function(record)


def test_two_pins_that_share_one_url_export_once_and_the_second_is_withheld(built):
    record = example_record()
    twin = dict(record["resource_pins"][0], resource="synthetic_twin_resource")
    record["resource_pins"].append(twin)
    crate, sidecar = build_run_crate(record)
    ids = [e["@id"] for e in crate["@graph"]]
    assert len(ids) == len(set(ids)) and {"resource": "synthetic_twin_resource", "reason": "duplicate_url"} in sidecar["withheld_pins"]
    assert validate_run_crate(crate, sidecar) == []
