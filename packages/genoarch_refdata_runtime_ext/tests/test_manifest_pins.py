"""T-12 (manifest checklist as code), T-13 (RO-Crate contract with genoarch_prov), T-14 (replay readiness, pin diff, coverage), T-16 (stage adapters)."""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json

import pytest
from genoarch_refdata_runtime_ext import (
    ASOF_FIELD_BY_STAGE,
    CHECKLIST,
    AsOfRequest,
    MemoryHoldings,
    Settings,
    UnknownFlag,
    adapt_flag,
    apply_completeness_gate,
    check_manifest,
    completeness_gate,
    export_view,
    manifest_digest,
    pin_diff,
    privacy_issues,
    replay_mode_for,
    replay_readiness,
    resolve,
    stage_asof_field,
    stage_flags_to_mode,
    to_dag_resource_pin,
    to_pin_ref,
)
from genoarch_refdata_runtime_ext.pins import (
    ARCHIVE_BY_US,
    EXACT_REPLAY,
    NOT_REPLAYABLE,
    ROW_DATE_FILTER,
    CacheHoldings,
    compare_output_hashes,
    coverage_classes,
)
from genoarch_refdata_runtime_ext.worked_example import example_manifest

from ._helpers import EXAMPLES, decided_registry, digest, registry_of, resource_dict


def _case():
    data = json.loads((EXAMPLES / "worked_example_input.synthetic.json").read_text(encoding="utf-8"))
    registry = decided_registry()
    request_data = dict(data["asof_request"])
    today = request_data.pop("today")
    resolution = resolve(registry, AsOfRequest.from_dict({"run_id": data["run"]["run_id"], **request_data}), today=today)
    return data, registry, resolution


def _manifest():
    data, registry, resolution = _case()
    return example_manifest(data, resolution, registry, Settings())


def test_the_checklist_has_fourteen_items_and_the_example_is_complete():
    assert len(CHECKLIST) == 14
    manifest = _manifest()
    assert check_manifest(manifest) == []
    assert completeness_gate(manifest).complete is True


@pytest.mark.parametrize("item", list(CHECKLIST))
def test_removing_each_checklist_item_downgrades_the_run(item):
    """Each of the 14 items, removed in turn (its first path emptied), gives PARTIAL with the flag MANIFEST_INCOMPLETE and names the item."""
    manifest = _manifest()
    first = CHECKLIST[item][0].rstrip("?").split(".")
    node = manifest
    for part in first[:-1]:
        node = node[part.rstrip("[]")]
        if isinstance(node, list):
            node = node[0]
    leaf = first[-1].rstrip("[]")
    if isinstance(node, list):
        node = node[0]
    del node[leaf]
    result = completeness_gate(manifest)
    assert item in result.missing
    assert (result.complete, result.run_status, result.flag) == (False, "PARTIAL", "MANIFEST_INCOMPLETE")


def test_gate_keeps_other_statuses_and_does_not_touch_the_record():
    manifest = _manifest()
    del manifest["prompts"]
    record = {"status": "COMPLETE", "run_id": "r"}
    out, result = apply_completeness_gate(record, manifest)
    assert record["status"] == "COMPLETE" and out["status"] == "PARTIAL" and out["manifest_missing"] == ["M08 prompts"]
    assert completeness_gate(manifest, "FAILED").run_status == "FAILED"


def test_input_hashes_stay_local():
    manifest = _manifest()
    assert "inputs" in manifest and "inputs" not in export_view(manifest)
    assert manifest_digest(manifest) == manifest_digest({**manifest, "inputs": []})  # the digest is of the exported view


def test_privacy_scan_flags_variant_keys_and_forbidden_fields():
    manifest = _manifest()
    assert privacy_issues(manifest) == []
    manifest["config"]["note"] = "1-12345-A-T"
    manifest["variants"] = ["x"]
    assert {i.code for i in privacy_issues(manifest)} == {"MANIFEST_VARIANT_COORDINATE", "MANIFEST_FORBIDDEN_FIELD"}


def test_calibration_gap_is_asof_minus_fit_date_and_max_is_recorded():
    manifest = _manifest()
    assert manifest["config"]["calibration_artefacts"][0]["calibration_gap_days"] == 183 == manifest["config"]["calibration_gap_days"]


def test_run_taint_follows_the_pins_used():
    assert _manifest()["licence"]["run_taint"] == "C"  # the seed holds class U pins (fail closed)


def test_contract_with_genoarch_prov_run_crate():
    """T-13 (built in genoarch_prov): my pins go through the dag resource pin into a run record that genoarch_prov turns into a valid crate."""
    from genoarch_dag.worked_example import run_example
    from genoarch_prov import build_run_crate, validate_run_crate

    _, _, resolution = _case()
    result = run_example()
    record = copy.deepcopy(result.record_dict)
    record["resource_pins"] = [to_dag_resource_pin(p, retrieved="2026-12-25", artifact_retained=False).to_dict() for p in resolution.pins]
    crate, sidecar = build_run_crate(record)
    assert validate_run_crate(crate) == []
    assert isinstance(sidecar, dict)
    text = json.dumps(crate)
    assert "contentUrl" not in text


def test_pin_ref_adapter_gives_the_schema_shape():
    _, _, resolution = _case()
    ref = to_pin_ref(resolution.pins[0], 1)
    assert ref.resource_id == resolution.pins[0].resource_id and ref.sha256 == resolution.pins[0].sha256


# ---------------------------------------------------------------- T-14


def _pins(*items):
    registry = registry_of(*items)
    resolution = resolve(
        registry,
        AsOfRequest.from_dict(
            {"run_id": "r", "knowledge_asof": "2024-06-01", "rule": "on_or_before", "resources": [{"resource_id": i["resource_id"]} for i in items]}
        ),
    )
    return registry, resolution.pins


def test_replay_readiness_states_and_the_spec_message():
    registry, pins = _pins(
        resource_dict("r.held"),
        resource_dict("r.fetch"),
        resource_dict("r.bad"),
        resource_dict("r.gone", retirement={"state": "unreachable", "bytes_available": False}),
    )
    holdings = MemoryHoldings()
    held = dataclasses.replace(pins[0], sha256=holdings.put(b"synthetic bytes"))
    holdings.put_as(pins[2].sha256, b"different bytes")
    result = replay_readiness([held, pins[1], pins[2], pins[3]], registry, holdings)
    assert {p.resource_id: p.state for p in result.pins} == {"r.held": "held", "r.fetch": "fetch_needed", "r.bad": "hash_mismatch", "r.gone": "lost"}
    assert result.replay == "replay_impossible" and result.fetch_needed == ("r.fetch",)
    lost = next(p for p in result.pins if p.state == "lost")
    assert "no longer available from its publisher" in lost.message and "approximate" in lost.message
    bad = next(p for p in result.pins if p.state == "hash_mismatch")
    assert bad.got_sha256 == digest("different bytes") and bad.got_sha256 != bad.sha256


def test_replay_possible_when_everything_is_held_or_fetchable():
    registry, pins = _pins(resource_dict("r.one"), resource_dict("r.two"))
    assert replay_readiness(pins, registry, MemoryHoldings()).replay == "possible"


def test_cache_holdings_over_the_real_content_cache(tmp_path):
    """`CacheHoldings` over `genoarch_resources.CacheClient` (offline): a held object is read back, and an absent digest is not held."""
    from genoarch_resources.cache import CacheClient

    cache = CacheClient(tmp_path / "cache", offline=True)
    digest = cache.put_bytes(b"synthetic held bytes")
    holdings = CacheHoldings(cache)
    assert holdings.has(digest) and holdings.read(digest) == b"synthetic held bytes"
    assert holdings.has(hashlib.sha256(b"other bytes").hexdigest()) is False
    registry, pins = _pins(resource_dict("r.one"))
    held = dataclasses.replace(pins[0], sha256=digest)
    ready = replay_readiness([held, pins[0]], registry, holdings)
    assert [p.state for p in ready.pins] == ["held", "fetch_needed"] and ready.replay == "possible"


def test_compare_output_hashes_names_every_difference():
    assert compare_output_hashes({"a": "1", "b": "2", "c": "3"}, {"a": "1", "b": "9", "d": "4"}) == {
        "match": ["a"],
        "mismatch": ["b"],
        "missing": ["c"],
        "extra": ["d"],
    }


def test_pin_diff_finds_in_place_replacement_and_status_change():
    registry, pins = _pins(resource_dict("r.one"), resource_dict("r.two"), resource_dict("r.three"))
    before = [p.to_dict() for p in pins]
    after = copy.deepcopy(before)
    after[0]["sha256"] = digest("replacement")
    after[1]["release_id"] = "v2"
    after[2]["status"] = "approximate"
    after.append({**before[0], "resource_id": "r.four"})
    diff = pin_diff(before, after)
    kinds = {c["resource_id"]: c["kinds"] for c in diff["changed"]}
    assert kinds == {"r.one": ["bytes_changed_same_release"], "r.two": ["release_changed"], "r.three": ["status_changed"]}
    assert diff["in_place_replacements"] == ["r.one"] and diff["added"] == ["r.four"] and diff["unchanged"] == 0
    assert diff["report_digest"] == pin_diff(before, after)["report_digest"]


def test_coverage_classes_sum_to_the_pins():
    registry, pins = _pins(
        resource_dict("r.exact"),
        resource_dict("r.snap", history="snapshot_from_now", releases=(("s1", "2024-01-01"),), quality="observed"),
        resource_dict("r.row", history="row_dated", releases=(("v1", "2025-01-01"),), row_date_admitted=True),
        resource_dict("r.gone", retirement={"state": "unreachable", "bytes_available": False}),
    )
    out = coverage_classes(pins, registry)
    assert sum(out["counts"].values()) == out["total"] == len(pins)
    by = {r["resource_id"]: r["class"] for r in out["rows"]}
    assert (
        by["r.exact"] == EXACT_REPLAY
        and by["r.snap"] == ARCHIVE_BY_US
        and by["r.gone"] == NOT_REPLAYABLE
        and by["r.row"] == ROW_DATE_FILTER
    )


# ---------------------------------------------------------------- T-16


def test_every_stage_field_is_named_in_the_adapter_table_and_one_date_is_passed():
    assert ASOF_FIELD_BY_STAGE
    for stage in ASOF_FIELD_BY_STAGE:
        field = stage_asof_field(stage, "2024-06-01")
        assert list(field) == [ASOF_FIELD_BY_STAGE[stage]]
        assert field[ASOF_FIELD_BY_STAGE[stage]] in ("2024-06-01", 2024)  # S19 takes a year, every other stage takes the date
    with pytest.raises(KeyError):
        stage_asof_field("no_such_stage", "2024-06-01")


def test_stage_flags_map_to_the_worst_mode():
    assert adapt_flag("S10", False, asof_is_past=True).mode == "approximate"
    assert adapt_flag("S10", True, asof_is_past=True).mode == "exact"
    assert adapt_flag("S09", "not_reproducible", asof_is_past=True).mode == "refused"
    assert stage_flags_to_mode({"S10": False, "S09": "not_reproducible"}, asof_is_past=True) == "refused"
    assert stage_flags_to_mode({"S10": True}, asof_is_past=True) == "exact"
    with pytest.raises(UnknownFlag):
        adapt_flag("S10", "banana", asof_is_past=True)


def test_replay_mode_for_a_resource_follows_its_history():
    registry = registry_of(resource_dict("r.exact"), resource_dict("r.none", history="none", releases=(("n1", None),)))
    assert replay_mode_for(registry, "r.exact") != replay_mode_for(registry, "r.none")
