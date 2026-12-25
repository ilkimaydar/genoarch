"""SX3 leftovers: closed list and message rows (SX3-01), corpus builder (SX3-03), registry worker (SX3-19) and withdrawal (SX3-21)."""

import pytest
from genoarch_casebook import IcTable, confirm_outcome, resolve_candidate
from genoarch_connectors import ReplayTransport
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError
from genoarch_svcnv_ext import (
    DEFAULT_SETTINGS,
    ConnectorStatusSource,
    LicenceDenied,
    a10_entries,
    apply_withdrawal,
    build_corpus,
    closed_resolves_with,
    read_store_cases,
    resolves_with_members,
    retained_view,
    scan_object,
    si1_message_rows,
    suggest_from_registry,
    withdrawal_plan,
    write_derived_index,
)
from genoarch_svcnv_ext.corpus_store import StoreError
from genoarch_svcnv_ext.fixtures import read_json
from genoarch_svcnv_ext.registry_worker import CtgovStudy, OpenFdaApplication, replay_fixture
from genoarch_svcnv_ext.shared import closed_model_paths
from genoarch_svcnv_ext.withdrawal import ENTRY_RETENTION, RETENTION_CLASSES

from .helpers_ext import add_hypothesis, clock, new_ledger

NEW = ("pin_corpus", "card_added", "dossier_hash", "person_confirm")


# ---- SX3-01 -------------------------------------------------------------------------------------------------------------------------------------------
def test_closed_list_has_seven_members_by_default_and_three_when_deferred():
    assert len(resolves_with_members()) == 7 and all(closed_resolves_with(t) for t in NEW)
    deferred = DEFAULT_SETTINGS.with_value("SX3-D4", "defer")
    assert resolves_with_members(deferred) == ("extra_hpo_terms", "report_template_issue", "enter_outcome")
    assert not any(closed_resolves_with(t, deferred) for t in NEW) and closed_resolves_with("extra_hpo_terms", deferred)


def test_eight_message_rows_follow_the_decision_and_pass_the_scan():
    rows = si1_message_rows()
    assert len(rows) == 8 and {r["resolves_with_status"] for r in rows} == {"in_closed_list"} and {r["label"] for r in rows} == {"DEFAULT_ASSUMED"}
    deferred = si1_message_rows(DEFAULT_SETTINGS.with_value("SX3-D4", "defer"))
    assert sum(r["resolves_with_status"] == "deferred_to_OD-044" for r in deferred) == 4
    assert [r["reason"] for r in rows] == [r["reason"] for r in deferred] and scan_object(rows) == []


def test_a10_entries_map_every_reason_and_label_the_decision():
    entries = a10_entries()
    assert len(entries["reasons"]) == 8 and {r["platform_value"] for r in entries["reasons"] if r["a10"] == "none"} == {None}
    assert [m["status"] for m in entries["new_members"]] == ["proposed"] * 4 and entries["default_assumed"][0]["decision"] == "SX3-D4"
    assert {m["status"] for m in a10_entries(DEFAULT_SETTINGS.with_value("SX3-D4", "defer"))["new_members"]} == {"blocked_by_OD-044"}


def test_forbidden_keys_are_found_at_any_depth():
    assert closed_model_paths({"rows": [{"diagnosis": "x"}], "a": {"Dose": 1}}) == ["$.rows[0].diagnosis", "$.a.Dose"]
    assert closed_model_paths({"rows": [{"rank": 1}]}) == []


# ---- SX3-03 -------------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def store():
    return read_json("store_cases.synthetic.json")


def _build(store, **kw):
    return build_corpus(store, ontology=IcTable(store["ontology"]), floor=store["floor"], **kw)


def test_store_read_drops_what_the_spec_drops_and_counts_it(store):
    read = read_store_cases(store)
    assert read.n_records == 3 and read.n_excluded_features == 1 and read.dropped_fields == {"notes": 1, "subject": 2}
    assert read.rows[0]["terms"] == ["SYN:0011", "SYN:0021"] and "age" not in str(read.rows)
    assert len(read.source_digest) == 64


def test_build_keeps_known_terms_and_pins_the_result(store):
    build = _build(store)
    assert build.report.n_cases == 2 and build.report.n_without_usable_term == 1 and build.report.n_terms_dropped == 1
    assert build.pin.sha256.startswith("sha256:") and build.pin.release_id == "synthetic-store-0.0.1"
    assert build.default_assumed[0]["decision"] == "SX3-D3" and build.default_assumed[0]["label"] == "DEFAULT_ASSUMED"
    assert scan_object(build.placement) == []


def test_pin_follows_the_floor_and_ignores_the_order_of_cases(store):
    base = _build(store).pin.sha256
    assert _build({**store, "cases": list(reversed(store["cases"]))}).pin.sha256 == base
    assert build_corpus({**store}, ontology=IcTable(store["ontology"]), floor={**store["floor"], "4-5": 1.7}).pin.sha256 != base


def test_a_derived_index_is_written_only_under_the_other_d3_value(store):
    build = _build(store)
    with pytest.raises(LicenceDenied):
        write_derived_index(build)
    shipped = DEFAULT_SETTINGS.with_value("SX3-D3", "derived_index_shipped")
    other = _build(store, settings=shipped)
    text = write_derived_index(other, shipped)
    assert "SYN-CASE-01" in text and other.default_assumed[0]["label"] == "NON_DEFAULT_ASSUMED" and other.placement != build.placement
    with pytest.raises(LicenceDenied):
        write_derived_index(other)  # the default setting refuses even a build made under the other value


def test_the_real_store_stays_closed_and_bad_fixtures_are_refused(store):
    with pytest.raises(LicenceDenied):
        _build(store, resource_id="phenopacket_store")
    for bad in ({**store, "synthetic_notice": "no"}, {**store, "cases": []}):
        with pytest.raises(StoreError):
            read_store_cases(bad)
    mixed = {**store, "cases": [store["cases"][0], {**store["cases"][1], "publication": {"id_type": "PMID", "id": "1"}}]}
    with pytest.raises(StoreError):
        read_store_cases(mixed)


# ---- SX3-19 -------------------------------------------------------------------------------------------------------------------------------------------
def _transport():
    fixtures = [
        replay_fixture(CtgovStudy(), {"overall_status": "RECRUITING"}, identifier="NCT00000001", fixture_id="c1"),
        replay_fixture(CtgovStudy(), {"overall_status": "COMPLETED", "has_results": True}, identifier="NCT00000002", fixture_id="c2"),
        replay_fixture(CtgovStudy(), {"overall_status": "WITHDRAWN"}, identifier="NCT00000003", fixture_id="c3"),
        replay_fixture(
            OpenFdaApplication(), {"results": [{"application_number": "NDA000001", "approval_status": "approved"}]}, identifier="NDA000001", fixture_id="f1"
        ),
        replay_fixture(OpenFdaApplication(), {"results": []}, identifier="NDA000002", fixture_id="f2"),
    ]
    return ReplayTransport(fixtures)


def test_request_sends_one_identifier_and_nothing_else():
    request = CtgovStudy().build_request(identifier="NCT00000001")
    assert request.method == "GET" and request.url.endswith("/NCT00000001") and request.body is None
    assert "NDA000001" in str(OpenFdaApplication().build_request(identifier="NDA000001").params)
    for adapter, ident in ((CtgovStudy(), "NCT00000001"), (OpenFdaApplication(), "NDA000001")):
        with pytest.raises(EgressRefusedError):
            adapter.build_request(identifier=ident, case_id="c1")
    for adapter, ident in ((CtgovStudy(), "nct1"), (CtgovStudy(), "NDA000001"), (OpenFdaApplication(), "NCT00000001"), (OpenFdaApplication(), "")):
        with pytest.raises(InvalidArgumentError):
            adapter.build_request(identifier=ident)


def test_status_words_map_to_the_closed_list_and_an_unknown_word_is_no_status():
    source = ConnectorStatusSource(_transport(), clock=clock)
    from genoarch_casebook.entries import SourceRef

    got = {
        i: source(SourceRef(type=t, id=i))
        for t, i in (("NCT", "NCT00000001"), ("NCT", "NCT00000002"), ("NCT", "NCT00000003"), ("FDA_APPL", "NDA000001"), ("FDA_APPL", "NDA000002"))
    }
    assert [None if v is None else v.observed_status for v in got.values()] == ["recruiting", "results_posted", None, "approved", None]
    assert got["NCT00000001"].observed_on == "2026-12-25"  # the day of the lookup, not a source date


def test_suggestion_flow_is_suggested_then_a_person_accepts_and_confirms():
    ledger = new_ledger()
    hyp = add_hypothesis(ledger, 1, "cr_aa")
    transport = _transport()
    entry = suggest_from_registry(
        ledger,
        transport,
        clock=clock,
        hypothesis_hash=hyp["hypothesis_hash"],
        source={"type": "NCT", "id": "NCT00000001"},
        entry_id="c_1",
        candidate_id="cand1",
        recorded_at="2026-12-25",
    )
    assert entry["state"] == "suggested" and entry["observed_status"] == "recruiting" and len(transport.served) == 1
    assert not [e for e in ledger.entries if e["kind"] == "outcome"]  # a suggestion reaches no count
    resolve_candidate(ledger, candidate_id="cand1", state="accepted", entry_id="c_2", recorded_at="2026-12-25")
    outcome = confirm_outcome(
        ledger, candidate_id="cand1", entry_id="o_1", outcome_kind="trial_result", result="met_endpoint", event_date="2026-12-20", recorded_at="2026-12-25"
    )
    assert outcome["entered_by"] == "person_confirmed" and ledger.verify() == []


def test_nothing_usable_is_no_suggestion():
    ledger = new_ledger()
    hyp = add_hypothesis(ledger, 1, "cr_aa")
    kw = {"clock": clock, "hypothesis_hash": hyp["hypothesis_hash"], "recorded_at": "2026-12-25"}
    assert (
        suggest_from_registry(ledger, _transport(), source={"type": "NCT", "id": "NCT00000003"}, entry_id="c_1", candidate_id="x1", **kw) is None
    )  # a word off the closed list
    assert (
        suggest_from_registry(ledger, _transport(), source={"type": "NCT", "id": "NCT00000009"}, entry_id="c_2", candidate_id="x2", **kw) is None
    )  # no fixture: source unavailable
    assert suggest_from_registry(ledger, _transport(), source={"type": "FDA_APPL", "id": "NDA000002"}, entry_id="c_3", candidate_id="x3", **kw) is None
    assert len(ledger) == 1


# ---- SX3-21 -------------------------------------------------------------------------------------------------------------------------------------------
def _populated():
    ledger = new_ledger()
    h1, h2 = add_hypothesis(ledger, 1, "cr_aa"), add_hypothesis(ledger, 2, "cr_bb")
    suggest_from_registry(
        ledger,
        _transport(),
        clock=clock,
        hypothesis_hash=h1["hypothesis_hash"],
        source={"type": "NCT", "id": "NCT00000001"},
        entry_id="c_1",
        candidate_id="cand1",
        recorded_at="2026-12-25",
    )
    ledger.record_outcome(
        entry_id="o_1",
        hypothesis_hash=h1["hypothesis_hash"],
        outcome_kind="approval",
        result=None,
        source={"type": "FDA_APPL", "id": "NDA000001"},
        event_date="2026-07-15",
        recorded_at="2026-12-25",
    )
    ledger.record_outcome(
        entry_id="o_2",
        hypothesis_hash=h2["hypothesis_hash"],
        outcome_kind="approval",
        result=None,
        source={"type": "FDA_APPL", "id": "NDA000001"},
        event_date="2026-07-16",
        recorded_at="2026-12-25",
    )
    return ledger


def test_plan_names_an_action_for_each_entry_of_the_case_only():
    ledger = _populated()
    plan = withdrawal_plan(ledger.entries, "cr_aa")
    assert plan["counts"] == {"drop": 1, "keep_class_only": 1, "tombstone": 1} and {a["entry_id"] for a in plan["actions"]} == {"h1", "c_1", "o_1"}
    assert plan["retention_class"] == ENTRY_RETENTION and RETENTION_CLASSES["C2"]["days"] == 30 and RETENTION_CLASSES["C4"]["days"] is None
    assert plan["default_assumed"][0]["decision"] == "SX3-D6" and scan_object(plan) == []


def test_withdrawal_appends_tombstones_and_the_chain_still_verifies():
    ledger = _populated()
    before = len(ledger)
    appended = apply_withdrawal(ledger, "cr_aa", receipt_prefix="w1", recorded_at="2026-12-25")
    assert len(appended) == 1 and len(ledger) == before + 1 and appended[0]["state"] == "tombstoned" and appended[0]["receipt"]["purge_receipt_id"] == "pr_w1_1"
    assert ledger.verify() == [] and ledger.active_hypothesis(appended[0]["receipt"]["prior_entry_hash"]) is None
    assert apply_withdrawal(ledger, "cr_aa", receipt_prefix="w2", recorded_at="2026-12-25") == []  # nothing active is left; the other case is not touched
    assert ledger.effective() and any(e["case_ref"] == "cr_bb" and e["state"] == "active" for e in ledger.effective() if e["kind"] == "hypothesis")


def test_retained_view_keeps_month_and_outcome_class_and_no_key_or_hash():
    ledger = _populated()
    apply_withdrawal(ledger, "cr_aa", receipt_prefix="w1", recorded_at="2026-12-25")
    view = retained_view(ledger.entries, "cr_aa")
    text = str(view)
    assert view["case_ref"] is None and {s["kind"] for s in view["stubs"]} == {"hypothesis", "outcome"}
    assert "SYNGENE_1" not in text and "NDA000001" not in text and "cr_aa" not in text and "dossier" not in text and "hypothesis_hash" not in text
    outcome = next(s for s in view["stubs"] if s["kind"] == "outcome")
    assert outcome == {"entry_id": "o_1", "kind": "outcome", "outcome_kind": "approval", "event_month": "2026-07", "retention_class": "C4"}
    assert all(s["recorded_month"] == "2025-06" or s["recorded_month"] == "2026-12" for s in view["stubs"] if s["kind"] == "hypothesis")
    assert view["purge_receipts"][0]["purge_receipt_id"] == "pr_w1_1" and len(view["view_digest"]) == 64


def test_the_other_d6_values_change_the_output():
    ledger = _populated()
    apply_withdrawal(ledger, "cr_aa", receipt_prefix="w1", recorded_at="2026-12-25")
    default = retained_view(ledger.entries, "cr_aa")
    delete_all = DEFAULT_SETTINGS.with_value("SX3-D6", "delete_all")
    keep = DEFAULT_SETTINGS.with_value("SX3-D6", "keep")
    gone = retained_view(ledger.entries, "cr_aa", delete_all)
    assert gone["stubs"] == [] and gone["purge_receipts"] and gone["view_digest"] != default["view_digest"]
    whole = retained_view(ledger.entries, "cr_aa", keep)
    assert (
        whole["case_ref"] == "cr_aa" and any(s.get("hypothesis_hash") for s in whole["stubs"]) and whole["default_assumed"][0]["label"] == "NON_DEFAULT_ASSUMED"
    )
    fresh = _populated()
    assert apply_withdrawal(fresh, "cr_aa", receipt_prefix="w1", recorded_at="2026-12-25", settings=keep) == []
    assert len(apply_withdrawal(fresh, "cr_aa", receipt_prefix="w1", recorded_at="2026-12-25", settings=delete_all)) == 1


def test_sx3_outputs_carry_no_forbidden_key_and_pass_the_wording_scan():
    ledger = _populated()
    apply_withdrawal(ledger, "cr_aa", receipt_prefix="w1", recorded_at="2026-12-25")
    outputs = [si1_message_rows(), a10_entries(), withdrawal_plan(ledger.entries, "cr_aa"), retained_view(ledger.entries, "cr_aa")]
    assert [closed_model_paths(item) for item in outputs] == [[], [], [], []]
    assert [scan_object(item) for item in outputs] == [[], [], [], []]
