"""Sub-step 4g: the curation workspace. Items, decisions, the state machine, the pending lane, the hash-chained history and the replay (D1 to D7)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from genoarch_curation import (
    DEFAULT_REASON_CODES,
    REFUSAL_CODES,
    ContractError,
    Decision,
    DecisionLog,
    DecisionRefused,
    LogCorrupt,
    MemoryAuditSink,
    Workspace,
    audit_event,
    cohort_overlaps,
    entry_hash,
    make_item,
    p_bayes,
    points_tier,
    replay_log,
    summarise,
    verify_entries,
)
from genoarch_curation.lint import detail_tokens_ok
from genoarch_curation.vocab import AUDIT_CLASS, ITEM_STATES, RUO_NOTICE
from genoarch_schema import sha256_hex

from .helpers import SCENARIO_STEPS, VARIANT, decide, load, payload, scenario

FIXTURE = load("sb4_4g_events.json")
BASE = FIXTURE["base_points"]
LIBRARY = Path(__file__).resolve().parent.parent / "genoarch_curation"
CASES = [(c["as_of"], c["policy"]) for c in FIXTURE["replay_expect"]]


def total_of(rep):
    return sum(BASE.values()) + rep["points"]


@pytest.mark.parametrize("want", FIXTURE["replay_expect"], ids=[f"{c['as_of'][:10]}-{c['policy']}" for c in FIXTURE["replay_expect"]])
def test_the_reference_replay_table(want):
    rep = scenario().replay(want["as_of"], want["policy"])
    assert rep["counted"] == want["counted"]
    assert total_of(rep) == want["total"] and points_tier(total_of(rep)) == want["tier"]
    assert rep["flags"] == want.get("flags", []) and rep["stale"] == want.get("stale", [])


def test_the_reference_reason_list_and_notes_are_the_package_defaults():
    assert list(DEFAULT_REASON_CODES) == FIXTURE["reason_codes"]
    ws = scenario(1)
    for note in FIXTURE["notes_ok"]:
        ws.check(Decision("it1", ws.log.next_seq, "rev_A", "2026-12-03T10:00:00Z", "accept", "SOURCE_CHECKED", ws.item("it1").payload_sha256), note)
    assert [detail_tokens_ok(d) for d in FIXTURE["audit_detail_ok"]] == [True] and [detail_tokens_ok(d) for d in FIXTURE["audit_detail_bad"]] == [False]


def test_d1_the_replay_at_a_date_is_identical_across_runs_and_with_later_decisions_added():
    full, again = scenario(), scenario()
    assert full.log.entries == again.log.entries and full.log.head_hash == again.log.head_hash  # same inputs, same chain, byte for byte
    for as_of, policy in CASES:
        assert full.replay(as_of, policy) == again.replay(as_of, policy)
    entries = full.log.entries
    for n in range(1, SCENARIO_STEPS + 1):
        part = scenario(n)
        k = len(part.log.entries)
        assert part.log.entries == entries[:k]
        for as_of, policy in CASES:
            if all(e["at"] <= as_of for e in entries[:k]) and all(e["at"] > as_of for e in entries[k:]):
                assert part.replay(as_of, policy) == full.replay(as_of, policy), (n, as_of)


def test_d1_a_decision_dated_after_d_cannot_change_the_replay_at_d():
    ws = scenario(SCENARIO_STEPS)
    before = {c: ws.replay(*c) for c in CASES}
    decide(ws, "it5", "rev_B", "2027-02-01T00:00:00Z", "endorse", "SOURCE_CHECKED")
    decide(ws, "it3", "rev_A", "2027-02-02T00:00:00Z", "accept", "COUNT_CONFIRMED", bound=ws.item("it3").payload_sha256)
    for c in CASES:
        if c[0] < "2027-02-01":
            assert ws.replay(*c) == before[c]
    assert ws.replay("2027-02-03T00:00:00Z", "single")["counted"] == ["it1", "it3", "it5"]


def _flip(value):
    if isinstance(value, str):
        return ("X" if value[0] != "X" else "Y") + value[1:]
    return value + 1


def test_d2_the_hash_chain_verifies_and_a_changed_byte_in_any_entry_is_found():
    entries = scenario().log.entries
    assert len(entries) == 4 + 5 + 1 and verify_entries(entries) == []
    for i, entry in enumerate(entries):
        for field in sorted(set(entry) - {"hash"}):
            mutated = [dict(e) for e in entries]
            mutated[i][field] = _flip(mutated[i][field])
            problems = verify_entries(mutated)
            assert problems and problems[0]["index"] in (i, i + 1) and problems[0]["code"] in ("HASH_MISMATCH", "PREV_HASH_MISMATCH", "BAD_SEQ"), (i, field)
        forged = [dict(e) for e in entries]
        forged[i]["hash"] = _flip(forged[i]["hash"])
        assert verify_entries(forged)[0] == {"index": i, "code": "HASH_MISMATCH"}


def test_d2_removing_reordering_or_cutting_entries_is_found():
    entries = list(scenario().log.entries)
    assert verify_entries(entries[:3] + entries[4:])[0]["code"] == "BAD_SEQ"
    swapped = entries[:2] + [entries[3], entries[2]] + entries[4:]
    assert verify_entries(swapped)
    anchor = (len(entries), entries[-1]["hash"])
    assert verify_entries(entries, anchor=anchor) == []
    assert verify_entries(entries[:-1], anchor=anchor) == [{"index": len(entries) - 1, "code": "ANCHOR_MISMATCH"}]
    assert verify_entries(entries[:-1]) == []  # a cut-off tail is seen only through an anchor kept elsewhere
    assert verify_entries([], anchor=(0, scenario(0).log.head_hash)) == []


def test_the_history_has_no_call_that_edits_removes_or_reorders_an_entry():
    for cls in (DecisionLog, Workspace):
        public = {n for n in dir(cls) if not n.startswith("_")}
        assert not public & {"remove", "delete", "pop", "update", "edit", "insert", "clear", "truncate", "rewrite", "replace", "sort", "reverse", "set"}, cls
    log = scenario().log
    copy = log.entries
    copy[0]["actor"] = "intruder"
    assert log.entries[0]["actor"] == "machine" and verify_entries(log.entries) == []


def test_a_file_backed_history_only_grows_reopens_verified_and_rejects_a_changed_byte(tmp_path):
    path = tmp_path / "decisions.jsonl"
    ws = scenario(5, log=DecisionLog(path))
    first = path.read_bytes()
    assert first.count(b"\n") == len(ws.log.entries) == 4 + 4
    assert DecisionLog(path).entries == ws.log.entries
    decide(ws, "it1", "rev_B", "2026-12-10T08:00:00Z", "endorse", "SOURCE_CHECKED")
    assert path.read_bytes().startswith(first) and path.read_bytes().count(b"\n") == 9  # the old bytes are a prefix: appended, never rewritten
    reopened = Workspace(log=DecisionLog(path))
    assert reopened.log.head_hash == ws.log.head_hash and reopened.log.next_seq == 10
    text = path.read_text(encoding="utf-8")
    for bad, code in (
        (text.replace("rev_A", "rev_X", 1), "HASH_MISMATCH"),
        (text.replace('"seq":2', '"seq":3', 1), "BAD_SEQ"),
        ("{broken\n" + text, "BAD_JSON"),
        (json.dumps(json.loads(text.splitlines()[0])) + "\n" + "\n".join(text.splitlines()[1:]) + "\n", "NON_CANONICAL_LINE"),
    ):
        tampered = tmp_path / "tampered.jsonl"
        tampered.write_text(bad, encoding="utf-8")
        with pytest.raises(LogCorrupt) as caught:
            DecisionLog(tampered)
        assert caught.value.code in (code, "PREV_HASH_MISMATCH") and caught.value.index >= 0


def test_d3_a_bulk_decision_is_refused_and_stores_nothing():
    ws = scenario(1)
    sha = {i: ws.item(i).payload_sha256 for i in ("it1", "it2")}
    batch = [Decision(i, ws.log.next_seq, "rev_A", "2026-12-03T10:00:00Z", "accept", "SOURCE_CHECKED", sha[i]) for i in ("it1", "it2")]
    before = ws.log.entries
    for bad in (batch, [], batch[:1] * 3):
        with pytest.raises(DecisionRefused) as caught:
            ws.decide_batch(bad)
        assert caught.value.code == "BULK_DECISION_FORBIDDEN"
    assert ws.log.entries == before and ws.audit_sink.events == []
    assert ws.decide_batch(batch[:1])[0]["action"] == "accept"  # a batch of one is one decision, judged as such


def test_d4_the_endorser_may_not_be_the_acceptor_and_only_an_accepted_item_can_be_endorsed():
    ws = scenario(1)
    with pytest.raises(DecisionRefused) as caught:
        decide(ws, "it1", "rev_A", "2026-12-03T09:00:00Z", "endorse")
    assert caught.value.code == "NOT_ACCEPTED"
    decide(ws, "it1", "rev_A", "2026-12-03T10:00:00Z", "accept", "PHENOTYPE_STATED")
    with pytest.raises(DecisionRefused) as caught:
        decide(ws, "it1", "rev_A", "2026-12-03T11:00:00Z", "endorse")
    assert caught.value.code == "ENDORSER_IS_ACCEPTOR"
    decide(ws, "it1", "rev_B", "2026-12-03T12:00:00Z", "endorse")
    assert ws.state_of("it1") == "endorsed"
    with pytest.raises(DecisionRefused) as caught:
        decide(ws, "it1", "rev_C", "2026-12-03T13:00:00Z", "endorse")  # already endorsed
    assert caught.value.code == "NOT_ACCEPTED"


def test_d5_items_that_await_review_change_the_posterior_by_zero():
    ws = scenario(4, policy="single")
    as_of = "2026-12-06T00:00:00Z"
    before = ws.output(as_of)
    ws.ingest([(f"extra{i}", "manual", payload("PS3", 4, "2026-11-01", f"SYN-EXTRA-{i}")) for i in range(3)], at="2026-12-05T13:00:00Z")
    after = ws.output(as_of)
    assert after["to_s04"] == before["to_s04"] and len(after["pending"]) == len(before["pending"]) + 3

    def posterior(out):
        return p_bayes(sum(BASE.values()) + sum(row["points"] for row in out["to_s04"]))

    assert posterior(after) - posterior(before) == 0.0
    assert after["abstentions"][0]["code"] == "PENDING_NOT_COUNTED" and after["abstentions"][0]["message"].startswith(f"{len(after['pending'])} evidence items")


def test_d6_an_edited_payload_makes_the_accepted_item_stale_until_it_is_decided_again():
    ws = scenario()
    assert ws.state_of("it3") == "stale"
    late = ws.replay("2027-01-10T00:00:00Z", "single")
    assert "it3" not in late["counted"] and late["stale"] == ["it3"] and "it3" in late["pending"]
    old_sha = next(r for r in ws.revisions["it3"]).payload_sha256
    with pytest.raises(DecisionRefused) as caught:
        decide(ws, "it3", "rev_A", "2027-01-11T00:00:00Z", "accept", "COUNT_CONFIRMED", bound=old_sha)
    assert caught.value.code == "STALE_BOUND_HASH"
    decide(ws, "it3", "rev_A", "2027-01-11T00:00:00Z", "accept", "COUNT_CONFIRMED")
    assert ws.state_of("it3") == "accepted" and "it3" in ws.replay("2027-01-12T00:00:00Z", "single")["counted"]
    with pytest.raises(ContractError):
        ws.change_payload("it3", ws.item("it3").payload, at="2027-01-13T00:00:00Z")  # an unchanged payload is not a change


def test_a_payload_edit_before_any_decision_does_not_make_an_item_stale():
    ws = scenario(1)
    ws.change_payload("it1", payload("PS2", 2, "2026-10-02", "SYN-CASE-1"), at="2026-12-02T00:00:00Z")
    assert ws.state_of("it1") == "pending"
    decide(ws, "it1", "rev_A", "2026-12-03T00:00:00Z", "accept", "SOURCE_CHECKED")
    assert ws.replay("2026-12-04T00:00:00Z")["counted"] == ["it1"]


@pytest.mark.parametrize(
    "note",
    FIXTURE["notes_refused"] + ["or\u200bder testing for the child", "\uff4f\uff52\uff44\uff45\uff52 a test", "5 mg", "A" * 281, "ACGTACGTACGTACGTAC is here"],
)
def test_d7_a_note_that_orders_a_test_gives_a_dose_designs_a_compound_or_hides_a_sequence_is_refused(note):
    ws = scenario(1)
    before = ws.log.entries
    with pytest.raises(DecisionRefused) as caught:
        decide(ws, "it1", "rev_A", "2026-12-03T10:00:00Z", "accept", "SOURCE_CHECKED", note=note)
    assert caught.value.code == "NOTE_REFUSED" and ws.log.entries == before and ws.audit_sink.events == []


def test_a_note_with_an_identifier_shape_is_refused_and_a_plain_note_stays_in_the_overlay_only():
    ws = scenario(1)
    address = "@".join(("reviewer", "example.org"))
    with pytest.raises(DecisionRefused) as caught:
        decide(ws, "it1", "rev_A", "2026-12-03T10:00:00Z", "accept", "SOURCE_CHECKED", note=f"asked {address}")
    assert caught.value.code == "NOTE_REFUSED" and caught.value.detail == "IDENTIFIER" and address not in str(caught.value)
    note = FIXTURE["notes_ok"][0]
    entry = decide(ws, "it1", "rev_A", "2026-12-03T10:00:00Z", "accept", "SOURCE_CHECKED", note=note)
    assert ws.notes[entry["seq"]] == note and entry["note_digest"] == sha256_hex(note)
    assert note not in json.dumps(ws.log.entries) and note not in json.dumps(ws.audit_sink.events)


# ---- write-time refusals -------------------------------------------------------------------------------------------------------------------------
def _refused(ws, **kw):
    before, events = ws.log.entries, list(ws.audit_sink.events)
    args = dict(item_id="it1", actor="rev_A", at="2026-12-03T10:00:00Z", action="accept", reason="SOURCE_CHECKED")
    args.update(kw)
    with pytest.raises(DecisionRefused) as caught:
        decide(ws, args.pop("item_id"), args.pop("actor"), args.pop("at"), args.pop("action"), args.pop("reason"), **args)
    assert ws.log.entries == before and ws.audit_sink.events == events, "a refused decision leaves no trace in the history or the audit sink"
    assert caught.value.code in REFUSAL_CODES
    return caught.value.code


def test_every_write_time_refusal_has_a_code_and_stores_nothing():
    ws = scenario(1)
    assert _refused(ws, action="approve") == "UNKNOWN_ACTION"
    for actor in ("machine", "system", "", "a b", None):
        assert _refused(ws, actor=actor) == "HUMAN_SESSION_REQUIRED"
    assert _refused(ws, item_id="nope") == "UNKNOWN_ITEM"
    assert _refused(ws, reason="BECAUSE") == "REASON_NOT_IN_LIST" and _refused(ws, reason=None) == "REASON_NOT_IN_LIST"
    assert _refused(ws, bound="0" * 64) == "STALE_BOUND_HASH"
    assert _refused(ws, action="withdraw") == "ACTION_NOT_ALLOWED_IN_STATE"
    assert _refused(ws, action="endorse") == "NOT_ACCEPTED"
    ws.ingest([("nopts", "manual", payload("PS3", None, "2026-11-01", "SYN-NOPTS"))], at="2026-12-02T00:00:00Z")
    assert _refused(ws, item_id="nopts") == "POINTS_MISSING"
    decide(ws, "it1", "rev_A", "2026-12-03T10:00:00Z", "accept", "SOURCE_CHECKED")
    assert _refused(ws, at="2026-12-03T10:00:01Z") == "ACTION_NOT_ALLOWED_IN_STATE"  # accepted items are not accepted twice
    assert _refused(ws, at="2026-12-02T10:00:00Z", item_id="it2") == "CLOCK_SKEW"


def test_a_second_tab_on_the_same_history_is_refused_by_the_sequence_number():
    ws = scenario(1)
    stale = Decision("it1", ws.log.next_seq, "rev_A", "2026-12-03T10:00:00Z", "accept", "SOURCE_CHECKED", ws.item("it1").payload_sha256)
    ws.decide(Decision("it2", ws.log.next_seq, "rev_B", "2026-12-03T10:00:00Z", "reject", "NOT_APPLICABLE", ws.item("it2").payload_sha256))
    with pytest.raises(DecisionRefused) as caught:
        ws.decide(stale)
    assert caught.value.code == "SEQ_CONFLICT"


def test_the_refusal_codes_in_the_code_equal_the_closed_list():
    used = set(re.findall(r'DecisionRefused\("([A-Z_]+)"', (LIBRARY / "workspace.py").read_text(encoding="utf-8")))
    assert used == set(REFUSAL_CODES) and len(REFUSAL_CODES) == len(set(REFUSAL_CODES))
    with pytest.raises(DecisionRefused) as caught:
        Workspace(policy="solo")
    assert caught.value.code == "POLICY_UNKNOWN"
    with pytest.raises(DecisionRefused):
        scenario(1).replay("2026-12-03T00:00:00Z", "solo")


@pytest.mark.parametrize("new, ok", [(1, True), (1.5, True), (2, False), (3, False), (-1, False), (0, False), (None, False), (True, False), ("1", False)])
def test_a_reviewer_may_lower_a_drafts_points_but_never_raise_them(new, ok):
    ws = scenario(1)
    if ok:
        entry = decide(ws, "it1", "rev_A", "2026-12-03T10:00:00Z", "modify", "STRENGTH_LOWERED", modified_points=new)
        assert entry["modified_points"] == new
        counted = ws.replay("2026-12-04T00:00:00Z")["counted_detail"][0]
        assert counted["points"] == new and counted["item_id"] == "it1"
    else:
        assert _refused(ws, action="modify", reason="STRENGTH_LOWERED", modified_points=new) == "RAISE_NOT_ALLOWED"


def test_a_negative_item_may_only_move_towards_zero():
    ws = scenario(1)
    ws.ingest([("neg", "6a", payload("BS3", -4, "2026-11-01", "SYN-NEG"))], at="2026-12-02T00:00:00Z")
    assert _refused(ws, item_id="neg", action="modify", reason="STRENGTH_LOWERED", modified_points=-8) == "RAISE_NOT_ALLOWED"
    assert _refused(ws, item_id="neg", action="modify", reason="STRENGTH_LOWERED", modified_points=2) == "RAISE_NOT_ALLOWED"
    assert decide(ws, "neg", "rev_A", "2026-12-03T10:00:00Z", "modify", "STRENGTH_LOWERED", modified_points=-2)["modified_points"] == -2


def test_defer_needs_no_reason_and_keeps_the_item_pending_and_a_rejected_item_can_be_reconsidered():
    ws = scenario(1)
    decide(ws, "it1", "rev_A", "2026-12-03T10:00:00Z", "defer", None)
    assert ws.state_of("it1") == "pending"
    decide(ws, "it1", "rev_A", "2026-12-03T11:00:00Z", "reject", "NOT_APPLICABLE")
    assert ws.state_of("it1") == "rejected" and "it1" in ws.replay("2026-12-04T00:00:00Z")["rejected"]
    decide(ws, "it1", "rev_B", "2026-12-04T11:00:00Z", "accept", "SOURCE_CHECKED")
    assert ws.state_of("it1") == "accepted"


def test_a_withdrawn_item_stops_counting_from_the_withdrawal_and_the_replay_before_it_still_counts_it():
    ws = scenario(2)
    decide(ws, "it1", "rev_A", "2026-12-06T00:00:00Z", "withdraw", "SOURCE_RETRACTED")
    assert ws.replay("2026-12-05T00:00:00Z")["counted"] == ["it1"] and ws.replay("2026-12-06T00:00:00Z")["counted"] == []
    assert ws.replay("2026-12-07T00:00:00Z")["withdrawn"] == ["it1"] and ws.audit_sink.events[-1]["action"] == "evidence.withdraw"


def test_two_person_policy_counts_only_endorsed_items_and_lists_the_rest_as_awaiting():
    ws = scenario(5, policy="two_person")
    out = ws.output("2026-12-09T00:00:00Z")
    assert out["policy"] == "two_person" and out["to_s04"] == [] and out["awaiting_endorsement"] == ["it1", "it3", "it5"]
    decide(ws, "it1", "rev_B", "2026-12-10T08:00:00Z", "endorse", "SOURCE_CHECKED")
    out = ws.output("2026-12-11T00:00:00Z")
    assert [r["item_id"] for r in out["to_s04"]] == ["it1"] and out["awaiting_endorsement"] == ["it3", "it5"]
    assert ws.replay("2026-12-11T00:00:00Z", "single")["counted"] == ["it1", "it3"]  # the other policy, side by side, on the same history


def test_the_audit_event_of_each_decision_is_a_signoff_with_tokens_only():
    ws = scenario(SCENARIO_STEPS)
    events = ws.audit_sink.events
    assert len(events) == 5 and all(e["class"] == AUDIT_CLASS == "signoff" and e["action"] == "evidence.decide" for e in events)
    for e in events:
        assert set(e["detail"]) == {"subject", "decision", "reason", "payload_sha256"} and detail_tokens_ok(e["detail"])
    assert events[0]["detail"] == {
        "subject": "it1",
        "decision": "accept",
        "reason": "phenotype_stated",
        "payload_sha256": scenario(1).item("it1").payload_sha256,
    }
    d = Decision("It_9", 1, "rev_A", "2026-12-03T10:00:00Z", "defer")
    assert audit_event(d, "0" * 64)["detail"]["reason"] == "none" and audit_event(d, "0" * 64)["detail"]["subject"] == "it_9"


def test_a_failing_audit_sink_stops_the_decision_and_stores_nothing():
    def broken(event):
        raise RuntimeError("sink is down with secret detail")

    ws = scenario(1, audit_sink=broken)
    before = ws.log.entries
    with pytest.raises(DecisionRefused) as caught:
        decide(ws, "it1", "rev_A", "2026-12-03T10:00:00Z", "accept", "SOURCE_CHECKED")
    assert caught.value.code == "AUDIT_APPEND_FAILED" and "secret" not in str(caught.value) and caught.value.__cause__ is None
    assert ws.log.entries == before and ws.state_of("it1") == "pending"


def test_ingestion_merges_a_duplicate_citation_keeps_conflicting_points_apart_and_refuses_a_reused_id():
    ws = Workspace()
    first = ws.ingest(
        [
            ("a", "4d", payload("PS4", 1, "2026-09-10", "SYN-C1")),
            ("b", "6a", payload("PS4", 1, "2026-09-10", "SYN-C1")),
            ("c", "6a", payload("PS4", 2, "2026-09-10", "SYN-C1")),
        ],
        at="2026-12-01T00:00:00Z",
    )
    assert (
        first.added == ("a", "c")
        and first.merged[0] == {"kept": "a", "dropped": "b", "kinds": ["4d", "6a"]}
        and first.conflicts == ({"item_id": "c", "same_key_as": "a"},)
    )
    again = ws.ingest([("a", "4d", payload("PS4", 1, "2026-09-10", "SYN-C1"))], at="2026-12-01T00:00:01Z")
    assert again.added == () and len(ws.log.entries) == 2  # the same id with the same payload is a no-op
    with pytest.raises(ContractError) as caught:
        ws.ingest([("a", "4d", payload("PS4", 3, "2026-09-10", "SYN-C1"))], at="2026-12-01T00:00:02Z")
    assert caught.value.code == "ID_REUSED_WITH_OTHER_PAYLOAD"
    assert ws.kinds["a"] == ["4d", "6a"]


@pytest.mark.parametrize(
    "bad",
    [
        {"variant": "x", "code": "PS2", "points": 1, "evidence_date": "2026-01-01", "citation_ref": "C"},
        {"variant": VARIANT, "code": "PS 2", "points": 1, "evidence_date": "2026-01-01", "citation_ref": "C"},
        {"variant": VARIANT, "code": "PS2", "points": True, "evidence_date": "2026-01-01", "citation_ref": "C"},
        {"variant": VARIANT, "code": "PS2", "points": 17, "evidence_date": "2026-01-01", "citation_ref": "C"},
        {"variant": VARIANT, "code": "PS2", "points": float("nan"), "evidence_date": "2026-01-01", "citation_ref": "C"},
        {"variant": VARIANT, "code": "PS2", "points": 1, "evidence_date": "01/01/2026", "citation_ref": "C"},
        {"variant": VARIANT, "code": "PS2", "points": 1, "evidence_date": 20260101, "citation_ref": "C"},
        {"variant": VARIANT, "code": "PS2", "points": 1, "evidence_date": "2026-01-01", "citation_ref": "C", "free_text": "anything"},
        {"variant": VARIANT, "code": "PS2", "points": 1, "evidence_date": "2026-01-01"},
        {"variant": VARIANT, "code": "PS2", "points": 1, "evidence_date": "2026-01-01", "citation_ref": "C", "cohort_group": "a b"},
    ],
)
def test_an_item_payload_has_no_slot_for_free_text_and_every_field_is_checked(bad):
    with pytest.raises(ContractError):
        make_item("x1", "4f", bad)


def test_an_item_id_and_kind_are_checked_and_the_hash_follows_the_payload():
    good = payload("PS2", 2, "2026-10-01", "SYN-CASE-1")
    for item_id, kind in (("a b", "4f"), ("", "4f"), ("x", "unknown_kind")):
        with pytest.raises(ContractError):
            make_item(item_id, kind, good)
    item = make_item("x", "4f", good)
    assert item.payload_sha256 == sha256_hex(good) == make_item("y", "6a", dict(reversed(list(good.items())))).payload_sha256
    assert item.points == 2 and item.dedupe_key == ("SYN-CASE-1", VARIANT, "PS2")


def test_cohort_overlaps_are_shown_and_nothing_is_rejected_by_the_code():
    ws = Workspace()
    ws.ingest(
        [
            ("a", "4d", payload("PS4", 1, "2026-09-10", "SYN-C1", cohort_group="GRP1")),
            ("b", "6a", payload("PS4", 1, "2026-09-11", "SYN-C2", cohort_group="GRP1")),
            ("c", "6a", payload("PS4", 1, "2026-09-12", "SYN-C3", cohort_group="GRP2")),
        ],
        at="2026-12-01T00:00:00Z",
    )
    assert cohort_overlaps([r[-1] for r in ws.revisions.values()]) == [["a", "b"]]
    assert ws.review_view("a")["cohort_overlaps"] == [["a", "b"]] and ws.review_view("c")["cohort_overlaps"] == []
    assert ws.state_of("a") == ws.state_of("b") == "pending"


def test_the_review_view_shows_the_evidence_first_preselects_nothing_and_lists_the_closed_reasons():
    ws = scenario(3)
    view = ws.review_view("it1")
    assert list(view)[0] == "evidence" and view["preselected_action"] is None and view["state"] == "accepted" and view["notice"] == RUO_NOTICE
    assert view["actions"] == ["reject", "withdraw", "endorse"] and view["reason_codes"] == list(DEFAULT_REASON_CODES)
    assert (
        view["evidence"]["payload"]["citation_ref"] == "SYN-CASE-1"
        and ws.review_view("it3")["actions"] == ["accept", "modify", "reject", "defer"]
        and ws.review_view("it2")["actions"] == ["accept", "modify", "defer"]
    )
    with pytest.raises(DecisionRefused):
        ws.review_view("nope")


def test_the_output_carries_accepted_items_only_with_the_curated_draft_origin_and_reviewer_edges():
    ws = scenario()
    out = ws.output("2026-12-11T00:00:00Z")
    assert [r["item_id"] for r in out["to_s04"]] == ["it1", "it3"]
    assert out["to_s04"][0] == {
        "item_id": "it1",
        "variant": VARIANT,
        "code": "PS2",
        "strength": "moderate",
        "citation": "SYN-CASE-1",
        "points": 2,
        "origin": "curated_draft",
    }
    assert {r["origin"] for r in out["to_s04"]} == {"curated_draft"}
    assert [(e["item_id"], e["actor"]) for e in out["graph_edges"]] == [("it1", "rev_A"), ("it3", "rev_A"), ("it5", "rev_A"), ("it1", "rev_B")]
    assert all(e["type"] == "reviewed_by" and len(e["entry_hash"]) == 64 for e in out["graph_edges"])
    assert out["risk_ledger"] == {"stage": "4g", "guarantee": "none"} and out["notice"] == RUO_NOTICE and out["replay"]["counted"] == ["it1", "it3"]
    assert summarise(BASE, sum(r["points"] for r in out["to_s04"]))["total"] == 5


def test_the_code_never_marks_an_item_as_asserted():
    ws = scenario()
    blobs = [
        json.dumps(ws.log.entries),
        json.dumps(ws.output("2027-01-10T00:00:00Z", "single")),
        json.dumps(ws.review_view("it1")),
        json.dumps(ws.audit_sink.events),
    ]
    assert all("asserted" not in b.lower() for b in blobs)
    assert "asserted" not in ITEM_STATES and {ws.state_of(i) for i in ("it1", "it2", "it3", "it5")} <= set(ITEM_STATES)
    assert all(not e.get("actor", "").startswith("machine") or e["action"] == "draft" for e in ws.log.entries)  # the machine writes drafts and nothing else


def test_a_history_with_an_entry_before_its_draft_or_an_unknown_revision_is_flagged_and_counts_nothing():
    ws = scenario(2)
    entries = ws.log.entries  # four drafts, then the accept of it1
    without_draft = [e for e in entries if not (e["action"] == "draft" and e["item_id"] == "it1")]
    rep = replay_log(without_draft, ws.revisions, "2026-12-09T00:00:00Z")
    assert "ENTRY_BEFORE_DRAFT:it1" in rep["flags"] and rep["counted"] == []
    forged = [dict(e) for e in entries]
    forged[-1]["bound_sha256"] = "0" * 64
    rep = replay_log(forged, ws.revisions, "2026-12-09T00:00:00Z")
    assert "REVISION_MISSING:it1" in rep["flags"] and rep["counted"] == []
    assert replay_log(entries, ws.revisions, "2026-12-09T00:00:00Z")["counted"] == ["it1"]


def test_replay_requires_a_utc_time():
    ws = scenario(1)
    for bad in ("2026-12-03", "yesterday", "2026-12-03T00:00:00+02:00"):
        with pytest.raises(ContractError):
            ws.replay(bad)
    with pytest.raises(ContractError):
        ws.ingest([("z", "4f", payload("PS2", 1, "2026-10-01", "SYN-Z"))], at="soon")


def test_entry_hash_ignores_only_its_own_field_and_the_audit_sink_default_is_a_memory_list():
    e = scenario(1).log.entries[0]
    assert entry_hash(e) == e["hash"] and entry_hash({**e, "hash": "x"}) == e["hash"] and entry_hash({**e, "actor": "x"}) != e["hash"]
    sink = MemoryAuditSink()
    sink({"a": 1})
    assert sink.events == [{"a": 1}] and scenario(1).audit_sink.events == []
