"""S17-13: the release package builder and the deposit guard (S17 section 4.8; owner decisions D-S17-6 and D-S17-7)."""

import json
from dataclasses import replace
from hashlib import sha256

import pytest
from genoarch_report_ext import s17_release as rel
from genoarch_report_ext.decisions import Settings
from genoarch_report_ext.errors import ExtRefused

from .helpers import s17_report


def meta(**over):
    base = {
        "name": "Synthetic release",
        "description": "A synthetic example package.",
        "date_published": "2026-12-25",
        "license": "MIT",
        "title": "Synthetic release",
        "version": "0.1.0",
        "authors": ["AUTHORS NAME"],
        "data_scope": "synthetic",
        "environment": {
            "container_digests": [{"name": "img", "image_digest": "sha256:" + "ab" * 32}],
            "model_revisions": [],
            "prompt_versions": [{"name": "p", "version": "1"}],
            "seeds": [{"name": "run", "value": 7}],
        },
    }
    base.update(over)
    return base


def consent(report, **over):
    base = {
        "actor_type": "human_session",
        "scope": rel.CONSENT_SCOPE,
        "decided_by_ref": "acct-synth-01",
        "report_content_digest": report["header"]["content_sha256"],
        "decided_at": "2026-12-25T10:00:00Z",
    }
    base.update(over)
    return base


def test_the_default_package_has_six_files_passes_the_local_check_and_is_byte_stable():
    pkg = rel.build_release(meta(), s17_report())
    assert sorted(pkg.files) == ["CITATION.cff", "ENVIRONMENT.json", "HASHES.sha256", "LICENCES.tsv", "NOTICE.txt", "ro-crate-metadata.json"]
    assert rel.check_package(pkg) == [] and pkg.crate_version == "1.3" and pkg.data_scope == "synthetic"
    assert pkg.files == rel.build_release(meta(), s17_report()).files
    assert pkg.files["CITATION.cff"].startswith(b"cff-version: 1.2.0\n") and b'"AUTHORS NAME"' in pkg.files["CITATION.cff"]
    labels = {r["decision_id"]: r["label"] for r in pkg.default_assumed}
    assert labels == {"D-S17-6": "DEFAULT_ASSUMED", "D-S17-7": "DEFAULT_ASSUMED"}


def test_the_crate_names_its_version_and_a_different_version_changes_the_output():
    default = rel.build_release(meta(), s17_report())
    older = rel.build_release(meta(), s17_report(), settings=Settings(s17_ro_crate_version="1.2"))
    for pkg, version in ((default, "1.3"), (older, "1.2")):
        graph = json.loads(pkg.files[rel.CRATE_FILE])["@graph"]
        assert next(n for n in graph if n["@id"] == rel.CRATE_FILE)["conformsTo"] == {"@id": f"https://w3id.org/ro/crate/{version}"}
        root = next(n for n in graph if n["@id"] == "./")
        assert all(root[k] for k in ("name", "description", "datePublished", "license"))
    assert default.files[rel.CRATE_FILE] != older.files[rel.CRATE_FILE] and rel.check_package(older) == []


def test_the_licence_manifest_renders_attributions_verbatim_and_the_hash_manifest_matches():
    report = s17_report()
    pkg = rel.build_release(meta(), report)
    licences = pkg.files["LICENCES.tsv"].decode()
    assert all(pin["attribution"] in licences for pin in report["pins"])
    for line in pkg.files["HASHES.sha256"].decode().splitlines():
        digest, name = line.split("  ")
        assert sha256(pkg.files[name]).hexdigest() == digest and name != "HASHES.sha256"


@pytest.mark.parametrize("cls", ["D", "U"])
def test_a_class_d_or_u_resource_is_refused_not_copied(cls):
    report = s17_report()
    report["pins"][1]["licence_class"] = cls
    with pytest.raises(ExtRefused) as caught:
        rel.build_release(meta(), report)
    assert caught.value.code == "RELEASE_CLASS_D_OR_U"


def test_a_pin_without_its_fields_or_a_report_without_pins_is_refused():
    report = s17_report()
    del report["pins"][0]["attribution"]
    with pytest.raises(ExtRefused) as caught:
        rel.build_release(meta(), report)
    assert caught.value.code == "PIN_FIELD_MISSING"
    for bad in ({}, {"header": {}}, "report"):
        with pytest.raises(ExtRefused) as shape:
            rel.build_release(meta(), bad)
        assert shape.value.code == "REPORT_SHAPE"


@pytest.mark.parametrize(
    "over", [{"date_published": "25 Dec 2026"}, {"data_scope": "everything"}, {"authors": []}, {"license": ""}, {"environment": {}}, {"version": 1}]
)
def test_malformed_metadata_is_refused(over):
    with pytest.raises(ExtRefused) as caught:
        rel.build_release(meta(**over), s17_report())
    assert caught.value.code == "RELEASE_META"
    with pytest.raises(ExtRefused):
        rel.build_release(None, s17_report())


def test_case_level_data_is_refused_by_default_and_needs_a_persons_consent_when_the_owner_allows_it():
    report = s17_report()
    with pytest.raises(ExtRefused) as caught:
        rel.build_release(meta(data_scope="case_level"), report)
    assert caught.value.code == "RELEASE_CASE_DATA"
    allowed = Settings(s17_deposit_scope="consented_case_data")
    for bad in (None, consent(report, actor_type="service"), consent(report, scope="x"), consent(report, report_content_digest="sha256:" + "1" * 64)):
        with pytest.raises(ExtRefused) as refused:
            rel.build_release(meta(data_scope="case_level"), report, settings=allowed, consent=bad)
        assert refused.value.code == "RELEASE_CONSENT_INVALID"
    pkg = rel.build_release(meta(data_scope="case_level"), report, settings=allowed, consent=consent(report))
    assert pkg.data_scope == "case_level" and {r["label"] for r in pkg.default_assumed} == {"DEFAULT_ASSUMED", "CHOSEN"}


def test_the_deposit_guard_finds_each_class_and_never_repeats_the_text():
    pieces = {
        "personal_identifier": "reach me at " + "name" + "@" + "example" + ".invalid",
        "proxy_host": "https://library." + "idm." + "oclc" + ".org/login",
        "credential_shape": "ghp" + "_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4",
        "session_id": "session_id" + "=" + "a1b2c3d4e5f6a7b8c9d0",
        "workspace_path": "see /" + "home" + "/someone/project",
    }
    for label, text in pieces.items():
        found = rel.scan_text("f.txt", text)
        assert label in {f["class"] for f in found} and text not in json.dumps(found)
    assert rel.scan_text("f.txt", "plain text with a version 2026-12-25 and 3.14") == []
    assert rel.scan_text("HASHES.sha256", "a" * 64 + "  NOTICE.txt") == []
    assert rel.scan_text("ro-crate-metadata.json", '{"@context":"https://w3id.org/ro/crate/1.3/context","@graph":[]}') == []


def test_a_package_that_would_hold_an_identifier_is_not_built():
    with pytest.raises(ExtRefused) as caught:
        rel.build_release(meta(description="write to " + "name" + "@" + "example" + ".invalid"), s17_report())
    assert caught.value.code == "RELEASE_IDENTIFIER" and "invalid" not in str(caught.value)


def test_the_local_check_catches_a_changed_a_missing_and_an_unlisted_file():
    pkg = rel.build_release(meta(), s17_report())
    changed = replace(pkg, files={**pkg.files, "NOTICE.txt": b"changed\n"})
    assert rel.check_package(changed) == ["HASH_MISMATCH"]
    missing = replace(pkg, files={k: v for k, v in pkg.files.items() if k != "NOTICE.txt"})
    assert {"CRATE_PART_MISSING", "HASH_MISMATCH"} <= set(rel.check_package(missing))
    extra = replace(pkg, files={**pkg.files, "EXTRA.txt": b"x"})
    assert rel.check_package(extra) == ["HASH_UNLISTED"]
    assert rel.check_package(replace(pkg, files={"x": b"y"})) == ["CRATE_UNREADABLE"]
    assert "CRATE_CONFORMSTO" in rel.check_package(replace(pkg, crate_version="1.2"))


def test_files_are_written_only_into_an_empty_folder(tmp_path):
    pkg = rel.build_release(meta(), s17_report())
    target = tmp_path / "release"
    assert rel.write_package(pkg, target) == sorted(pkg.files)
    assert {p.name for p in target.iterdir()} == set(pkg.files)
    with pytest.raises(ExtRefused) as caught:
        rel.write_package(pkg, target)
    assert caught.value.code == "RELEASE_DEST"
    (tmp_path / "file").write_text("x")
    with pytest.raises(ExtRefused):
        rel.write_package(pkg, tmp_path / "file")
