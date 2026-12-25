"""T-01: the contract validators. Every registry, request, resolution and lift code has a failing input (the meta-test at the end counts them)."""

from __future__ import annotations

import copy

import pytest
from genoarch_refdata_runtime_ext import Registry, RegistryInvalid, validate_lift_report, validate_registry, validate_request, validate_resolution
from genoarch_refdata_runtime_ext.models import ISSUE_CODES, LIFT_CODES, REQUEST_CODES, RESOLUTION_CODES

from ._helpers import load_json, seed_dict


def _first(data):
    return data["resources"][0]


def _multi_release(data):
    return next(r for r in data["resources"] if len(r["releases"]) >= 2)


def _with_readings(data):
    return next(r for r in data["resources"] if r["licence"].get("reported") and "decision" not in r["licence"])


def _set(path_fn, key, value):
    def mutate(data):
        path_fn(data)[key] = value

    return mutate


def _rel(data, key, value):
    _multi_release(data)["releases"][0][key] = value


def _drop_rel(data, key):
    del _first(data)["releases"][0][key]


def _dup_rel(data):
    res = _multi_release(data)
    res["releases"][1]["release_id"] = res["releases"][0]["release_id"]


def _not_derived(data):
    lic = _with_readings(data)["licence"]
    lic["class"] = "A" if lic["class"] != "A" else "C"


def _bad_reading(data):
    _with_readings(data)["licence"]["reported"].append({"source": "synthetic", "class": "Q"})


def _history_none(data):
    _first(data)["history"] = "none"


REGISTRY_MUTATIONS = {
    "REG_NOT_OBJECT": lambda d: d.update(resources="nope"),
    "REG_NOTICE_MISSING": lambda d: d.pop("synthetic_notice"),
    "RES_ID_INVALID": _set(_first, "resource_id", "has space"),
    "RES_ID_DUPLICATE": lambda d: d["resources"][1].update(resource_id=d["resources"][0]["resource_id"]),
    "RES_KIND_INVALID": _set(_first, "kind", "nonsense"),
    "RES_HISTORY_INVALID": _set(_first, "history", "nonsense"),
    "RES_UNKNOWN_KEY": _set(_first, "bogus", 1),
    "RES_HISTORY_NONE_HAS_DATES": _history_none,
    "REL_FIELD_MISSING": lambda d: _drop_rel(d, "sha256"),
    "REL_ID_DUPLICATE": _dup_rel,
    "REL_DATE_INVALID": lambda d: _rel(d, "released_at", "2024-13-45"),
    "REL_DATE_QUALITY_INVALID": lambda d: _rel(d, "date_quality", "weird"),
    "REL_DATE_QUALITY_MISMATCH": lambda d: _rel(d, "released_at", None),
    "REL_SHA_INVALID": lambda d: _rel(d, "sha256", "abc"),
    "REL_URL_INVALID": lambda d: _rel(d, "source_url", "https://example.invalid/x?signed=1"),
    "REL_CLASS_INVALID": lambda d: _rel(d, "licence_class", "Z"),
    "REL_UNKNOWN_KEY": lambda d: _rel(d, "bogus", 1),
    "LIC_CLASS_INVALID": lambda d: _first(d).update(licence="A"),
    "LIC_CLASS_NOT_DERIVED": _not_derived,
    "LIC_READING_INVALID": _bad_reading,
    "LIC_UNKNOWN_KEY": lambda d: _first(d)["licence"].update(bogus=1),
    "RET_STATE_INVALID": lambda d: _first(d).update(retirement={"state": "bogus"}),
    "RET_BYTES_NOT_BOOL": lambda d: _first(d).update(retirement={"state": "live", "bytes_available": "yes"}),
}


def _request():
    return {"run_id": "r", "knowledge_asof": "2024-06-01", "rule": "on_or_before", "resources": [{"resource_id": "a"}, {"resource_id": "b", "required": False}]}


REQUEST_MUTATIONS = {
    "REQ_NOT_OBJECT": lambda d: [],
    "REQ_RUN_ID": lambda d: {**d, "run_id": " "},
    "REQ_DATE_INVALID": lambda d: {**d, "knowledge_asof": "2024-02-30"},
    "REQ_RULE_INVALID": lambda d: {**d, "rule": "sometimes"},
    "REQ_NO_RESOURCES": lambda d: {**d, "resources": []},
    "REQ_RESOURCE_INVALID": lambda d: {**d, "resources": [{}]},
    "REQ_DUPLICATE_RESOURCE": lambda d: {**d, "resources": [{"resource_id": "a"}, {"resource_id": "a"}]},
    "REQ_UNKNOWN_KEY": lambda d: {**d, "bogus": 1},
    "REQ_FLAG_NOT_BOOL": lambda d: {**d, "resources": [{"resource_id": "a", "required": "yes"}]},
}


def _pin(resolution, **changes):
    resolution["pins"][0].update(changes)


RESOLUTION_MUTATIONS = {
    "RESOLUTION_NOT_OBJECT": lambda d: [],
    "RESOLUTION_MODE_INVALID": lambda d: {**d, "mode": "maybe"},
    "RESOLUTION_REPLAY_INVALID": lambda d: {**d, "replay": "maybe"},
    "RESOLUTION_PIN_INVALID": lambda d: (_pin(d, status="odd"), d)[1],
    "RESOLUTION_EXACT_POSTDATES": lambda d: (_pin(d, status="exact", snapshot_gap_days=-3), d)[1],
    "RESOLUTION_MODE_MISMATCH": lambda d: {**d, "mode": "exact"},
    "RESOLUTION_GAP_MISMATCH": lambda d: (_pin(d, snapshot_gap_days=d["pins"][0]["snapshot_gap_days"] + 1), d)[1],
    "RESOLUTION_MIRROR_CLASS": lambda d: (_pin(d, licence_class="C", mirror_allowed=True), d)[1],
    "RESOLUTION_REFUSED_WITHOUT_ABSTENTION": lambda d: {**d, "mode": "refused", "abstention": None},
}

LIFT_MUTATIONS = {
    "LIFT_NOT_OBJECT": lambda d: [],
    "LIFT_ROUTE_INVALID": lambda d: {**d, "route": "teleport"},
    "LIFT_SAME_BUILD": lambda d: {**d, "dst_build": d["src_build"]},
    "LIFT_OUTCOME_INVALID": lambda d: {**d, "outcome": {"mapped": 1}},
    "LIFT_CONSERVATION": lambda d: {**d, "n_in": d["n_in"] + 1},
    "LIFT_FAILURE_RATE": lambda d: {**d, "failure_rate": 0.5},
    "LIFT_ABSTAIN_FLAG": lambda d: {**d, "abstain": not d["abstain"]},
    "LIFT_ORACLE_INVALID": lambda d: {**d, "oracle": {"n": 1, "agree": 2}},
    "LIFT_STRAND_INVALID": lambda d: {**d, "strand_flipped": d["n_in"] + 1},
}


def test_seed_registry_is_clean_and_round_trips():
    data = seed_dict()
    assert validate_registry(data, require_notice=True) == []
    registry = Registry.from_dict(data, require_notice=True)
    assert len(registry.resources) == 17
    assert registry.to_dict() == data


def test_fixture_resolution_and_lift_report_are_clean():
    assert validate_resolution(load_json("asof_resolution.synthetic.json")) == []
    assert validate_lift_report(load_json("liftover_report.synthetic.json")) == []


@pytest.mark.parametrize("code", sorted(REGISTRY_MUTATIONS))
def test_registry_code_has_a_failing_input(code):
    data = seed_dict()
    REGISTRY_MUTATIONS[code](data)
    found = {issue.code for issue in validate_registry(data, require_notice=True)}
    assert code in found
    if code != "REG_NOT_OBJECT":
        with pytest.raises(RegistryInvalid):
            Registry.from_dict(data, require_notice=True)


@pytest.mark.parametrize("code", sorted(REQUEST_MUTATIONS))
def test_request_code_has_a_failing_input(code):
    assert validate_request(_request()) == []
    found = {issue.code for issue in validate_request(REQUEST_MUTATIONS[code](_request()))}
    assert code in found


@pytest.mark.parametrize("code", sorted(RESOLUTION_MUTATIONS))
def test_resolution_code_has_a_failing_input(code):
    base = load_json("asof_resolution.synthetic.json")
    changed = RESOLUTION_MUTATIONS[code](copy.deepcopy(base))
    assert code in {issue.code for issue in validate_resolution(changed)}


@pytest.mark.parametrize("code", sorted(LIFT_MUTATIONS))
def test_lift_code_has_a_failing_input(code):
    base = load_json("liftover_report.synthetic.json")
    assert code in {issue.code for issue in validate_lift_report(LIFT_MUTATIONS[code](copy.deepcopy(base)))}


def test_every_code_has_a_negative_case():
    """The meta-test: a new code without a failing input fails here."""
    assert set(ISSUE_CODES) == set(REGISTRY_MUTATIONS)
    assert set(REQUEST_CODES) == set(REQUEST_MUTATIONS)
    assert set(RESOLUTION_CODES) == set(RESOLUTION_MUTATIONS)
    assert set(LIFT_CODES) == set(LIFT_MUTATIONS)


def test_credentialed_or_signed_urls_are_refused():
    data = seed_dict()
    data["resources"][0]["releases"][0]["source_url"] = (
        "https://" + "name" + ":" + "word" + chr(64) + "example.invalid/x"
    )  # built from pieces: no credential-shaped literal
    assert "REL_URL_INVALID" in {i.code for i in validate_registry(data)}
