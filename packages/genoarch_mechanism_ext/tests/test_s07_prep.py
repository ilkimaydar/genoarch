"""S07 task 2: the local prep step (results mode only): strip to the schema, refuse raw data, fingerprint, pre-register."""

from __future__ import annotations

import copy

import pytest
from genoarch_mechanism_ext import ASSUMED, PrepRefused, prepare, verify_preregistration
from genoarch_mechanism_ext.s07_prep import RAW_KEY, candidate_list_digest, pipeline_fingerprint, raw_data_paths, strip_to_schema
from genoarch_omics import BundleInvalid
from helpers import case


def local():
    return copy.deepcopy(case()["s07"]["local"])


def test_prepare_returns_a_valid_bundle_and_a_manifest():
    result = prepare(local())
    assert result.manifest["mode"] == "results" and result.bundle["case_id"] == "SYN-EXT-01"
    assert result.manifest["k_tests"] == sum(len(lane["rows"]) for lane in result.bundle["lanes"])
    assert "synthetic_notice" not in result.bundle and result.manifest["synthetic_notice"] == "SYNTHETIC, not a real person"


def test_unknown_fields_are_stripped_and_listed_by_path():
    result = prepare(local())
    assert result.manifest["stripped_paths"] == ["$.lab_note", "$.lanes[0].rows[0].sample_label", "$.synthetic_notice"]
    assert "lab_note" not in result.bundle


def test_pipeline_params_become_a_digest_and_are_not_carried():
    result = prepare(local())
    pipeline = result.bundle["lanes"][0]["pipeline"]
    assert set(pipeline) == {"tool", "version", "params_sha256"} and len(pipeline["params_sha256"]) == 64
    assert pipeline["params_sha256"] == pipeline_fingerprint("x", "1", {"max_iter": 20, "seed": 1})["params_sha256"]


@pytest.mark.parametrize("key", ["bam_path", "fastq", "reads", "read_ids", "vcf", "bcf", "genotype", "genotypes", "gt", "counts_matrix", "raw_counts", "cram"])
def test_a_raw_data_key_anywhere_is_refused_with_its_path_only(key):
    record = local()
    record["lanes"][0]["rows"][0][key] = "SENTINEL-VALUE-123"
    with pytest.raises(BundleInvalid) as err:
        prepare(record)
    assert "SENTINEL-VALUE-123" not in str(err.value) and key in str(err.value)


@pytest.mark.parametrize("key", ["reading", "gtex", "target", "fq2", "candidate_id", "p", "effect", "depth", "alt", "mu", "phi"])
def test_ordinary_keys_are_not_mistaken_for_raw_data(key):
    assert RAW_KEY.search(key) is None


@pytest.mark.parametrize("variant", ["chr3:g.5G>A", "3-0-A-G", "not-a-key", "3-100-A", "3-100-A-GX", "1-1-A-G ", ""])
def test_a_variant_must_be_a_variant_key(variant):
    record = local()
    record["candidates"][0]["variant"] = variant
    with pytest.raises(BundleInvalid) as err:
        prepare(record)
    assert variant not in str(err.value) or variant == ""


def test_a_missing_required_field_is_refused_by_place():
    record = local()
    del record["case_id"]
    with pytest.raises(BundleInvalid):
        prepare(record)


def test_a_case_id_that_looks_like_an_identifier_is_refused():
    record = local()
    record["case_id"] = "name" + chr(64) + "example.org"
    with pytest.raises(BundleInvalid):
        prepare(record)


def test_the_digest_depends_on_the_candidates_alone():
    a = prepare(local())
    record = local()
    record["lanes"][0]["rows"][0]["p"] = 0.9  # a result changes, the candidate list does not
    b = prepare(record)
    assert a.manifest["candidate_list_digest"] == b.manifest["candidate_list_digest"]
    record["candidates"][0]["prior"] = 0.4
    assert prepare(record).manifest["candidate_list_digest"] != a.manifest["candidate_list_digest"]


def test_the_digest_does_not_depend_on_the_order_of_the_candidates():
    clean = prepare(local()).bundle["candidates"]
    assert candidate_list_digest(clean) == candidate_list_digest(list(reversed(clean)))


def test_preregistration_matches_and_detects_changes():
    result = prepare(local())
    assert verify_preregistration(result.manifest, result.bundle) == []
    changed = copy.deepcopy(result.bundle)
    changed["candidates"][0]["prior"] = 0.01
    assert any("candidate list" in p for p in verify_preregistration(result.manifest, changed))
    extra = copy.deepcopy(result.bundle)
    extra["lanes"][0]["rows"].append(dict(extra["lanes"][0]["rows"][0]))
    assert any("number of tests" in p for p in verify_preregistration(result.manifest, extra))


def test_the_manifest_says_the_container_is_not_built():
    assert prepare(local()).manifest["container_image"].startswith("NOT BUILT")


def test_option_b_of_od054_and_od028_are_not_built():
    for decision in ("OD-054", "OD-028"):
        with pytest.raises(PrepRefused):
            prepare(local(), ASSUMED.with_option(decision, "B"))


def test_option_c_of_od028_drops_the_protein_lane():
    record = case()["s07"]["local"]
    record = copy.deepcopy(record)
    record["lanes"].append(
        {
            "lane": "protein",
            "pipeline": {"tool": "t", "version": "1", "params_sha256": "SYNTHETIC"},
            "reference": record["lanes"][0]["reference"],
            "qc": {},
            "rows": [],
        }
    )
    assert prepare(record, ASSUMED.with_option("OD-028", "C")).manifest["lanes_dropped_by_decision"] == ["protein"]


def test_raw_data_paths_walks_nested_lists_and_dicts():
    assert raw_data_paths({"a": [{"bam": 1}], "b": {"read_names": []}, "c": 3}) == ["$.a[0].bam", "$.b.read_names"]


def test_strip_to_schema_is_idempotent():
    once, _ = strip_to_schema(prepare(local()).bundle)
    twice, stripped = strip_to_schema(once)
    assert once == twice and stripped == []
