"""T-03 (licence rule, DEFAULT_ASSUMED D-SF5-2 c and D-SF5-3 a) and T-04 (as-of resolver, AT2 truth table)."""

from __future__ import annotations

import dataclasses

import pytest
from genoarch_refdata_runtime_ext import (
    AsOfDateRequired,
    AsOfRequest,
    DecisionIncomplete,
    LicenceRefused,
    Reading,
    Settings,
    check_resources,
    evaluate,
    licence_gated,
    reconcile,
    record_decision,
    resolve,
    validate_resolution,
)
from genoarch_refdata_runtime_ext.licence import effective_class, mirror_ok, run_taint
from genoarch_refdata_runtime_ext.models import Pin

from ._helpers import decided_registry, load_json, registry_of, request_of, resource_dict, seed_registry

RECONCILE_TABLE = [
    ([], "U"),
    (["A"], "A"),
    (["A", "B"], "B"),
    (["B", "B"], "B"),
    (["A", "C"], "U"),
    (["C", "C"], "C"),
    (["D"], "D"),
    (["D", "D"], "D"),
    (["?"], "U"),
    (["?", "D"], "D"),
    (["?", "A"], "U"),
    (["A", "D"], "U"),
    (["B", "C"], "U"),
    (["?", "?"], "U"),
]


@pytest.mark.parametrize("classes,expected", RECONCILE_TABLE)
def test_reconcile_table(classes, expected):
    assert reconcile([{"class": c} for c in classes]) == expected
    assert reconcile([Reading("s", c, "r") for c in classes]) == expected
    assert reconcile([{"class": c} for c in reversed(classes)]) == expected  # order does not matter


def test_unresolved_class_fails_closed():
    registry = registry_of(resource_dict("synthetic.unread", classes=("A", "D")))
    entry = registry.get("synthetic.unread")
    gate = evaluate(entry)
    assert (gate.licence_class, gate.route_open, gate.hash_only, gate.mirror, gate.export, gate.taint) == ("U", False, True, False, "id_hash_url", "C")
    assert gate.code == "LICENCE_ROUTE_CLOSED" and gate.reason == "class_unresolved"
    assert run_taint([gate]) == "C"


def test_class_a_and_b_persist_and_mirror_and_class_c_does_not():
    registry = registry_of(resource_dict("a.res", classes=("A",)), resource_dict("c.res", classes=("C",)))
    a, c = evaluate(registry.get("a.res")), evaluate(registry.get("c.res"))
    assert (a.mirror, a.export, a.taint) == (True, "full", None)
    assert (c.mirror, c.export, c.taint, c.route_open) == (False, "id_hash_url", "C", True)


def test_default_assumed_label_is_on_every_gate_result():
    assert evaluate(seed_registry().resources[0]).label == "DEFAULT_ASSUMED"


def test_another_setting_changes_the_output_mirror_classes():
    """DEFAULT_ASSUMED D-SF5-3 a: with another value the same resource is mirrored."""
    entry = registry_of(resource_dict("c.res", classes=("C",))).get("c.res")
    assert mirror_ok(entry, None, Settings()) is False
    assert mirror_ok(entry, None, Settings(mirror_classes=("A", "B", "C"))) is True


def test_archive_hold_blocks_a_mirror():
    entry = registry_of(resource_dict("a.res", classes=("A",), archive_hold=True)).get("a.res")
    assert mirror_ok(entry, None) is False


def test_operator_gate_follows_the_declared_profile():
    """DEFAULT_ASSUMED D-SF5-1 a: the UCSC chain routes only under the non-commercial profile."""
    registry = decided_registry()
    entry = registry.get("ucsc.chain.hg19ToHg38")
    assert evaluate(entry, None, Settings()).route_open is True
    other = evaluate(entry, None, Settings(operator_profile="refuse_ucsc"))
    assert other.route_open is False and other.reason == "operator_profile_not_declared"


def test_undecided_ucsc_chain_is_closed_in_the_seed():
    gate = evaluate(seed_registry().get("ucsc.chain.hg19ToHg38"))
    assert gate.licence_class == "U" and gate.route_open is False


def test_record_decision_needs_who_when_and_evidence():
    registry = seed_registry()
    with pytest.raises(DecisionIncomplete):
        record_decision(registry, "ucsc.chain.hg19ToHg38", "D", "D-SF5-1", "a", recorded_by="", on="2026-12-25", evidence="x")
    with pytest.raises(DecisionIncomplete):
        record_decision(registry, "ucsc.chain.hg19ToHg38", "U", "D-SF5-1", "a", recorded_by="x", on="2026-12-25", evidence="x")
    with pytest.raises(DecisionIncomplete):
        record_decision(registry, "ucsc.chain.hg19ToHg38", "D", "D-SF5-1", "a", recorded_by="x", on="25-12-2026", evidence="x")
    with pytest.raises(KeyError):
        record_decision(registry, "no.such", "D", "D-SF5-1", "a", recorded_by="x", on="2026-12-25", evidence="x")
    assert registry.get("ucsc.chain.hg19ToHg38").licence_class == "U"  # the original registry is not changed


def test_per_release_class_is_read_from_the_release():
    registry = seed_registry()
    entry = registry.get("alphamissense.scores")
    assert entry.licence_class == "per_release"
    assert {effective_class(entry, rel) for rel in entry.releases} <= {"A", "B", "C", "D", "U"}
    assert effective_class(entry, None) == "U"


def test_gated_function_is_refused_when_a_route_is_closed_and_declares_its_resources():
    registry = decided_registry()
    seen = []

    @licence_gated(registry, "hpo.ontology", settings=Settings(), taint_sink=seen.append)
    def use_open():
        return "ran"

    @licence_gated(registry, "hpo.annotations")
    def use_closed():
        return "never"

    assert use_open() == "ran" and seen and "run_taint" in seen[0]
    with pytest.raises(LicenceRefused) as err:
        use_closed()
    assert err.value.code == "LICENCE_ROUTE_CLOSED" and err.value.resource_ids == ("hpo.annotations",)
    from genoarch_resources import resources_of

    assert "hpo.ontology" in resources_of(use_open)


def test_unregistered_resource_is_closed():
    gates = check_resources(seed_registry(), ["not.registered"])
    assert gates[0].route_open is False and gates[0].reason == "unregistered_resource"


# ---------------------------------------------------------------- the as-of resolver (T-04, AT2)

# (history, releases, quality, rule, asof, allow_approximate, expected mode, expected status, direction, gap)
R1 = (("v1", "2024-01-01"),)
TRUTH_TABLE = [
    ("archived_release", R1, "release", "on_or_before", "2024-06-01", False, "exact", "exact", None, 152),
    ("archived_release", R1, "release", "on_or_before", "2024-01-01", False, "exact", "exact", None, 0),
    ("archived_release", R1, "release", "strictly_before", "2024-01-01", False, "refused", None, None, None),
    ("archived_release", R1, "release", "strictly_before", "2024-01-01", True, "approximate", "approximate", "leak", 0),
    ("archived_release", R1, "release", "strictly_before", "2024-01-02", False, "exact", "exact", None, 1),
    ("archived_release", R1, "release", "on_or_before", "2023-12-31", False, "refused", None, None, None),
    ("archived_release", R1, "release", "on_or_before", "2023-12-31", True, "approximate", "approximate", "leak", -1),
    ("archived_release", R1, "observed", "on_or_before", "2024-06-01", False, "approximate", "approximate", "stale", 152),
    ("snapshot_from_now", (("s1", "2026-12-01"),), "observed", "on_or_before", "2027-01-01", False, "approximate", "approximate", "stale", 31),
    ("snapshot_from_now", (("s1", "2026-12-01"),), "observed", "on_or_before", "2026-06-01", False, "refused", None, None, None),
    ("snapshot_from_now", (("s1", "2026-12-01"),), "observed", "on_or_before", "2026-06-01", True, "approximate", "approximate", "leak", -183),
    ("row_dated", R1, "release", "on_or_before", "2023-06-01", False, "refused", None, None, None),
    ("none", (("n1", None),), "release", "on_or_before", "2024-06-01", False, "refused", None, None, None),
    ("none", (("n1", None),), "release", "on_or_before", "2024-06-01", True, "refused", None, None, None),
    ("archived_release", (("v1", "2024-01-01"), ("v2", "2024-03-01")), "release", "on_or_before", "2024-02-01", False, "exact", "exact", None, 31),
    ("archived_release", (("v1", "2024-01-01"), ("v2", "2024-03-01")), "release", "on_or_before", "2024-03-01", False, "exact", "exact", None, 0),
    ("archived_release", (("v1", "2024-01-01"), ("v2", "2024-03-01")), "release", "strictly_before", "2024-03-01", False, "exact", "exact", None, 60),
    ("archived_release", (("v1", "2024-01-01"), ("v2", None)), "release", "on_or_before", "2024-06-01", False, "approximate", "approximate", "stale", 152),
    ("archived_release", (("v1", "2024-02-29"),), "release", "on_or_before", "2024-03-01", False, "exact", "exact", None, 1),
    ("archived_release", (("v1", "2023-12-31"),), "release", "on_or_before", "2024-01-01", False, "exact", "exact", None, 1),
    ("archived_release", (("v1", "2024-01-01"), ("v2", "2024-01-01")), "release", "on_or_before", "2024-06-01", False, "refused", None, None, None),
    ("archived_release", (("v1", "2020-01-01"),), "release", "strictly_before", "2020-01-02", False, "exact", "exact", None, 1),
    ("archived_release", (("v1", "2024-12-31"),), "release", "on_or_before", "2024-12-31", False, "exact", "exact", None, 0),
    ("archived_release", (("v1", "2024-12-31"),), "release", "strictly_before", "2025-01-01", False, "exact", "exact", None, 1),
    ("snapshot_from_now", (("s1", "2026-12-01"),), "observed", "strictly_before", "2026-12-01", True, "approximate", "approximate", "leak", 0),
]


@pytest.mark.parametrize("history,releases,quality,rule,asof,allow,mode,status,direction,gap", TRUTH_TABLE)
def test_asof_truth_table(history, releases, quality, rule, asof, allow, mode, status, direction, gap):
    registry = registry_of(resource_dict("r.one", history=history, releases=releases, quality=quality))
    resolution = resolve(registry, request_of(asof, {"resource_id": "r.one", "allow_approximate": allow}, rule=rule))
    assert resolution.mode == mode
    if status is None:
        assert resolution.pins == () and resolution.abstention is not None
        assert resolution.abstention["code"] == "ASOF_NO_SNAPSHOT"
        return
    pin = resolution.pins[0]
    assert (pin.status, pin.direction, pin.snapshot_gap_days) == (status, direction, gap)
    assert validate_resolution(resolution.to_dict()) == []


def test_truth_table_has_at_least_24_cases():
    assert len(TRUTH_TABLE) >= 24


def test_row_date_filter_only_after_admission():
    plain = registry_of(resource_dict("r.row", history="row_dated", releases=R1))
    admitted = registry_of(resource_dict("r.row", history="row_dated", releases=R1, row_date_admitted=True))
    assert resolve(plain, request_of("2023-06-01", "r.row")).mode == "refused"
    pin = resolve(admitted, request_of("2023-06-01", "r.row")).pins[0]
    assert (pin.status, pin.direction, pin.why) == ("approximate", "both", "row_date_filter")


def test_mode_is_the_worst_required_pin_and_optional_refusals_are_withheld():
    registry = registry_of(
        resource_dict("r.ok", releases=R1),
        resource_dict("r.snap", history="snapshot_from_now", releases=(("s1", "2026-12-01"),), quality="observed"),
        resource_dict("r.none", history="none", releases=(("n1", None),)),
    )
    only_required_exact = resolve(registry, request_of("2027-01-01", "r.ok", {"resource_id": "r.snap", "required": False}))
    assert only_required_exact.mode == "exact"  # an optional approximate pin does not lower the run mode (SF5 4.3 text; the reference script differs)
    worst = resolve(registry, request_of("2027-01-01", "r.ok", "r.snap"))
    assert worst.mode == "approximate"
    withheld = resolve(registry, request_of("2027-01-01", "r.ok", {"resource_id": "r.none", "required": False}))
    assert withheld.mode == "exact" and [w.to_dict() for w in withheld.withheld] == [{"resource_id": "r.none", "reason": "no_dated_history"}]


def test_validator_follows_the_required_pins_when_told_which_they_are():
    registry = registry_of(
        resource_dict("r.ok", releases=R1), resource_dict("r.snap", history="snapshot_from_now", releases=(("s1", "2026-12-01"),), quality="observed")
    )
    resolution = resolve(registry, request_of("2027-01-01", "r.ok", {"resource_id": "r.snap", "required": False})).to_dict()
    assert resolution["mode"] == "exact"
    assert [i.code for i in validate_resolution(resolution)] == ["RESOLUTION_MODE_MISMATCH"]  # conservative reading: any approximate pin
    assert validate_resolution(resolution, required=["r.ok"]) == []  # the spec reading: the worst required pin


def test_unregistered_resource_is_refused_with_a_register_hint():
    resolution = resolve(registry_of(resource_dict()), request_of("2024-06-01", "not.there"))
    assert resolution.mode == "refused"
    assert resolution.abstention["resolves_with"] == [{"kind": "register_resource", "resource_id": "not.there"}]


def test_refusal_carries_the_spec_message_and_what_resolves_it():
    resolution = resolve(registry_of(resource_dict("r.one")), request_of("2023-06-01", "r.one"))
    assert resolution.abstention["resolves_with"][0] == {"kind": "later_date", "value": "2024-01-01"}
    assert "r.one" in resolution.abstention["message"] and "2023-06-01" in resolution.abstention["message"]


def test_retired_bytes_give_replay_impossible_with_a_notice():
    registry = registry_of(resource_dict("r.gone", retirement={"state": "unreachable", "bytes_available": False}))
    resolution = resolve(registry, request_of("2024-06-01", "r.gone"))
    assert resolution.replay == "replay_impossible"
    assert resolution.replay_notices and resolution.replay_notices[0]["code"] == "REPLAY_IMPOSSIBLE"


def test_a_request_without_a_date_needs_today():
    registry = registry_of(resource_dict())
    with pytest.raises(AsOfDateRequired):
        resolve(registry, request_of(None, "synthetic.res"))
    assert resolve(registry, request_of(None, "synthetic.res"), today="2024-06-01").knowledge_asof == "2024-06-01"


def test_resolver_reproduces_the_spec_example_under_the_default_decision():
    expected = load_json("asof_resolution.synthetic.json")
    request = AsOfRequest.from_dict(
        {
            "run_id": expected.get("run_id", "run_synthetic"),
            "knowledge_asof": "2024-06-01",
            "rule": "on_or_before",
            "resources": [
                {"resource_id": "hpo.ontology"},
                {"resource_id": "hpo.annotations"},
                {"resource_id": "gnomad.release"},
                {"resource_id": "ucsc.chain.hg19ToHg38", "allow_approximate": True},
                {"resource_id": "gencc.submissions", "required": False},
            ],
        }
    )
    mine = resolve(decided_registry(), request, today="2026-12-25").to_dict()
    for key in ("mode", "replay", "pins", "withheld", "newest_pin_gap_days", "oldest_pin_gap_days", "abstention", "replay_notices"):
        assert mine[key] == expected[key], key


def test_pin_class_changes_with_the_licence_decision():
    """The same request resolves the chain as class U before the decision and D after it (the decision, not the resolver, sets the class)."""
    request = request_of("2024-06-01", {"resource_id": "ucsc.chain.hg19ToHg38", "allow_approximate": True})
    before = resolve(seed_registry(), request).pins[0]
    after = resolve(decided_registry(), request).pins[0]
    assert (before.licence_class, after.licence_class) == ("U", "D")
    assert isinstance(before, Pin) and dataclasses.is_dataclass(before)


def test_an_unregistered_id_that_is_free_text_is_not_echoed_into_the_abstention():
    # VER20-58-4: the ASOF_NO_SNAPSHOT sentence is the package's own (SF5 section 5); caller text must not become part of it.
    from genoarch_refdata_runtime_ext import AsOfRequest, resolve
    from genoarch_refdata_runtime_ext.models import ResourceRequest

    text = "Start the patient on a 50 mg daily dose and stop the current treatment"
    request = AsOfRequest(run_id="R1", knowledge_asof="2024-06-01", rule="on_or_before", resources=(ResourceRequest(text, True, False),))
    abstention = resolve(seed_registry(), request).abstention
    assert abstention is not None and abstention["code"] == "ASOF_NO_SNAPSHOT"
    assert "50 mg" not in abstention["message"] and text not in str(abstention)
    plain = AsOfRequest(run_id="R1", knowledge_asof="2024-06-01", rule="on_or_before", resources=(ResourceRequest("no.such.resource", True, False),))
    assert "no.such.resource" in resolve(seed_registry(), plain).abstention["message"]


def test_a_request_with_no_resource_is_not_resolved_as_exact():
    # VER20-58-3: before the fix this returned mode exact and replay possible with no pins and no abstention.
    from genoarch_refdata_runtime_ext import AsOfNoResources, AsOfRequest, resolve

    request = AsOfRequest(run_id="R1", knowledge_asof="2024-06-01", rule="on_or_before", resources=())
    with pytest.raises(AsOfNoResources):
        resolve(seed_registry(), request)
