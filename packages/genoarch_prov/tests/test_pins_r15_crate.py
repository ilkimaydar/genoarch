"""R15 pins for the fields of a run record that the crate export reads with a default (IMP102): what the exporter writes when a record omits them.

The README of this package says what the export holds, not what it writes for a field that the record does not carry; these tests pin the current
behaviour and nothing stated by a source. A change of one of these values is a change of exported bytes for such records. Every record here is the
SYNTHETIC worked-example record with one field removed or changed (invented ids and dates, no real data, no network).
"""
import pytest
from genoarch_prov import build_run_crate, build_sidecar, execution_manifest, local_inputs_manifest
from genoarch_prov.crate import PLATFORM_ID
from prov_helpers import example_record


def stage_of(record, name):
    return next(s for s in record["stage_runs"] if s["stage"] == name)


def pin_of(record, resource):
    return next(p for p in record["resource_pins"] if p["resource"] == resource)


def entity(crate, entity_id):
    return next(e for e in crate["@graph"] if e["@id"] == entity_id)


# ---- engine, ledger, environment ---------------------------------------------------------------------------------------------------------------
def test_a_record_with_no_engine_names_the_udp_platform_of_unknown_version():
    """The platform entity is named after the engine of the record; with no engine it is "UDP platform" of version "unknown", and the sidecar carries an
    empty engine. Pins the current value; no source states it. The old suite always had an engine in the record (changing either word stayed green)."""
    record = example_record()
    del record["engine"]
    crate, sidecar = build_run_crate(record)
    platform = entity(crate, PLATFORM_ID)
    assert (platform["name"], platform["softwareVersion"]) == ("UDP platform", "unknown")
    assert sidecar["run"]["engine"] == {}


def test_a_record_with_no_ledger_environment_or_pin_mode_counts_exports_them_empty():
    """Without a ledger the sidecar ledger holds three empty figures (ceiling, spent, refunded), and without an environment or as-of mode counts the
    sidecar holds empty mappings. Pins the current value; no source states it. The old suite always had all three in the record."""
    record = example_record()
    for key in ("ledger", "environment", "asof_mode_counts"):
        del record[key]
    sidecar = build_sidecar(record)
    assert sidecar["ledger"] == {"ceiling": None, "spent": None, "refunded": None}
    assert sidecar["run"]["environment"] == {}
    assert sidecar["execution_manifest"]["asof"]["pin_modes"] == {}


def test_a_request_without_case_input_hashes_gives_an_empty_local_manifest():
    """The local-only input manifest lists the case input hashes of the request; a request that has none gives an empty mapping. Pins the current value;
    no source states it. The old suite always had one case input hash in the request."""
    record = example_record()
    del record["request"]["case_input_hashes"]
    assert local_inputs_manifest(record)["case_input_hashes"] == {}


# ---- stages ------------------------------------------------------------------------------------------------------------------------------------
def test_a_stage_without_a_container_is_listed_as_not_applicable_in_the_manifest():
    """The execution manifest names the container of each stage; a stage whose record has no container (missing or empty) reads "not_applicable". Pins
    the current value; no source states it. In the old suite every stage of the record had a container digest."""
    record = example_record()
    stage_of(record, "toy_live_fetch")["container"] = None
    del stage_of(record, "toy_gpu_predict")["container"]
    containers = execution_manifest(record)["containers"]
    assert containers["toy_live_fetch"] == "not_applicable" and containers["toy_gpu_predict"] == "not_applicable"
    assert containers["toy_permutation_null"].startswith("sha256:")


@pytest.mark.parametrize("credits,expected", [
    ("no credits entry", {"reserved": 0, "settled": 0}),
    ({}, {"reserved": 0, "settled": 0}),
    ({"reserved": 3}, {"reserved": 3, "settled": 0}),
    ({"settled": 2}, {"reserved": 0, "settled": 2}),
])
def test_an_absent_stage_reports_zero_for_a_credit_figure_that_its_record_does_not_hold(credits, expected):
    """An absent stage (denied here) always lists two credit figures, reserved and settled, and a figure that the record lacks is 0 (the parameter names
    the case). Pins the current value; no source states it. In the old suite every absent stage held both figures."""
    record = example_record()
    stage = stage_of(record, "toy_gpu_predict")
    if credits == "no credits entry":
        del stage["credits"]
    else:
        stage["credits"] = credits
    absent = {a["stage"]: a for a in build_sidecar(record)["absent"]}
    assert absent["toy_gpu_predict"]["credits"] == expected


def test_an_executed_stage_whose_record_holds_no_credits_exports_an_empty_credit_entry():
    """An executed stage is exported with the credits mapping of its record as it is, so a record with none gives an empty mapping (an absent stage, by
    contrast, gets two zeros: the difference is pinned as it stands, not decided). Pins the current value; no source states it."""
    record = example_record()
    del stage_of(record, "toy_live_fetch")["credits"]
    _, sidecar = build_run_crate(record)
    entry = next(s for s in sidecar["stages"] if s["stage"] == "toy_live_fetch")
    assert entry["credits"] == {}


# ---- pins --------------------------------------------------------------------------------------------------------------------------------------
def test_a_pin_without_a_version_label_is_named_by_its_resource_alone_and_carries_no_version():
    """A pin entity is named "<resource> <pin label>" without trailing space, and has a version only when the pin has a label. Pins the current value;
    no source states it. In the old suite every pin had a label."""
    record = example_record()
    pin = pin_of(record, "synthetic_release_db")
    del pin["pin"]
    crate, _ = build_run_crate(record)
    dataset = entity(crate, pin["url"])
    assert dataset["name"] == "synthetic_release_db" and "version" not in dataset


def test_a_pin_that_does_not_say_whether_its_artifact_was_kept_is_exported_as_not_kept():
    """The pin property artifact_retained is false when the record does not say. Pins the current value; no source states it. In the old suite every
    pin said true."""
    record = example_record()
    pin = pin_of(record, "synthetic_release_db")
    del pin["artifact_retained"]
    crate, _ = build_run_crate(record)
    properties = {p["name"]: p["value"] for p in entity(crate, pin["url"])["additionalProperty"]}
    assert properties["artifact_retained"] is False


# ---- dates -------------------------------------------------------------------------------------------------------------------------------------
def test_the_root_is_dated_by_the_day_the_run_finished_and_not_the_day_it_started():
    """datePublished of the root is the date part of finished_at. Pins the current value; no source states it. In the old suite the run started and
    finished on the same day, so the date of started_at would have passed too."""
    record = example_record()
    record["started_at"] = "2026-12-22T23:59:59.000Z"
    crate, _ = build_run_crate(record)
    assert record["finished_at"].startswith("2026-12-23") and entity(crate, "./")["datePublished"] == "2026-12-23"


def test_a_run_record_with_no_finish_time_is_dated_by_its_start():
    """With no finished_at the root falls back to the date part of started_at (and with neither it is refused: the old suite holds that). Pins the
    current value; no source states it."""
    record = example_record()
    record["started_at"] = "2026-12-22T23:59:59.000Z"
    record["finished_at"] = None
    crate, _ = build_run_crate(record)
    assert entity(crate, "./")["datePublished"] == "2026-12-22"
