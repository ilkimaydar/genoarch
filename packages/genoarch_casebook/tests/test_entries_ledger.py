"""Tests of the typed entries (entries.py) and of the append-only ledger (ledger.py): every rule has a negative test."""

from __future__ import annotations

import hashlib
import json

import pytest
from genoarch_casebook import (
    ZERO_HASH,
    CandidateEntry,
    ChainBroken,
    HypothesisEntry,
    KeyParts,
    Ledger,
    LedgerAnchor,
    LedgerRefused,
    OutcomeEntry,
    Receipt,
    SourceRef,
    compute_entry_hash,
    effective_entries,
    parse_entry,
    timeline_of,
    verify_chain,
)
from genoarch_casebook.entries import seal
from genoarch_casebook.worked_example import ledger_pin
from pydantic import ValidationError

from .helpers import DOSSIER, OTHER_DOSSIER, add_hypothesis, new_ledger, parts, refused

SRC = {"type": "NCT", "id": "SYN-NCT-0001"}


def outcome(ledger, hypothesis_hash, n=1, *, event_date="2025-09-01", recorded_at="2025-09-02", kind="trial_result", result="met_endpoint", **extra):
    return ledger.record_outcome(
        entry_id=f"o{n:02d}",
        hypothesis_hash=hypothesis_hash,
        outcome_kind=kind,
        result=result,
        source=SRC,
        event_date=event_date,
        recorded_at=recorded_at,
        **extra,
    )


# ---------------------------------------------------------------- key parts, source, receipt


def test_key_parts_digest_is_the_hash_of_the_five_fields_joined_by_a_bar():
    value = KeyParts(**parts(1))
    expected = hashlib.sha256("S11|SYNGENE_1|retrieval:candidate|SYN-COMPOUND-01|synthetic_registry".encode()).hexdigest()
    assert value.digest() == expected and len(expected) == 64


def test_key_parts_negative_rules_e01_e02():
    with refused("E-01"):
        KeyParts(**dict(parts(1), subject="has space"))
    with refused("E-01"):
        KeyParts(**dict(parts(1), subject="a|b"))  # a bar would let two keys collide
    with refused("E-02") as info:
        KeyParts(**dict(parts(1), subject="mrn:12345678"))
    assert "12345678" not in str(info.value)  # the refused value is never echoed
    with pytest.raises(ValidationError):
        KeyParts(**dict(parts(1), free_text="x"))  # closed model


def test_source_ref_negative_rules_e03_and_e01():
    assert SourceRef(type="PMID", id="SYN-PMID-1").type == "PMID"
    with refused("E-03"):
        SourceRef(type="BLOG", id="x1")
    with refused("E-01"):
        SourceRef(type="NCT", id="not a token")


def test_receipt_negative_rules_e04_e05():
    assert Receipt(purge_receipt_id="pr_001", prior_entry_hash="sha256:" + "0" * 64)
    with refused("E-04"):
        Receipt(purge_receipt_id="receipt_1", prior_entry_hash="sha256:" + "0" * 64)
    with refused("E-05"):
        Receipt(purge_receipt_id="pr_001", prior_entry_hash="nope")


# ---------------------------------------------------------------- entry models


def test_hypothesis_entry_roundtrip_and_hash_recipe():
    ledger = new_ledger()
    entry = add_hypothesis(ledger)
    assert isinstance(parse_entry(entry), HypothesisEntry)
    assert entry["hypothesis_hash"] == KeyParts(**parts(1)).digest()
    body = {key: value for key, value in entry.items() if key not in ("entry_hash", "prev_hash")}
    from genoarch_schema import canonical_json

    assert entry["entry_hash"] == "sha256:" + hashlib.sha256((entry["prev_hash"] + "|" + canonical_json(body)).encode()).hexdigest()
    assert compute_entry_hash(entry["prev_hash"], entry) == entry["entry_hash"]
    assert entry["prev_hash"] == "sha256:" + "0" * 64 == ZERO_HASH


def test_hypothesis_entry_negative_rules_e06_to_e10_and_e05():
    entry = add_hypothesis(new_ledger())
    with refused("E-06"):
        parse_entry(dict(entry, state="paused"))
    with refused("E-07"):
        parse_entry({key: value for key, value in entry.items() if key != "tier"} | {"tier": None})
    with refused("E-07"):
        parse_entry(dict(entry, recorded_month="2025-06"))
    with refused("E-05"):
        parse_entry(dict(entry, dossier_sha256="abc"))
    with refused("E-08"):
        parse_entry(dict(entry, hypothesis_hash="0" * 64))
    tomb = {
        "seq": 2,
        "entry_id": "t1",
        "kind": "hypothesis",
        "state": "tombstoned",
        "case_ref": "cr_01",
        "dossier_sha256": None,
        "key_parts": None,
        "hypothesis_hash": None,
        "asof": None,
        "tier": None,
        "recorded_at": "2025-07-01",
        "recorded_month": "2025-07",
        "receipt": {"purge_receipt_id": "pr_1", "prior_entry_hash": entry["entry_hash"]},
        "supersedes": "h01",
        "prev_hash": entry["entry_hash"],
        "entry_hash": entry["entry_hash"],
    }
    assert parse_entry(tomb).state == "tombstoned"
    with refused("E-09"):
        parse_entry(dict(tomb, hypothesis_hash="0" * 64))
    with refused("E-09"):
        parse_entry(dict(tomb, receipt=None))
    with refused("E-10"):
        parse_entry(dict(tomb, recorded_month="July"))
    with refused("E-10"):
        parse_entry(dict(tomb, recorded_month=None))
    with refused("C-01"):
        parse_entry(dict(entry, asof="2025-02-30"))
    with pytest.raises(ValidationError):
        parse_entry(dict(entry, case_ref="Alice"))  # case_ref shape
    with pytest.raises(ValidationError):
        parse_entry(dict(entry, tier="T0"))
    with pytest.raises(ValidationError):
        parse_entry(dict(entry, diagnosis="x"))  # no such field can exist


def test_outcome_entry_negative_rules_e08_e11_to_e15():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    entry = outcome(ledger, key)
    assert isinstance(parse_entry(entry), OutcomeEntry)
    with refused("E-08"):
        parse_entry(dict(entry, hypothesis_hash="xyz"))
    with refused("E-11"):
        parse_entry(dict(entry, outcome_kind="rumour"))
    with refused("E-12"):
        parse_entry(dict(entry, result="supported"))  # an own-test word on a trial result
    with refused("E-12"):
        parse_entry(dict(entry, outcome_kind="approval"))  # an approval carries no result word
    with refused("E-13"):
        parse_entry(dict(entry, entered_by="robot"))
    with refused("E-14"):
        parse_entry(dict(entry, note_code="great"))
    with refused("E-15"):
        parse_entry(dict(entry, entered_by="person_confirmed"))  # confirmed without a candidate
    with refused("E-15"):
        parse_entry(dict(entry, candidate_id="C1"))  # a candidate on a person-entered outcome
    with refused("C-01"):
        parse_entry(dict(entry, event_date="2025-13-01"))


def test_candidate_entry_negative_rules_e16_e17_and_never_auto_scored():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    entry = ledger.record_candidate(
        entry_id="c1",
        candidate_id="C1",
        hypothesis_hash=key,
        source=SRC,
        observed_status="recruiting",
        observed_on="2025-08-01",
        state="suggested",
        recorded_at="2025-08-02",
    )
    assert isinstance(parse_entry(entry), CandidateEntry) and entry["auto_scored"] is False
    with refused("E-16"):
        parse_entry(dict(entry, observed_status="cured"))
    with refused("E-17"):
        parse_entry(dict(entry, state="scored"))
    with pytest.raises(ValidationError):
        parse_entry(dict(entry, auto_scored=True))  # a suggestion is never scored


def test_chain_hash_fields_must_have_the_prefix_rule_e05():
    entry = add_hypothesis(new_ledger())
    with refused("E-05"):
        parse_entry(dict(entry, prev_hash="0" * 64))
    with refused("E-01"):
        parse_entry(dict(entry, entry_id="a b"))


def test_seal_completes_defaults_so_the_hash_covers_the_stored_dictionary():
    fields = {
        "entry_id": "o1",
        "kind": "outcome",
        "hypothesis_hash": "a" * 64,
        "outcome_kind": "approval",
        "result": None,
        "source": {"type": "FDA_APPL", "id": "SYN-APPL-1"},
        "event_date": "2025-01-02",
        "recorded_at": "2025-01-03",
        "entered_by": "person",
    }
    entry = seal(ZERO_HASH, 1, fields)
    assert entry["note_code"] == "none"  # the default is stored, so it is hashed
    assert entry["entry_hash"] == compute_entry_hash(ZERO_HASH, entry)
    assert "candidate_id" not in entry and "supersedes" not in entry  # optional nulls are left out


# ---------------------------------------------------------------- appending


def test_empty_ledger_has_zero_head_and_appends_link_by_hash():
    ledger = new_ledger()
    assert len(ledger) == 0 and ledger.head_hash == ZERO_HASH and ledger.verify() == []
    first = add_hypothesis(ledger, 1)
    second = add_hypothesis(ledger, 2)
    assert (first["seq"], second["seq"]) == (1, 2) and second["prev_hash"] == first["entry_hash"] and ledger.head_hash == second["entry_hash"]
    assert ledger.verify() == [] and len(ledger) == 2 and [item["entry_id"] for item in ledger.effective()] == ["h01", "h02"]


def test_unknown_dossier_gives_dossier_unverified_and_writes_nothing():
    ledger = new_ledger()
    result = ledger.record_hypothesis(
        entry_id="h01", case_ref="cr_01", dossier_sha256="sha256:" + "ee" * 32, key_parts=parts(1), asof="2025-06-01", tier="T2", recorded_at="2025-06-02"
    )
    assert result.entry is None and not result.ok and len(ledger) == 0
    refusal = result.refusal
    assert refusal["status"] == "ABSTAINED" and refusal["abstention"]["reason"] == "dossier_unverified" and refusal["entry"] is None
    assert refusal["abstention"]["resolves_with"] == "dossier_hash"


def test_ledger_without_a_dossier_store_skips_the_check():
    ledger = Ledger(None, ledger_pin=ledger_pin())
    assert ledger.record_hypothesis(
        entry_id="h01", case_ref="cr_01", dossier_sha256="sha256:" + "ee" * 32, key_parts=parts(1), asof="2025-06-01", tier="T2", recorded_at="2025-06-02"
    ).ok


def test_rule_l16_known_dossier_hash_shape():
    with refused("L-16"):
        Ledger(["not-a-hash"], ledger_pin=ledger_pin())


def test_rule_l02_duplicate_entry_id():
    ledger = new_ledger()
    add_hypothesis(ledger, 1)
    with refused("L-02"):
        ledger.record_hypothesis(
            entry_id="h01", case_ref="cr_02", dossier_sha256=DOSSIER, key_parts=parts(2), asof="2025-06-01", tier="T2", recorded_at="2025-06-02"
        )
    assert len(ledger) == 1  # the refused append wrote nothing


def test_rule_l10_second_active_hypothesis_with_the_same_key():
    ledger = new_ledger()
    add_hypothesis(ledger, 1)
    with refused("L-10"):
        ledger.record_hypothesis(
            entry_id="h09", case_ref="cr_09", dossier_sha256=DOSSIER, key_parts=parts(1), asof="2025-06-01", tier="T2", recorded_at="2025-06-02"
        )


def test_rule_l03_outcome_or_candidate_for_an_unknown_hypothesis():
    ledger = new_ledger()
    with refused("L-03"):
        outcome(ledger, "f" * 64)
    with refused("L-03"):
        ledger.record_candidate(
            entry_id="c1",
            candidate_id="C1",
            hypothesis_hash="f" * 64,
            source=SRC,
            observed_status="recruiting",
            observed_on="2025-08-01",
            state="suggested",
            recorded_at="2025-08-02",
        )


def test_rule_l04_event_dated_after_it_is_recorded():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    with refused("L-04"):
        outcome(ledger, key, event_date="2025-09-03", recorded_at="2025-09-02")
    outcome(ledger, key, event_date="2025-09-02", recorded_at="2025-09-02")  # the same day is allowed
    with refused("L-04"):
        ledger.record_candidate(
            entry_id="c1",
            candidate_id="C1",
            hypothesis_hash=key,
            source=SRC,
            observed_status="recruiting",
            observed_on="2025-10-03",
            state="suggested",
            recorded_at="2025-10-02",
        )


def test_rule_l05_recorded_at_does_not_go_back():
    ledger = new_ledger()
    add_hypothesis(ledger, 1, recorded_at="2025-06-10")
    with refused("L-05"):
        add_hypothesis(ledger, 2, recorded_at="2025-06-09")
    assert add_hypothesis(ledger, 3, recorded_at="2025-06-10")  # equal dates are fine


def test_corrections_supersede_and_rule_l06():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    first = outcome(ledger, key, 1)
    fix = outcome(ledger, key, 2, result="not_met", recorded_at="2025-09-05", supersedes="o01")
    assert fix["supersedes"] == "o01" and "o01" not in [item["entry_id"] for item in ledger.effective()] and len(ledger) == 3
    assert first in ledger.entries  # the old entry is still in the chain, unchanged
    with refused("L-06"):
        outcome(ledger, key, 3, recorded_at="2025-09-06", supersedes="o01")  # already superseded
    with refused("L-06"):
        outcome(ledger, key, 4, recorded_at="2025-09-06", supersedes="nope")  # no such entry
    with refused("L-06"):
        outcome(ledger, key, 5, recorded_at="2025-09-06", supersedes="h01")  # an entry of another kind
    other = add_hypothesis(ledger, 2, recorded_at="2025-09-07")["hypothesis_hash"]
    with refused("L-06"):
        outcome(ledger, other, 6, recorded_at="2025-09-08", supersedes="o02")  # an outcome of another hypothesis


def test_candidate_flow_and_rules_l07_l12_l13():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    with refused("L-07"):  # confirmed with no candidate on file
        outcome(ledger, key, 1, entered_by="person_confirmed", candidate_id="C1")
    with refused("L-12"):  # a candidate starts as a suggestion
        ledger.record_candidate(
            entry_id="c0",
            candidate_id="C1",
            hypothesis_hash=key,
            source=SRC,
            observed_status="approved",
            observed_on="2025-08-01",
            state="accepted",
            recorded_at="2025-08-02",
        )
    ledger.record_candidate(
        entry_id="c1",
        candidate_id="C1",
        hypothesis_hash=key,
        source=SRC,
        observed_status="approved",
        observed_on="2025-08-01",
        state="suggested",
        recorded_at="2025-08-02",
    )
    with refused("L-07"):  # still only suggested
        outcome(ledger, key, 1, entered_by="person_confirmed", candidate_id="C1", event_date="2025-08-01", recorded_at="2025-08-03")
    with refused("L-12"):  # a second suggestion with the same id
        ledger.record_candidate(
            entry_id="c1b",
            candidate_id="C1",
            hypothesis_hash=key,
            source=SRC,
            observed_status="approved",
            observed_on="2025-08-01",
            state="suggested",
            recorded_at="2025-08-03",
        )
    with refused("L-12"):  # accepted without superseding the suggestion
        ledger.record_candidate(
            entry_id="c1c",
            candidate_id="C1",
            hypothesis_hash=key,
            source=SRC,
            observed_status="approved",
            observed_on="2025-08-01",
            state="accepted",
            recorded_at="2025-08-03",
        )
    ledger.record_candidate(
        entry_id="c1d",
        candidate_id="C1",
        hypothesis_hash=key,
        source=SRC,
        observed_status="approved",
        observed_on="2025-08-01",
        state="accepted",
        recorded_at="2025-08-03",
        supersedes="c1",
    )
    with refused("L-12"):  # an accepted candidate cannot be dismissed
        ledger.record_candidate(
            entry_id="c1e",
            candidate_id="C1",
            hypothesis_hash=key,
            source=SRC,
            observed_status="approved",
            observed_on="2025-08-01",
            state="dismissed",
            recorded_at="2025-08-04",
            supersedes="c1d",
        )
    with refused("L-13"):  # the confirmed outcome names another source than its candidate
        ledger.record_outcome(
            entry_id="o9",
            hypothesis_hash=key,
            outcome_kind="approval",
            result=None,
            source={"type": "FDA_APPL", "id": "SYN-APPL-9"},
            event_date="2025-08-01",
            recorded_at="2025-08-05",
            entered_by="person_confirmed",
            candidate_id="C1",
        )
    ok = ledger.record_outcome(
        entry_id="o10",
        hypothesis_hash=key,
        outcome_kind="trial_result",
        result="met_endpoint",
        source=SRC,
        event_date="2025-08-01",
        recorded_at="2025-08-05",
        entered_by="person_confirmed",
        candidate_id="C1",
    )
    assert ok["entered_by"] == "person_confirmed" and ledger.candidate("C1")["state"] == "accepted" and ledger.verify() == []


def test_tombstone_supersedes_keeps_no_key_and_blocks_reuse_rules_l03_l09():
    ledger = new_ledger()
    entry = add_hypothesis(ledger)
    key = entry["hypothesis_hash"]
    tomb = ledger.tombstone(hypothesis_hash=key, entry_id="t1", purge_receipt_id="pr_001", recorded_at="2025-07-01")
    assert tomb["state"] == "tombstoned" and tomb["supersedes"] == "h01" and tomb["recorded_month"] == "2025-07"
    assert tomb["hypothesis_hash"] is None and tomb["key_parts"] is None and tomb["dossier_sha256"] is None
    assert tomb["receipt"] == {"purge_receipt_id": "pr_001", "prior_entry_hash": entry["entry_hash"]}
    assert ledger.active_hypothesis(key) is None and len(ledger) == 2 and entry in ledger.entries  # not erased (owner decision D6)
    with refused("L-09"):
        outcome(ledger, key, recorded_at="2025-07-02")
    with refused("L-09"):  # the same key cannot be recorded again
        ledger.record_hypothesis(
            entry_id="h07", case_ref="cr_07", dossier_sha256=DOSSIER, key_parts=parts(1), asof="2025-06-01", tier="T2", recorded_at="2025-07-03"
        )
    with refused("L-03"):
        ledger.tombstone(hypothesis_hash=key, entry_id="t2", purge_receipt_id="pr_002", recorded_at="2025-07-04")
    assert timeline_of(ledger.entries, key)["steps"][0]["superseded"] is True


def test_rules_l14_l15_on_replay_of_stored_entries():
    source = new_ledger()
    add_hypothesis(source)
    with pytest.raises(LedgerRefused) as info:  # the replay has another dossier store: L-14
        Ledger([OTHER_DOSSIER], ledger_pin=ledger_pin(), entries=list(source.entries))
    assert "L-14" in str(info.value)
    # a tombstone whose receipt names another entry hash is refused on replay (L-15)
    first = source.entries[0]
    forged = seal(
        source.head_hash,
        2,
        {
            "entry_id": "t1",
            "kind": "hypothesis",
            "state": "tombstoned",
            "case_ref": first["case_ref"],
            "recorded_at": "2025-07-01",
            "recorded_month": "2025-07",
            "supersedes": "h01",
            "receipt": {"purge_receipt_id": "pr_1", "prior_entry_hash": "sha256:" + "9" * 64},
        },
    )
    with pytest.raises(LedgerRefused) as info:
        Ledger([DOSSIER], ledger_pin=ledger_pin(), entries=[first, forged])
    assert "L-15" in str(info.value)


# ---------------------------------------------------------------- the chain


def build_three():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    outcome(ledger, key, 1)
    add_hypothesis(ledger, 2, recorded_at="2025-09-03")
    return ledger


def test_edit_of_a_past_entry_is_seen_and_makes_the_ledger_read_only():
    ledger = build_three()
    ledger.entries[0]["tier"] = "T4"  # editing an entry in place
    codes = [issue.code for issue in ledger.verify()]
    assert codes == ["HASH_MISMATCH"]
    with pytest.raises(ChainBroken):
        add_hypothesis(ledger, 3, recorded_at="2025-09-04")
    assert len(ledger) == 3


def test_removed_and_inserted_entries_are_seen():
    entries = [dict(item) for item in build_three().entries]
    removed = entries[:1] + entries[2:]
    assert {issue.code for issue in verify_chain(removed)} >= {"BAD_SEQ", "PREV_HASH_MISMATCH"}
    swapped = [entries[0], entries[2], entries[1]]
    assert verify_chain(swapped)


def test_a_cut_tail_needs_the_anchor():
    ledger = build_three()
    anchor = ledger.anchor()
    assert anchor == LedgerAnchor(3, ledger.head_hash)
    cut = [dict(item) for item in ledger.entries][:2]
    assert verify_chain(cut) == []  # the chain alone cannot see a cut tail
    assert [issue.code for issue in verify_chain(cut, anchor=anchor)] == ["ANCHOR_MISMATCH"]
    assert verify_chain([dict(item) for item in ledger.entries], anchor=anchor) == []
    assert ledger.verify(anchor) == []


def test_edit_and_rehash_of_the_last_entry_is_caught_by_the_anchor_only():
    ledger = build_three()
    anchor = ledger.anchor()
    entries = [dict(item) for item in ledger.entries]
    last = dict(entries[-1], tier="T4")
    last["entry_hash"] = compute_entry_hash(last["prev_hash"], last)
    entries[-1] = last
    assert verify_chain(entries) == []
    assert [issue.code for issue in verify_chain(entries, anchor=anchor)] == ["ANCHOR_MISMATCH"]


# ---------------------------------------------------------------- persistence


def test_jsonl_file_is_append_only_and_reloads(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger = new_ledger(path=path)
    add_hypothesis(ledger, 1)
    before = path.read_bytes()
    add_hypothesis(ledger, 2)
    after = path.read_bytes()
    assert after.startswith(before) and len(after) > len(before)  # earlier bytes never change
    reopened = Ledger([DOSSIER, OTHER_DOSSIER], ledger_pin=ledger_pin(), path=path)
    assert reopened.entries == ledger.entries and reopened.head_hash == ledger.head_hash
    add_hypothesis(reopened, 3, recorded_at="2025-06-03")
    assert len(path.read_text(encoding="utf-8").splitlines()) == 3


def test_reload_refuses_an_edited_file_and_a_foreign_field(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger = new_ledger(path=path)
    add_hypothesis(ledger, 1)
    lines = path.read_text(encoding="utf-8").splitlines()
    edited = json.loads(lines[0])
    edited["tier"] = "T9"
    path.write_text(json.dumps(edited) + "\n", encoding="utf-8")
    with pytest.raises(ChainBroken):
        Ledger([DOSSIER], ledger_pin=ledger_pin(), path=path)
    extra = json.loads(lines[0])
    extra["note"] = "free text"
    extra["entry_hash"] = compute_entry_hash(extra["prev_hash"], extra)
    path.write_text(json.dumps(extra) + "\n", encoding="utf-8")
    with pytest.raises(ChainBroken):  # a field outside the model: the closed model refuses it
        Ledger([DOSSIER], ledger_pin=ledger_pin(), path=path)


def test_entries_and_path_together_are_refused(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger = new_ledger(path=path)
    add_hypothesis(ledger)
    with pytest.raises(ValueError):
        Ledger([DOSSIER], ledger_pin=ledger_pin(), path=path, entries=list(ledger.entries))


# ---------------------------------------------------------------- views


def test_timeline_marks_corrections_and_keeps_the_old_step():
    ledger = new_ledger()
    key = add_hypothesis(ledger)["hypothesis_hash"]
    outcome(ledger, key, 1)
    outcome(ledger, key, 2, result="not_met", recorded_at="2025-09-05", supersedes="o01")
    steps = ledger.timeline(key)["steps"]
    assert [(s["state"], s["entry_id"], s["superseded"]) for s in steps] == [
        ("recorded", "h01", False),
        ("outcome", "o01", True),
        ("corrected_outcome", "o02", False),
    ]
    assert timeline_of(ledger.entries, "0" * 64)["steps"] == []
    assert [item["entry_id"] for item in effective_entries(ledger.entries)] == ["h01", "o02"]


def test_audit_hook_gets_every_append():
    seen = []

    class Trail:
        def append(self, entry):
            seen.append((entry["seq"], entry["entry_id"]))

    ledger = Ledger([DOSSIER], ledger_pin=ledger_pin(), audit=Trail())  # type: ignore[arg-type]
    add_hypothesis(ledger, 1)
    add_hypothesis(ledger, 2)
    assert seen == [(1, "h01"), (2, "h02")]
