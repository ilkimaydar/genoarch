"""The record of an outward step as one human action on one case (SL08 4.7; AT-7 in the parts that need no server): draft, token, assertion, nothing sent."""

from genoarch_review import AuditChain, ExportLedger, VersionStore, release_message, verify_rows
from genoarch_review.hashing import sha256_text
from genoarch_schema import sha256_hex
from genoarch_schema.governance import GovCode

from ._helpers import ANALYST, API, CASE, HUMAN, OTHER_HUMAN, OWNER, dossier, gov_record, item, record_without_live_attestation

SECRET = "synthetic-action-" + "secret-0001"
PAYLOAD = {"test": True, "draft": "SYNTHETIC node file"}
T = "2026-12-12T09:00:00Z"


def build():
    store = VersionStore()
    version = store.add(dossier())
    audit = AuditChain()
    return store, version, audit, ExportLedger(audit=audit)


def issue(ledger, version, *, secret=SECRET, payload=PAYLOAD, session=HUMAN, role="owner", at=T, destination="third_party_node"):
    return ledger.issue_token(
        secret=secret,
        case_id=version.case_id,
        version_id=version.version_id,
        destination=destination,
        payload_sha256=sha256_hex(payload),
        actor=OWNER,
        role=role,
        session=session,
        at=at,
    )


def prepare(
    ledger,
    version,
    *,
    secret=SECRET,
    export_id="exp1",
    payload=PAYLOAD,
    session=HUMAN,
    role="owner",
    at="2026-12-12T09:02:00Z",
    kind="node_file",
    destination="third_party_node",
    record=None,
):
    return ledger.prepare(
        secret=secret,
        export_id=export_id,
        record=record if record is not None else gov_record(),
        version=version,
        kind=kind,
        destination=destination,
        payload=payload,
        actor=OWNER,
        role=role,
        session=session,
        at=at,
    )


def test_the_release_message_is_the_spec_wording():
    assert (
        release_message("NODE-X")
        == "Nothing was sent. This action covers one case, one version and one destination; confirm it for NODE-X to prepare the file."
    )


def test_one_confirmed_action_prepares_one_export_and_nothing_is_sent():
    _, version, audit, ledger = build()
    assert issue(ledger, version).ok
    out = prepare(ledger, version)
    row = out.record
    assert (
        out.ok
        and row.state == "prepared_not_sent"
        and row.destination == "third_party_node"
        and row.kind == "node_file"
        and row.payload_sha256 == sha256_hex(PAYLOAD)
    )
    assert out.message == "Prepared. Nothing was sent." and row.user_ref is None
    assert audit.rows[row.audit_seq - 1]["action"] == "export.permit" and verify_rows(list(audit.rows)) == []


def test_the_audit_row_is_written_before_the_record_and_its_sequence_is_in_the_record():
    _, version, audit, ledger = build()
    issue(ledger, version)
    before = len(audit)
    out = prepare(ledger, version)
    assert out.record.audit_seq == before + 1 and len(audit) == before + 1


def test_a_replayed_action_is_refused():
    _, version, _, ledger = build()
    issue(ledger, version)
    assert prepare(ledger, version).ok
    again = prepare(ledger, version, export_id="exp2")
    assert not again.ok and again.code == "TOKEN_USED"


def test_an_api_key_or_automation_session_cannot_make_or_redeem_the_action():
    _, version, _, ledger = build()
    assert issue(ledger, version, session=API).code == "SESSION_NOT_INTERACTIVE"
    issue(ledger, version)
    assert prepare(ledger, version, session=API).code == "SESSION_NOT_INTERACTIVE"
    assert prepare(ledger, version, session=API.model_copy(update={"kind": "automation"})).code == "SESSION_NOT_INTERACTIVE"
    assert prepare(ledger, version).ok  # the token was not spent by the refusals


def test_a_changed_payload_a_second_case_or_another_version_is_refused():
    store, version, _, ledger = build()
    issue(ledger, version)
    assert prepare(ledger, version, payload={**PAYLOAD, "draft": "changed"}).code == "TOKEN_MISMATCH"
    other_case = store.add(dossier(case_id="case_synth00002"))
    assert prepare(ledger, other_case, record={**gov_record(), "case_id": other_case.case_id}).code == "TOKEN_MISMATCH"
    other_version = store.add(dossier([item("gate", {"n": 5})], run_id="run_2"), origin="reanalysis", parent_id=version.version_id)
    assert prepare(ledger, other_version).code == "TOKEN_MISMATCH"
    assert prepare(ledger, version).ok


def test_one_token_cannot_serve_a_bulk_run_over_many_exports():
    store, version, _, ledger = build()
    issue(ledger, version)
    results = [prepare(ledger, version, export_id=f"exp{n}").code for n in range(5)]
    assert results == ["OK", "TOKEN_USED", "TOKEN_USED", "TOKEN_USED", "TOKEN_USED"]


def test_the_token_lasts_fifteen_minutes_and_belongs_to_one_session():
    _, version, _, ledger = build()
    issue(ledger, version)
    assert prepare(ledger, version, at="2026-12-12T09:15:00Z").code == "TOKEN_EXPIRED"
    assert prepare(ledger, version, session=OTHER_HUMAN, at="2026-12-12T09:05:00Z").code == "TOKEN_SESSION_MISMATCH"
    assert prepare(ledger, version, at="2026-12-12T09:14:59Z").ok


def test_a_token_that_was_never_issued_or_is_missing_is_refused():
    _, version, _, ledger = build()
    assert prepare(ledger, version, secret=None).code == "TOKEN_REQUIRED"
    assert prepare(ledger, version, secret="never-issued-" + "secret-0099").code == "TOKEN_UNKNOWN"
    assert issue(ledger, version, secret="short").code == "SECRET_TOO_SHORT"
    assert issue(ledger, version, destination="self").code == "WRONG_DESTINATION"


def test_the_token_secret_needs_at_least_16_characters():
    # VER15 boundary test: 15 characters are refused and 16 are kept (outward.MIN_SECRET_CHARS).
    _, version, _, ledger = build()
    assert issue(ledger, version, secret="s" * 15).code == "SECRET_TOO_SHORT"
    assert issue(ledger, version, secret="s" * 16).ok


def test_only_the_owner_can_prepare_an_external_export():
    _, version, _, ledger = build()
    for role in ("analyst", "reviewer", "commenter", "reader", "auditor"):
        assert issue(ledger, version, role=role).code == "ROLE_NOT_ALLOWED"
    issue(ledger, version)
    assert prepare(ledger, version, role="analyst").code == "ROLE_NOT_ALLOWED"


def test_the_token_secret_is_never_stored_only_its_digest():
    _, version, audit, ledger = build()
    out = issue(ledger, version)
    prepare(ledger, version)
    assert out.record.token_digest == sha256_text(SECRET)
    assert SECRET not in ledger.stored_text + audit.to_jsonl() + repr(out.record)


def test_the_governance_gate_can_still_refuse_a_prepared_export():
    _, version, _, ledger = build()
    issue(ledger, version)
    denied = prepare(ledger, version, record=record_without_live_attestation())
    assert denied.code == "GATE_DENIED" and denied.record == GovCode.GOV_ATTESTATION_REQUIRED.value
    assert prepare(ledger, version, record={**gov_record(), "case_id": "case_synth00077"}).code == "CASE_MISMATCH"
    assert prepare(ledger, version).ok  # the earlier refusals did not spend the token


def test_state_moves_only_forward_on_a_human_statement_and_every_row_is_kept():
    _, version, audit, ledger = build()
    issue(ledger, version)
    prepare(ledger, version)
    assert ledger.confirm_sent("exp1", user_ref="SYN-NODE-REF-0001", actor=OWNER, role="owner", session=API, at=T).code == "SESSION_NOT_INTERACTIVE"
    assert ledger.confirm_sent("exp1", user_ref="SYN-NODE-REF-0001", actor=ANALYST, role="analyst", session=HUMAN, at=T).code == "ROLE_NOT_ALLOWED"
    sent = ledger.confirm_sent("exp1", user_ref="SYN-NODE-REF-0001", actor=OWNER, role="owner", session=HUMAN, at="2026-12-12T10:00:00Z")
    assert sent.ok and sent.record.state == "user_says_sent" and sent.record.user_ref == "SYN-NODE-REF-0001"
    assert ledger.confirm_sent("exp1", user_ref=None, actor=OWNER, role="owner", session=HUMAN, at=T).code == "ILLEGAL_TRANSITION"
    gone = ledger.withdraw("exp1", actor=OWNER, role="owner", session=HUMAN, at="2026-12-13T10:00:00Z")
    assert gone.ok and gone.record.state == "user_says_withdrawn" and gone.record.user_ref == "SYN-NODE-REF-0001"
    assert ledger.withdraw("exp1", actor=OWNER, role="owner", session=HUMAN, at=T).code == "ILLEGAL_TRANSITION"
    assert [r.state for r in ledger.history("exp1")] == ["prepared_not_sent", "user_says_sent", "user_says_withdrawn"] and ledger.current(
        "exp1"
    ).state == "user_says_withdrawn"
    assert [r["action"] for r in audit.rows] == ["export.permit", "export.confirm_sent", "export.withdraw"]


def test_a_user_reference_that_is_not_a_plain_id_is_refused():
    _, version, _, ledger = build()
    issue(ledger, version)
    prepare(ledger, version)
    out = ledger.confirm_sent("exp1", user_ref="a reference with spaces", actor=OWNER, role="owner", session=HUMAN, at=T)
    assert out.code == "BAD_USER_REF" and ledger.current("exp1").state == "prepared_not_sent"
    assert ledger.confirm_sent("missing", user_ref=None, actor=OWNER, role="owner", session=HUMAN, at=T).code == "UNKNOWN_EXPORT"


def test_a_changed_dossier_marks_the_copy_stale_and_nothing_is_resent():
    store, version, _, ledger = build()
    issue(ledger, version)
    prepare(ledger, version)
    assert ledger.is_stale("exp1", version) is False
    newer = store.add(dossier([item("gate", {"n": 7})], run_id="run_2"), origin="reanalysis", parent_id=version.version_id)
    assert ledger.is_stale("exp1", newer) is True
    assert ledger.current("exp1").state == "prepared_not_sent"
    assert prepare(ledger, newer, secret=None, export_id="exp2").code == "TOKEN_REQUIRED"


def test_local_exports_need_a_role_the_gate_for_other_people_and_no_token():
    _, version, audit, ledger = build()
    out = prepare(ledger, version, secret=None, export_id="loc1", kind="md", destination="self", payload={"kind": "md"}, role="analyst")
    assert out.ok and out.record.state == "prepared_not_sent" and audit.rows[-1]["action"] == "export.permit"
    assert prepare(ledger, version, secret=None, export_id="loc2", kind="md", destination="collaborator", payload={"kind": "md"}, role="analyst").ok
    assert (
        prepare(ledger, version, secret=None, export_id="loc3", kind="md", destination="collaborator", payload={"kind": "md"}, role="reader").code
        == "ROLE_NOT_ALLOWED"
    )
    assert (
        prepare(
            ledger,
            version,
            secret=None,
            export_id="loc4",
            kind="md",
            destination="collaborator",
            payload={"kind": "md"},
            record=record_without_live_attestation(),
        ).code
        == "GATE_DENIED"
    )
    assert prepare(ledger, version, secret=None, export_id="loc5", kind="node_file", destination="collaborator", payload={}).code == "WRONG_DESTINATION"
    assert prepare(ledger, version, secret=None, export_id="loc6", kind="md", destination="third_party_node", payload={}).code == "WRONG_DESTINATION"
    assert prepare(ledger, version, secret=None, export_id="loc7", kind="md", destination="self", payload={"bad": float("nan")}).code == "BAD_PAYLOAD"
    assert prepare(ledger, version, secret=None, export_id="loc1", kind="md", destination="self", payload={}).code == "ILLEGAL_TRANSITION"


def test_the_export_register_is_metadata_only_with_the_age_of_unsent_files():
    _, version, _, ledger = build()
    issue(ledger, version)
    prepare(ledger, version)
    (row,) = ledger.register(now="2026-12-15T09:02:00Z")
    assert row["state"] == "prepared_not_sent" and row["prepared_not_sent_age_days"] == 3 and CASE in row["case_id"]
    assert set(row) == {"export_id", "case_id", "version_id", "kind", "destination", "payload_sha256", "state", "prepared_not_sent_age_days"}
    ledger.confirm_sent("exp1", user_ref=None, actor=OWNER, role="owner", session=HUMAN, at=T)
    assert ledger.register(now="2026-12-20T09:00:00Z")[0]["prepared_not_sent_age_days"] is None
