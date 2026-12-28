"""Step 8h: the reanalysis trigger registry (SB7 section 4 8h; checks H1 to H8; tasks SB7-16, SB7-17 (pure part), SB7-19, SB7-20)."""

from __future__ import annotations

import copy

import pytest
from genoarch_routing import (
    RoutingError,
    detect_reclassifications,
    event_id,
    ingest,
    make_event,
    rank_proposals,
    request_log_clean,
    run_triggers,
    verify_hash,
    weekly_digest,
)
from genoarch_routing.triggers import CLASS, KINDS, RESTART_MAP, S19_RESTART, after_withdrawal, arm_check, input_changes, restart_stage, validate_event

from ._helpers import SB7, load

PIN_58 = {"pin_id": 58, "resource": "clinvar", "version_label": "2026-12-01", "published_at": "2026-12-02", "date_quality": "release"}


def fixture_input():
    return load(SB7, "8h_input.synthetic.json")


def fixture_run():
    inp = fixture_input()
    return run_triggers(inp, pins=[PIN_58])


def event(kind, key, case="SYN-0001", day="2026-12-01", scope="case", **source):
    return make_event(kind, case, day, scope, dict(source, key=key))


# ---- H1: event ids
def test_h1_event_ids_are_the_hash_of_kind_key_and_case_and_the_reingested_event_repeats():
    inp = fixture_input()
    for e in inp["events"]:
        assert e["event_id"] == event_id(e["kind"], e["source"]["key"], e["case_id"]), e["kind"]
    ids = [e["event_id"] for e in inp["events"]]
    assert len(set(ids)) == len(ids) - 1 and ids[1] == ids[-1]
    assert event_id("release_pin", "clinvar:58", "SYN-0001") == "ev_485e8f8ba843cddb"


def test_an_event_id_changes_with_each_of_its_three_inputs():
    base = event_id("phenotype_update", "k", "C1")
    assert len({base, event_id("pedigree_change", "k", "C1"), event_id("phenotype_update", "k2", "C1"), event_id("phenotype_update", "k", "C2")}) == 4
    assert event_id("phenotype_update", "k", "C1") == base and len(base) == 3 + 16


# ---- H2: events after a withdrawal are not logged, duplicates are ignored
def test_h2_the_log_counts_equal_the_fixture():
    out = fixture_run()
    assert out["log_counts"] == load(SB7, "8h_output.synthetic.json")["log_counts"] == {"logged": 9, "duplicates_ignored": 1, "ignored_after_disarm": 1}


def test_a_consent_event_beats_a_queued_event_but_the_withdrawal_day_itself_is_still_logged():
    withdrawal = [{"case_id": "C1", "kind": "withdrawn", "on": "2026-12-15"}]
    before = event("phenotype_update", "a", "C1", "2026-12-14")
    same_day = event("phenotype_update", "b", "C1", "2026-12-15")
    after = event("phenotype_update", "c", "C1", "2026-12-16")
    logged, duplicates, ignored = ingest([before, same_day, after], withdrawal)
    assert [e["source"]["key"] for e in logged] == ["a", "b"] and duplicates == 0 and ignored == 1


def test_a_later_attestation_re_arms_the_case_and_an_expiry_disarms_it():
    consent = [
        {"case_id": "C1", "kind": "withdrawn", "on": "2026-12-01"},
        {"case_id": "C1", "kind": "attested", "on": "2026-12-10"},
        {"case_id": "C1", "kind": "expired", "on": "2026-12-20"},
    ]
    events = [event("phenotype_update", str(i), "C1", day) for i, day in enumerate(("2026-12-05", "2026-12-12", "2026-12-25"))]
    logged, _, ignored = ingest(events, consent)
    assert [e["observed_on"] for e in logged] == ["2026-12-12"] and ignored == 2
    with pytest.raises(RoutingError):
        ingest(events, [{"case_id": "C1", "kind": "paused", "on": "2026-12-01"}])


# ---- H3: ranking and the restart stage
def test_h3_proposals_equal_the_fixture_and_every_one_is_open():
    out = fixture_run()
    want = load(SB7, "8h_output.synthetic.json")
    assert out["proposals"] == want["proposals"] and out["proposals_as_of"] == "2026-12-13"
    assert [p["restart_stage"] for p in out["proposals"]] == ["S01", "S03", "S04", "S03"] and {p["state"] for p in out["proposals"]} == {"open"}
    assert out["digest"]["SYN-0001"] == want["digest"]["SYN-0001"]  # the fixture prints the digest of one case; this package prints one per case
    assert sorted(out["digest"]) == ["SYN-0001", "SYN-0002", "SYN-0003", "SYN-0004"]
    assert out["after_withdrawal"] == want["after_withdrawal"] and out["pins"] == want["pins"]
    assert out["status"] == "ANSWERED" and verify_hash(out)


def test_ranking_is_by_class_then_oldest_event_of_that_class_then_case_id():
    events = [
        event("report_age", "r", "B", "2026-01-01"),
        event("phenotype_update", "p", "C", "2026-03-01"),
        event("phenotype_update", "q", "A", "2026-03-01"),
        event("phenotype_update", "o", "D", "2026-02-01"),
        event("reclassification", "x", "E", "2026-06-01", "variant", from_pin=1, to_pin=2),
    ]
    ranking = [(p["case_id"], p["class"]) for p in rank_proposals(events, "2026-12-31")]
    assert ranking == [("E", 1), ("D", 3), ("A", 3), ("C", 3), ("B", 5)]
    assert rank_proposals(events, "2025-12-31") == []  # nothing had been observed yet


def test_a_case_restarts_at_the_earliest_stage_any_of_its_events_names():
    events = [event("phenotype_update", "p", "A", "2026-02-01"), event("method_version", "m", "A", "2026-02-02", stage="S04")]
    assert rank_proposals(events, "2026-03-01")[0]["restart_stage"] == "S01"


def test_the_restart_stage_of_each_kind():
    release = event("release_pin", "clinvar:9", "A", "2026-02-01", pin=PIN_58, dirty_stages=["S05", "S04"])
    assert restart_stage(release) == "S04" and restart_stage(event("method_version", "m", "A", stage="S07")) == "S07"
    assert {kind: restart_stage(event(kind, "k")) for kind in RESTART_MAP} == RESTART_MAP


# ---- H4: the S19 table
def test_h4_the_restart_stages_equal_the_s19_snapshot():
    snapshot = load(SB7, "s19_restart_snapshot.json")["table"]
    assert S19_RESTART == snapshot == {"ELAPSED_OVER_1Y": "S03", "PHENOTYPE_UPDATED_SINCE_TEST": "S01", "VARIANTS_REPORTED": "S04"}
    assert RESTART_MAP["report_age"] == snapshot["ELAPSED_OVER_1Y"] and RESTART_MAP["phenotype_update"] == snapshot["PHENOTYPE_UPDATED_SINCE_TEST"]
    assert RESTART_MAP["reclassification"] == snapshot["VARIANTS_REPORTED"]


def test_the_class_table_covers_every_kind_once():
    assert set(CLASS) == set(KINDS) and sorted(set(CLASS.values())) == [1, 2, 3, 4, 5]
    assert CLASS["reclassification"] == CLASS["retraction_or_correction"] == 1 and CLASS["release_pin"] == 2 and CLASS["method_version"] == 4


# ---- H5: one digest per case and ISO week
def test_h5_notices_batch_into_one_digest_per_case_and_iso_week():
    assert fixture_run()["digest"]["SYN-0001"] == load(SB7, "8h_output.synthetic.json")["digest"]["SYN-0001"]


def test_the_iso_week_follows_the_iso_calendar_across_the_new_year():
    events = [
        event("phenotype_update", "a", "C", "2026-12-31"),
        event("pedigree_change", "b", "C", "2027-01-01"),
        event("assay_result_added", "c", "C", "2027-01-04"),
    ]
    weeks = {d["iso_week"]: d["event_kinds"] for d in weekly_digest(events)["C"]}
    assert weeks == {"2026-W53": ["phenotype_update", "pedigree_change"], "2027-W01": ["assay_result_added"]}


# ---- H6: a withdrawal disarms the case and expires its proposal
def test_h6_after_a_withdrawal_the_case_is_disarmed_and_its_open_proposal_expires():
    assert fixture_run()["after_withdrawal"] == {"SYN-0001": {"armed": False, "proposal_state": "expired", "reason": "consent_withdrawn"}}
    logged, _, _ = ingest(fixture_input()["events"], fixture_input()["consent_events"])
    assert after_withdrawal(logged, [{"case_id": "SYN-0009", "kind": "withdrawn", "on": "2026-12-15"}]) == {
        "SYN-0009": {"armed": False, "proposal_state": "none", "reason": "consent_withdrawn"}
    }


def test_arm_check_refuses_after_a_withdrawal_and_without_a_baseline_run():
    consent = fixture_input()["consent_events"]
    baseline = fixture_input()["baseline"]
    denied = arm_check("SYN-0001", baseline, consent, "2026-12-16")
    assert denied["status"] == "DENIED" and denied["abstention"]["reason"] == "consent_withdrawn" and denied["proposals"] == [] and verify_hash(denied)
    assert arm_check("SYN-0001", baseline, consent, "2026-12-15") is not None  # the withdrawal day already disarms for new arming
    assert arm_check("SYN-0001", baseline, consent, "2026-12-14") is None
    abstained = arm_check("SYN-0009", baseline, consent, "2026-12-14")
    assert abstained["status"] == "ABSTAINED" and abstained["abstention"]["reason"] == "no_baseline_run"


def test_a_registry_without_any_baseline_run_abstains():
    inp = dict(fixture_input(), baseline={})
    out = run_triggers(inp)
    assert out["status"] == "ABSTAINED" and out["abstention"]["reason"] == "no_baseline_run" and out["proposals"] == []


def test_a_case_without_a_baseline_is_listed_and_its_events_are_not_logged():
    inp = fixture_input()
    inp["baseline"].pop("SYN-0004")
    out = run_triggers(inp)
    assert out["cases_without_baseline"] == ["SYN-0004"] and out["log_counts"]["logged"] == 8
    assert all(p["case_id"] != "SYN-0004" for p in out["proposals"])


# ---- H7 and H8
def test_h7_the_request_log_holds_no_variant_string_and_no_case_id():
    assert request_log_clean(fixture_input()["request_log"], ["SYN-0001"])
    assert not request_log_clean([{"target": "clinvar:7:g.1000200G>A"}], ["SYN-0001"])
    assert not request_log_clean([{"target": "crossref:SYN-0001"}], ["SYN-0001", "SYN-0002"])
    assert request_log_clean([], ["SYN-0001"])


def test_h8_a_retraction_event_keeps_the_doi_and_the_flag_only():
    logged, _, _ = ingest(fixture_input()["events"], fixture_input()["consent_events"])
    retraction = next(e for e in logged if e["kind"] == "retraction_or_correction")
    assert set(retraction["source"]) <= {"doi", "flag", "key"}
    with pytest.raises(RoutingError):
        make_event("retraction_or_correction", "C", "2026-12-04", "case", {"doi": "10.0000/x", "flag": "correction", "key": "10.0000/x", "title": "a title"})


# ---- event validation
@pytest.mark.parametrize(
    "change",
    [
        {"kind": "unknown_kind"},
        {"scope": "everywhere"},
        {"observed_on": "12/01/2026"},
        {"observed_on": None},
        {"source": None},
        {"source": {}},
        {"source": {"key": ""}},
        {"event_id": "ev_0000000000000000"},
    ],
)
def test_validate_event_rejects_each_malformed_field(change):
    good = event("phenotype_update", "k")
    with pytest.raises(RoutingError):
        validate_event(dict(good, **change))


def test_release_and_method_events_need_their_dirty_stage_or_stage():
    with pytest.raises(RoutingError):
        make_event("release_pin", "C", "2026-12-01", "case", {"key": "k", "pin": PIN_58})
    with pytest.raises(RoutingError):
        make_event("release_pin", "C", "2026-12-01", "case", {"key": "k", "pin": PIN_58, "dirty_stages": []})
    with pytest.raises(RoutingError):
        make_event("method_version", "C", "2026-12-01", "case", {"key": "k"})


# ---- the local reclassification monitor (SB7-17, pure part)
def test_detect_reclassifications_compares_two_pinned_tables_and_names_no_one_beyond_the_signed_variants():
    signed = {"7:g.1000200G>A": "x", "12:g.2000300C>T": "y", "3:g.3000400G>A": "z"}
    table_from = {"7:g.1000200G>A": "VUS", "12:g.2000300C>T": "LP", "9:g.1T>A": "B"}
    table_to = {"7:g.1000200G>A": "LP", "12:g.2000300C>T": "LP", "3:g.3000400G>A": "B", "9:g.1T>A": "P"}
    events = detect_reclassifications(signed, table_from, table_to, case_id="SYN-0001", observed_on="2026-12-02", from_pin=57, to_pin=58)
    assert [e["source"]["key"] for e in events] == ["7:g.1000200G>A:57>58"] and events[0]["kind"] == "reclassification" and events[0]["scope"] == "variant"
    assert events[0]["event_id"] == "ev_ad57e7cb2faf94e1"  # the id the fixture records for this event
    assert detect_reclassifications({}, table_from, table_to, case_id="C", observed_on="2026-12-02", from_pin=1, to_pin=2) == []


def test_input_changes_lists_the_non_release_kinds_sorted():
    logged, _, _ = ingest(fixture_input()["events"], fixture_input()["consent_events"])
    assert input_changes(logged) == [
        "assay_result_added",
        "method_version",
        "pedigree_change",
        "phenotype_update",
        "reclassification",
        "report_age",
        "retraction_or_correction",
    ]


def test_ingest_is_deterministic_and_does_not_change_its_inputs():
    inp = fixture_input()
    before = copy.deepcopy(inp)
    first = ingest(inp["events"], inp["consent_events"])
    assert inp == before and first == ingest(copy.deepcopy(inp["events"]), copy.deepcopy(inp["consent_events"]))
