"""SF4 task 12: the RO-Crate export target on top of genoarch_prov, with files, PROV-O terms, the version rule and a validator stand-in."""

import copy
import hashlib
import json

import pytest
from genoarch_interop import export_level1
from genoarch_interop_ext import RoCrateError, Settings, check_profile_versions, export_ro_crate
from genoarch_interop_ext.ro_crate import PHENOPACKET_FILE, PROV
from genoarch_prov import SIDECAR_NAME, build_run_crate
from genoarch_schema import canonical_json

from .helpers import check_golden, golden_json, load_example, trio_case


@pytest.fixture(scope="module")
def record():
    return load_example("run_record.synthetic.json")


@pytest.fixture(scope="module")
def level1():
    return export_level1(trio_case(), hpo_version="2026-12-09", created="2026-12-23T00:00:00Z")


def by_id(crate):
    return {e["@id"]: e for e in crate["@graph"]}


def test_the_default_export_is_ro_crate_1_3_with_the_prov_files_and_a_label(record, level1):
    out = export_ro_crate(record, level1=level1, dossier_files=[{"name": "dossier.json", "content": "{}\n", "derived_from": ["#output-toy_permutation_null"]}])
    assert out.version_used == "1.3" and not out.fallback_used and out.artefact["@context"].endswith("/1.3/context")
    assert out.sidecar["default_assumed"] == [{"decision": "D-SF4-4", "value": "1.3", "basis": "DEFAULT_ASSUMED"}]
    entities = by_id(out.artefact)
    assert {"./", "ro-crate-metadata.json", PHENOPACKET_FILE, "dossier.json", SIDECAR_NAME} <= set(entities)
    root_parts = {p["@id"] for p in entities["./"]["hasPart"]}
    assert {PHENOPACKET_FILE, "dossier.json", SIDECAR_NAME} <= root_parts
    assert entities["dossier.json"][PROV + "wasDerivedFrom"] == [{"@id": "#output-toy_permutation_null"}]
    assert entities["#output-toy_permutation_null"][PROV + "wasGeneratedBy"] == {"@id": "#act-toy_permutation_null"}
    assert any(PROV + "used" in e for e in entities.values() if e.get("@type") == "CreateAction")
    assert set(out.files) == {PHENOPACKET_FILE, "dossier.json", SIDECAR_NAME}


def test_file_hashes_in_the_crate_match_the_bytes(record, level1):
    out = export_ro_crate(record, level1=level1, dossier_files=[{"name": "notes.txt", "content": b"abc"}])
    entities = by_id(out.artefact)
    for name, data in out.files.items():
        recorded = [p["value"] for p in entities[name]["identifier"] if p["name"] == "sha256"]
        assert hashlib.sha256(data).hexdigest() in recorded


def test_two_exports_are_byte_identical(record, level1):
    first = export_ro_crate(record, level1=level1)
    second = export_ro_crate(copy.deepcopy(record), level1=level1)
    assert canonical_json(first.to_dict()) == canonical_json(second.to_dict()) and first.files == second.files and first.content_sha256 == second.content_sha256


def test_the_export_matches_golden(record, level1):
    out = export_ro_crate(record, level1=level1, dossier_files=[{"name": "dossier.json", "content": "{}\n", "derived_from": ["#output-toy_permutation_null"]}])
    check_golden("ro_crate_export.json", golden_json({"synthetic_notice": "SYNTHETIC, not a real person", **out.to_dict()}))


def test_a_validator_that_rejects_1_3_makes_the_export_fall_back_to_1_2(record):
    tried = []

    def validator(crate, files):
        tried.append(crate["@context"])
        return ["REJECTED"] if crate["@context"].endswith("/1.3/context") else []

    out = export_ro_crate(record, validator=validator)
    assert out.version_used == "1.2" and out.fallback_used and out.sidecar["fallback_used"] is True and len(tried) == 2
    with pytest.raises(RoCrateError) as info:
        export_ro_crate(record, validator=lambda c, f: ["REJECTED"])
    assert info.value.code == "E_RC_REJECTED"


def test_another_owner_value_changes_the_output(record):
    default, other = export_ro_crate(record), export_ro_crate(record, settings=Settings(ro_crate_version="1.2"))
    assert default.version_used == "1.3" and other.version_used == "1.2" and not other.fallback_used
    assert other.sidecar["default_assumed"][0]["basis"] == "CALLER_SET" and default.content_sha256 != other.content_sha256
    with pytest.raises(Exception):
        export_ro_crate(record, settings=Settings(ro_crate_version="2.0"))


@pytest.mark.parametrize(
    "spec",
    [
        {"name": "../x.json", "content": "a"},
        {"name": "ro-crate-metadata.json", "content": "a"},
        {"name": SIDECAR_NAME, "content": "a"},
        {"name": "a b.txt", "content": "a"},
        {"name": "ok.txt", "content": 5},
        {"content": "a"},
    ],
)
def test_unsafe_file_specs_are_refused(record, spec):
    with pytest.raises(RoCrateError):
        export_ro_crate(record, dossier_files=[spec])


def test_a_file_name_used_twice_and_an_unknown_derivation_are_refused(record, level1):
    with pytest.raises(RoCrateError):
        export_ro_crate(record, dossier_files=[{"name": "a.txt", "content": "1"}, {"name": "a.txt", "content": "2"}])
    with pytest.raises(RoCrateError):
        export_ro_crate(record, level1=level1, dossier_files=[{"name": PHENOPACKET_FILE, "content": "1"}])
    with pytest.raises(RoCrateError) as info:
        export_ro_crate(record, dossier_files=[{"name": "a.txt", "content": "1", "derived_from": ["#output-nothing"]}])
    assert info.value.code == "E_RC_DERIVED_UNKNOWN"


def test_the_loss_manifest_names_what_never_leaves_and_the_absent_stages(record, level1):
    out = export_ro_crate(record, level1=level1)
    fields = {m["field"] for m in out.loss_manifest}
    assert {"input_hash", "case_ref", "governance_id", "pin_content_for_classes_C_D_U", "stage:toy_gpu_predict", "stage:toy_lookup_release"} <= fields
    assert any(f.startswith("phenopacket.") for f in fields) and "input_hash" not in json.dumps(out.artefact)


def test_the_stand_in_validator_catches_a_tampered_file_and_a_dangling_prov_reference(record):
    out = export_ro_crate(record, dossier_files=[{"name": "a.txt", "content": "1"}])
    seen = {}

    def inspect(crate, files):
        seen["crate"], seen["files"] = crate, files
        return []

    export_ro_crate(record, dossier_files=[{"name": "a.txt", "content": "1"}], validator=inspect)
    from genoarch_interop_ext.ro_crate import _issues

    prov_sidecar = json.loads(out.files[SIDECAR_NAME])
    assert _issues(seen["crate"], prov_sidecar, seen["files"]) == []
    tampered = {**seen["files"], "a.txt": b"2"}
    assert "FILE_HASH_MISMATCH a.txt" in _issues(seen["crate"], prov_sidecar, tampered)
    dangling = copy.deepcopy(seen["crate"])
    by_id(dangling)["a.txt"][PROV + "wasDerivedFrom"] = [{"@id": "#nowhere"}]
    assert "PROV_DANGLING_REF a.txt" in _issues(dangling, prov_sidecar, seen["files"])
    missing = {k: v for k, v in seen["files"].items() if k != "a.txt"}
    assert _issues(seen["crate"], prov_sidecar, missing) == []


def test_profile_versions_agree_in_every_built_version(record):
    for version in ("1.3", "1.2", "1.1"):
        crate, _ = build_run_crate(record, ro_crate_version=version)
        assert check_profile_versions(crate) == []
    crate, _ = build_run_crate(record)
    bad = copy.deepcopy(crate)
    by_id(bad)["ro-crate-metadata.json"]["conformsTo"] = {"@id": "https://w3id.org/ro/crate/1.1"}
    assert check_profile_versions(bad) == ["DESCRIPTOR_VERSION_MISMATCH"]
    assert check_profile_versions({"@context": "https://example.invalid/"}) == ["CONTEXT_UNKNOWN"]
