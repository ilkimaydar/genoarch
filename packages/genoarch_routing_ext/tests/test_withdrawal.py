"""S08 task 14: the withdrawal guide, the data-sharing notice and the withdrawal action (drafts, legal review pending)."""

from __future__ import annotations

from genoarch_routing.common import verify_hash
from genoarch_routing_ext import AttestationStore, WithdrawalPolicy
from genoarch_routing_ext import withdrawal as W
from genoarch_routing_ext.common_ext import wording_findings

from ._helpers import API_KEY, INVESTIGATOR, NOW, ON, write_attestation

EXPORTS = [
    {"export_id": "exp_1", "kind": "mme", "state": "user_says_sent"},
    {"export_id": "exp_2", "kind": "phenopacket", "state": "prepared_not_sent"},
]


def test_the_guide_and_the_notice_say_that_legal_review_is_pending():
    for doc in (W.withdrawal_guide(), W.data_sharing_notice()):
        assert doc["status"].startswith("DRAFT. Legal review pending")
        assert wording_findings(doc) == []
        assert all(item.get("source") for item in doc.get("steps", doc.get("items", [])))
    text = W.render_text(W.withdrawal_guide())
    assert text.startswith("DRAFT.") and "irretrievable" in text


def test_withdrawal_revokes_and_marks_exports_by_the_users_word():
    store = AttestationStore()
    aid = write_attestation(store)
    out = W.apply_withdrawal(store, INVESTIGATOR, aid, case_id="SYN-0001", revoked_at=NOW, exports=EXPORTS)
    assert out["status"] == "ANSWERED" and verify_hash(out)
    assert not store.is_live(aid, scope="repository_deposit", on=ON)
    assert out["consent_event"] == {"case_id": "SYN-0001", "kind": "withdrawn", "on": "2026-12-23"}
    sent, held = out["exports"]
    assert sent["withdrawn"] == "by_users_word" and sent["warning"] == W.IRRETRIEVABLE
    assert held["withdrawn"] == "by_users_word" and "warning" not in held and "draft_note" not in sent
    assert {n["task_id"] for n in out["default_assumed"]} == {"S08-14"} and out["default_assumed"][0]["decision_ids"] == ["OD-144", "OD-013"]


def test_a_withdrawal_by_a_non_person_is_not_recorded():
    store = AttestationStore()
    aid = write_attestation(store)
    out = W.apply_withdrawal(store, API_KEY, aid, case_id="SYN-0001", revoked_at=NOW, exports=EXPORTS)
    assert out["status"] == "DENIED" and out["abstention"]["reason"] == "withdrawal_not_recorded" and out["consent_event"] is None
    assert store.is_live(aid, scope="repository_deposit", on=ON)


def test_an_unknown_attestation_is_not_recorded_either():
    out = W.apply_withdrawal(AttestationStore(), INVESTIGATOR, "att_unknown", case_id="SYN-0001", revoked_at=NOW)
    assert out["status"] == "DENIED" and out["abstention"]["resolves_with"] == "human_session"


def test_the_other_note_mode_adds_a_placeholder_note_that_waits_for_counsel():
    store = AttestationStore()
    aid = write_attestation(store)
    out = W.apply_withdrawal(
        store, INVESTIGATOR, aid, case_id="SYN-0001", revoked_at=NOW, exports=EXPORTS, policy=WithdrawalPolicy("mark_notify_and_draft_note")
    )
    note = out["exports"][0]["draft_note"]
    assert note == {"status": "COUNSEL_REVIEW_PENDING", "text": W.DRAFT_NOTE_PLACEHOLDER} and "draft_note" not in out["exports"][1]
    base = AttestationStore()
    base_out = W.apply_withdrawal(base, INVESTIGATOR, write_attestation(base), case_id="SYN-0001", revoked_at=NOW, exports=EXPORTS)
    assert "draft_note" not in base_out["exports"][0] and base_out["output_hash"] != out["output_hash"]
