"""Tests of the ledger summary (summary.py), the audit trail (audit.py) and the registry-suggestion flow (candidates.py)."""

from __future__ import annotations

import re

import pytest
from genoarch_casebook import (
    AUDIT_ACTIONS,
    AuditTrail,
    CasebookError,
    ObservedStatus,
    ReplayStatusSource,
    RuleViolation,
    SourceRef,
    SourceUnavailable,
    confirm_outcome,
    count_entries,
    csv_rows,
    csv_text,
    event_matches_output,
    resolve_candidate,
    small_cell,
    suggest_candidate,
    summarize,
    trail_issues,
    verify_output_hash,
)
from genoarch_casebook.summary import summary_abstentions
from genoarch_casebook.vocab import SUMMARY_LABEL
from genoarch_casebook.worked_example import KNOWLEDGE_ASOF, StepClock, build_8i, ledger_pin
from genoarch_prov import ProvenanceLog, verify_chain

from .helpers import TEST_GOLDEN, add_hypothesis, new_ledger, reference_hash, refused, rename_key, spec_example, without_hashes

NCT = {"type": "NCT", "id": "SYN-NCT-0001"}
APPL = {"type": "FDA_APPL", "id": "SYN-APPL-0002"}


def out(ledger, key, n, event_date, recorded_at, *, kind="trial_result", result="met_endpoint", **extra):
    return ledger.record_outcome(
        entry_id=f"o{n:02d}", hypothesis_hash=key, outcome_kind=kind, result=result, source=NCT, event_date=event_date, recorded_at=recorded_at, **extra
    )


# ---------------------------------------------------------------- counts, prospective versus pre-as-of


def test_counts_separate_prospective_pre_asof_and_not_reported():
    ledger = new_ledger()
    keys = [add_hypothesis(ledger, n, asof="2025-06-01", recorded_at="2025-06-02")["hypothesis_hash"] for n in (1, 2, 3, 4)]
    out(ledger, keys[0], 1, "2025-09-01", "2025-09-02")  # after the as-of date: prospective
    out(ledger, keys[1], 2, "2025-06-01", "2025-09-02", kind="own_test", result="supported")  # on the as-of date: not after it, so pre-as-of
    out(ledger, keys[2], 3, "2024-01-01", "2025-09-02", kind="approval", result=None)  # before: pre-as-of
    counts = count_entries(ledger.entries)
    assert counts["n_active_hypotheses"] == 4 and counts["n_with_prospective_outcome"] == 1 and counts["n_pre_asof_only"] == 2
    assert counts["n_not_reported"] == 1  # the fourth has no outcome: counted as not reported, never as failure
    assert counts["by_kind"] == {"trial_result:met_endpoint": 1} and counts["n_tombstoned"] == 0


def test_a_correction_replaces_the_old_outcome_in_the_counts():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    out(ledger, key, 1, "2025-09-01", "2025-09-02")
    out(ledger, key, 2, "2025-09-01", "2025-09-05", result="not_met", supersedes="o01")
    assert count_entries(ledger.entries)["by_kind"] == {"trial_result:not_met": 1}


def test_tombstoned_hypotheses_are_counted_apart():
    ledger = new_ledger()
    key = add_hypothesis(ledger, 1)["hypothesis_hash"]
    add_hypothesis(ledger, 2)
    ledger.tombstone(hypothesis_hash=key, entry_id="t1", purge_receipt_id="pr_001", recorded_at="2025-07-01")
    counts = count_entries(ledger.entries)
    assert (counts["n_active_hypotheses"], counts["n_tombstoned"], counts["n_not_reported"]) == (1, 1, 1)


def test_suggestions_are_never_scored_until_a_person_confirms():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    ledger.record_candidate(
        entry_id="c1",
        candidate_id="C1",
        hypothesis_hash=key,
        source=NCT,
        observed_status="completed",
        observed_on="2025-08-01",
        state="suggested",
        recorded_at="2025-08-02",
    )
    counts = count_entries(ledger.entries)
    assert counts["candidates"] == {"suggested": 1, "accepted": 0, "dismissed": 0}
    assert (counts["n_with_prospective_outcome"], counts["n_not_reported"], counts["by_kind"]) == (0, 1, {})  # the suggestion changed no outcome count
    assert [item.reason for item in summary_abstentions(counts)] == ["outcome_not_reported", "candidate_unconfirmed"]
    resolve_candidate(ledger, candidate_id="C1", state="accepted", entry_id="c1a", recorded_at="2025-08-03")
    assert count_entries(ledger.entries)["n_with_prospective_outcome"] == 0  # accepted is still not an outcome
    confirm_outcome(
        ledger, candidate_id="C1", entry_id="o1", outcome_kind="trial_result", result="met_endpoint", event_date="2025-08-01", recorded_at="2025-08-04"
    )
    after = count_entries(ledger.entries)
    assert after["n_with_prospective_outcome"] == 1 and after["candidates"]["accepted"] == 1 and after["candidates"]["suggested"] == 0


# ---------------------------------------------------------------- csv


@pytest.mark.parametrize("count,text", [(0, "0"), (1, "<5"), (4, "<5"), (5, "5"), (19, "19")])
def test_small_cell_prints_one_to_four_as_less_than_five(count, text):
    assert small_cell(count) == text


def test_csv_holds_counts_only_and_suppresses_small_cells():
    counts = {
        "n_active_hypotheses": 19,
        "n_with_prospective_outcome": 3,
        "n_pre_asof_only": 0,
        "n_not_reported": 1,
        "n_tombstoned": 1,
        "by_kind": {"trial_result:met_endpoint": 2, "trial_result:not_met": 6},
        "candidates": {"suggested": 4, "accepted": 0, "dismissed": 5},
    }
    rows = dict(csv_rows(counts))
    assert (
        rows["hypotheses_active"] == "19" and rows["with_prospective_outcome"] == "<5" and rows["pre_asof_only"] == "0" and rows["events_trial_result"] == "8"
    )
    assert rows["candidates_suggested"] == "<5" and rows["candidates_dismissed"] == "5"
    text = csv_text(counts)
    assert text.startswith("metric,count\n") and text.endswith("\n") and "\r" not in text


def test_the_summary_envelope_has_label_hash_and_no_rate():
    ledger = build_8i()
    summary = summarize(ledger.entries, ledger_pin=ledger_pin(), knowledge_asof=KNOWLEDGE_ASOF)
    assert summary["label"] == SUMMARY_LABEL and summary["status"] == "ANSWERED" and summary["abstention"] is None
    assert verify_output_hash(summary)
    text = repr(summary).lower()
    assert not re.search(r"\b(rate|accuracy|percent)\b", text)
    assert summary["csv"]["suppressed_cells"] == sum(1 for _, value in csv_rows(summary["counts"]) if value == "<5")
    assert summarize(ledger.entries, ledger_pin=ledger_pin(), knowledge_asof=KNOWLEDGE_ASOF) == summary  # deterministic


# ---------------------------------------------------------------- candidates


def test_replay_source_serves_fixtures_counts_calls_and_never_falls_back_to_a_network():
    source = ReplayStatusSource({("NCT", "SYN-NCT-0001"): {"observed_status": "recruiting", "observed_on": "2025-08-01"}, ("NCT", "SYN-NCT-0009"): None})
    seen = source(SourceRef(**NCT))
    assert isinstance(seen, ObservedStatus) and seen.observed_status == "recruiting"
    assert source(SourceRef(type="NCT", id="SYN-NCT-0009")) is None
    with pytest.raises(SourceUnavailable):
        source(SourceRef(type="NCT", id="SYN-NCT-0404"))
    assert source.calls == [("NCT", "SYN-NCT-0001"), ("NCT", "SYN-NCT-0009"), ("NCT", "SYN-NCT-0404")] and issubclass(SourceUnavailable, CasebookError)


def test_observed_status_negative_rules_cd02_and_date():
    with refused("CD-02"):
        ObservedStatus(observed_status="cured", observed_on="2025-08-01")
    with refused("C-01"):
        ObservedStatus(observed_status="recruiting", observed_on="2025-13-01")


def test_suggest_resolve_confirm_flow_and_what_the_source_receives():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    received = []

    def source(ref):
        received.append(ref)  # the lookup contract: one public identifier, nothing from the case
        return ObservedStatus(observed_status="completed", observed_on="2025-08-01")

    entry = suggest_candidate(ledger, source, hypothesis_hash=key, source=NCT, entry_id="c1", candidate_id="C1", recorded_at="2025-08-02")
    assert entry["state"] == "suggested" and entry["auto_scored"] is False and received == [SourceRef(**NCT)]
    accepted = resolve_candidate(ledger, candidate_id="C1", state="accepted", entry_id="c1a", recorded_at="2025-08-03")
    assert accepted["supersedes"] == "c1" and ledger.candidate("C1")["state"] == "accepted"
    # the confirmed outcome takes its event date from the person, never from the candidate's observation date
    done = confirm_outcome(
        ledger, candidate_id="C1", entry_id="o1", outcome_kind="trial_result", result="terminated", event_date="2025-07-15", recorded_at="2025-08-04"
    )
    assert done["event_date"] == "2025-07-15" and done["entered_by"] == "person_confirmed" and done["candidate_id"] == "C1" and done["source"] == NCT


def test_dismissed_suggestion_cannot_be_confirmed():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    source = ReplayStatusSource({("FDA_APPL", "SYN-APPL-0002"): {"observed_status": "approved", "observed_on": "2025-08-01"}})
    suggest_candidate(ledger, source, hypothesis_hash=key, source=APPL, entry_id="c1", candidate_id="C1", recorded_at="2025-08-02")
    resolve_candidate(ledger, candidate_id="C1", state="dismissed", entry_id="c1d", recorded_at="2025-08-03")
    with refused("L-07"):
        confirm_outcome(ledger, candidate_id="C1", entry_id="o1", outcome_kind="approval", result=None, event_date="2025-08-01", recorded_at="2025-08-04")


def test_suggest_returns_none_when_the_registry_is_down_or_silent_and_the_ledger_is_unchanged():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    down = ReplayStatusSource({})
    silent = ReplayStatusSource({("NCT", "SYN-NCT-0001"): None})
    assert suggest_candidate(ledger, down, hypothesis_hash=key, source=NCT, entry_id="c1", candidate_id="C1", recorded_at="2025-08-02") is None
    assert suggest_candidate(ledger, silent, hypothesis_hash=key, source=NCT, entry_id="c1", candidate_id="C1", recorded_at="2025-08-02") is None
    assert len(ledger) == 1 and ledger.verify() == []


def test_candidate_negative_rules_cd01_cd03_cd04():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    source = ReplayStatusSource({})
    with refused("CD-01"):
        suggest_candidate(
            ledger, source, hypothesis_hash=key, source={"type": "PMID", "id": "SYN-PMID-1"}, entry_id="c1", candidate_id="C1", recorded_at="2025-08-02"
        )
    assert source.calls == []  # a refused identifier is not sent anywhere
    with refused("CD-03"):
        resolve_candidate(ledger, candidate_id="C1", state="scored", entry_id="c1a", recorded_at="2025-08-03")
    with refused("CD-04"):
        resolve_candidate(ledger, candidate_id="C9", state="accepted", entry_id="c1a", recorded_at="2025-08-03")
    with refused("CD-04"):
        confirm_outcome(ledger, candidate_id="C9", entry_id="o1", outcome_kind="approval", result=None, event_date="2025-08-01", recorded_at="2025-08-03")


# ---------------------------------------------------------------- audit trail


def make_trail(tmp_path, **kwargs):
    log = ProvenanceLog(tmp_path / "audit.jsonl")
    return log, AuditTrail(log.append, run_id="run_test", clock=StepClock(), **kwargs)


def test_every_action_writes_one_chained_event_and_the_trail_replays(tmp_path):
    from genoarch_casebook.worked_example import run_5c, run_17f

    log, trail = make_trail(tmp_path)
    ledger = new_ledger(audit=trail)
    add_hypothesis(ledger, 1)
    add_hypothesis(ledger, 2)
    lookups = run_5c()
    for output in lookups:
        trail.lookup(output)
    pages = run_17f()
    for output in pages.values():
        trail.render(output)
        for event in output["refusal_events"]:
            trail.refusal(event)
    events = log.events()
    assert verify_chain(tmp_path / "audit.jsonl").ok
    assert {event["detail"]["action"] for event in events} == set(AUDIT_ACTIONS)
    assert trail_issues(events, ledger_entries=ledger.entries) == []
    assert trail.refusals == 2
    # replay: each lookup and render event carries the hash of the output it describes
    lookup_events = [event for event in events if event["detail"]["action"] == "lookup"]
    assert all(event_matches_output(event, output) for event, output in zip(lookup_events, lookups))
    assert not event_matches_output(lookup_events[0], lookups[1])


def test_events_hold_no_text_no_gene_no_case_reference(tmp_path):
    from genoarch_casebook.worked_example import run_5c

    log, trail = make_trail(tmp_path)
    ledger = new_ledger(audit=trail)
    entry = add_hypothesis(ledger, 1)
    for output in run_5c():
        trail.lookup(output)
    dump = repr(log.events())
    for secret in ("SYNGENE_1", "SYN-COMPOUND-01", entry["case_ref"], "SYN-PUB-002", "SYN:0011"):
        assert secret not in dump
    append_event = next(event for event in log.events() if event["detail"]["action"] == "append")
    assert set(append_event["detail"]) == {"action", "entry_kind", "entry_id", "seq", "entry_hash"}


def test_trail_issues_sees_a_missing_or_changed_append_event_and_a_broken_chain(tmp_path):
    log, trail = make_trail(tmp_path)
    ledger = new_ledger(audit=trail)
    add_hypothesis(ledger, 1)
    add_hypothesis(ledger, 2)
    events = log.events()
    assert trail_issues(events[:1], ledger_entries=ledger.entries) == ["1 append events for 2 ledger entries"]
    changed = [dict(item) for item in ledger.entries]
    changed[1] = dict(changed[1], entry_hash="sha256:" + "1" * 64)
    assert any("does not match" in issue for issue in trail_issues(events, ledger_entries=changed))
    tampered = [dict(event) for event in events]
    tampered[0] = dict(tampered[0], stage="elsewhere")
    assert trail_issues(tampered) == ["the provenance chain does not verify"]


def test_unregistered_action_is_reported(tmp_path):
    log = ProvenanceLog(tmp_path / "audit.jsonl")
    log.append("stage_succeeded", run_id="run_test", at="2026-12-23T12:00:00Z", stage="case_lookup", detail={"action": "export"})
    assert trail_issues(log.events()) == ["event 1 has an unregistered action"]


def test_review_after_repeated_refusals_is_a_parameter(tmp_path):
    _, off = make_trail(tmp_path)
    off.refusal({"action": "refusal", "stage": "S17", "rule_id": "S17F-LINT", "ids": ["diagnosis_claim"]})
    assert off.refusals == 1 and off.review_required is False  # no number configured: never required (V04 SG-3 number not read)
    _, on = make_trail(tmp_path / "second", review_after_refusals=2)
    event = {"action": "refusal", "stage": "S17", "rule_id": "S17F-LINT", "ids": ["diagnosis_claim"]}
    on.refusal(event)
    assert on.review_required is False
    on.refusal(event)
    assert on.review_required is True


def test_audit_negative_rules(tmp_path):
    log, trail = make_trail(tmp_path)
    with pytest.raises(ValueError):
        AuditTrail(log.append, run_id="r", clock=StepClock(), review_after_refusals=0)
    with pytest.raises(ValueError):
        AuditTrail(log.append, run_id="r", clock=StepClock(), review_after_refusals=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):  # free text in a refusal event is refused
        trail.refusal({"action": "refusal", "stage": "S17", "rule_id": "S17F-LINT", "ids": ["a free text sentence"]})
    with pytest.raises(ValueError):
        trail.refusal({"action": "lookup", "stage": "S17", "rule_id": "S17F-LINT", "ids": []})
    assert trail.refusals == 0 and log.count == 0


def test_step_clock_reads_nothing_from_the_machine():
    clock = StepClock()
    assert [clock(), clock(), clock()] == ["2026-12-23T12:00:00Z", "2026-12-23T12:00:01Z", "2026-12-23T12:00:02Z"]
    assert StepClock(61)() == "2026-12-23T12:01:01Z"


def test_rule_violation_is_a_casebook_error():
    with pytest.raises(CasebookError):
        raise RuleViolation("X-00", "message")


# ---------------------------------------------------------------- parity with the stored 8i examples


def test_the_replayed_ledger_gives_the_stored_summary_csv_and_refusal():
    from genoarch_casebook.worked_example import refused_record

    ledger = build_8i()
    mine = summarize(ledger.entries, ledger_pin=ledger_pin(), knowledge_asof=KNOWLEDGE_ASOF, csv_name="8i_counts.synthetic.csv")  # the example's file name
    stored = rename_key(spec_example("8i_summary.synthetic.json"), "hypothesis_key", "hypothesis_hash")  # the example's field name is hypothesis_key
    assert without_hashes(mine) == without_hashes(stored)
    original_names = rename_key(mine, "hypothesis_hash", "hypothesis_key")
    stored_original = rename_key(stored, "hypothesis_hash", "hypothesis_key")
    assert (
        reference_hash(dict(original_names, pins=stored_original["pins"])) == stored_original["output_hash"]
    )  # equal content, same hash under the example's scheme
    assert csv_text(mine["counts"]) == (TEST_GOLDEN / "spec" / "8i_counts.synthetic.csv").read_text(encoding="utf-8")
    assert mine["csv"]["suppressed_cells"] == stored["csv"]["suppressed_cells"] == 8
    refusal, expected = refused_record(), spec_example("8i_refused.synthetic.json")
    assert without_hashes(refusal) == without_hashes(expected) and refusal["entry"] is None
    assert reference_hash(dict(refusal, pins=expected["pins"])) == expected["output_hash"]


def test_the_replay_matches_the_examples_hypothesis_identifiers_and_counts():
    from genoarch_casebook.worked_example import EXAMPLES_DIR, FILES_8I, read_json

    raw = read_json(EXAMPLES_DIR / FILES_8I)
    ledger = build_8i()
    effective = {entry["entry_id"]: entry for entry in ledger.effective()}
    for stored in raw["entries"]:
        if stored["kind"] == "hypothesis" and stored["state"] == "active":
            assert effective[stored["entry_id"]]["hypothesis_hash"] == stored["hypothesis_hash"]  # the identifier recipe equals the example generator's
    assert len(ledger) == 44 and ledger.verify() == [] and count_entries(ledger.entries)["n_active_hypotheses"] == 19
