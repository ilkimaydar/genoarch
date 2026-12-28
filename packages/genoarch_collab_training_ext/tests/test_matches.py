"""Inbound matches, triage and the file for a node (SL08 task 15; D50: the platform is not a node)."""

import json

import pytest
from genoarch_collab_training_ext import (
    TRIAGE_MOVES,
    TRIAGE_STATES,
    VALIDATED_API_VERSIONS,
    ExtSettings,
    MatchBook,
    build_node_payload,
    parse_reply,
)
from genoarch_review import ExportLedger, VersionStore, release_message
from genoarch_schema import sha256_hex

from ._helpers import API, CASE, HUMAN, OWNER, T, dossier, example_input, gov_record, new_audit, reply_text

IMPORT = dict(node="NODE-SYN", api_version="1.1", imported_by=OWNER, role="owner", session=HUMAN, at=T)


def book():
    audit = new_audit()
    return MatchBook(audit=audit, case_id=CASE), audit


def test_parse_reads_counts_and_digests_and_nothing_else():
    items, bad = parse_reply(reply_text())
    assert bad is None and [i["feature_count"] for i in items] == [2, 1] and [i["genomic_feature_count"] for i in items] == [1, 0]
    assert items[0]["node_score"] == 0.62 and items[0]["test"] is True
    assert "SYN-REMOTE-1" not in str(items) and "SYNTHETIC SUBMITTER" not in str(items)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("not json", "REPLY_NOT_JSON"),
        ("[]", "REPLY_NO_RESULTS"),
        ('{"results": []}', "REPLY_NO_RESULTS"),
        ('{"results": [{"patient": {}}]}', "REPLY_BAD_RESULT"),
        ('{"results": [{"patient": {"id": "x", "features": 3}}]}', "REPLY_BAD_RESULT"),
        ('{"results": [{"score": {"patient": "high"}, "patient": {"id": "x"}}]}', "REPLY_BAD_RESULT"),
    ],
)
def test_parse_refuses_with_a_code_and_no_echo(text, code):
    items, bad = parse_reply(text)
    assert items == [] and bad is not None and bad.code == code and "high" not in bad.message


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ('{"results":[{"patient":{"id":"x"},"score":{"patient":NaN}}]}', "REPLY_BAD_RESULT"),
        ('{"results":[{"patient":{"id":"x"},"score":{"patient":1e999}}]}', "REPLY_BAD_RESULT"),
        ('{"results":[{"patient":{"id":"x","features":[{"id":"HP:0000001","observed":Infinity}]}}]}', "REPLY_BAD_RESULT"),
        ('{"results":[{"patient":{"id":"x","features":' + "[" * 3000 + "]" * 3000 + "}}]}", "REPLY_BAD_RESULT"),
        ("[" * 100000 + "]" * 100000, "REPLY_NOT_JSON"),
    ],
)
def test_a_reply_a_reader_cannot_canonicalise_is_a_refusal_not_an_exception(text, code):
    """VER24: a number that is not finite or an absurd nesting used to escape as ValueError or RecursionError; the import must refuse with a code."""
    items, bad = parse_reply(text)
    assert items == [] and bad is not None and bad.code == code and not bad.ok
    book_, audit = book()
    outcome = book_.import_matches(text, **IMPORT)
    assert outcome.code == code and book_.records() == ()
    assert len(audit) == 0


def test_import_stores_records_with_a_digest_of_the_remote_id_and_an_audit_row():
    matches, audit = book()
    out = matches.import_matches(reply_text(), **IMPORT)
    assert out.ok and len(out.record) == 2
    first = out.record[0]
    assert first.triage == "new" and first.node_score_note == "node-specific, not a probability"
    assert first.patient_ref_digest == sha256_hex({"patient_id": "SYN-REMOTE-1"}) and first.match_id.startswith("match_")
    row = audit.rows[-1]
    assert row["action"] == "match.import" and row["detail"]["n_new"] == 2 and "SYN-REMOTE" not in str(audit.rows)


def test_the_contact_of_the_other_submitter_is_never_stored_or_drafted():
    canary = "canary-" + "name-" + "0042"
    data = example_input()
    for result in data["reply"]["results"]:
        result["patient"]["contact"] = {"name": canary, "href": "https://example.invalid/" + canary}
    matches, audit = book()
    out = matches.import_matches(json.dumps(data["reply"]), **IMPORT)
    draft = matches.reply_draft(out.record[0].match_id).record
    assert canary not in str(matches.records()) + str(audit.rows) + draft + out.message


def test_a_repeated_result_is_counted_not_stored_twice():
    matches, audit = book()
    matches.import_matches(reply_text(), **IMPORT)
    again = matches.import_matches(reply_text(), **IMPORT)
    assert again.ok and again.record == () and len(matches.records()) == 2 and audit.rows[-1]["detail"]["n_repeat"] == 2


def test_import_needs_a_role_a_human_session_a_validated_version_and_a_good_node_id():
    matches, audit = book()
    assert matches.import_matches(reply_text(), **{**IMPORT, "role": "reader"}).code == "ROLE_NOT_ALLOWED"
    assert matches.import_matches(reply_text(), **{**IMPORT, "session": API}).code == "SESSION_NOT_INTERACTIVE"
    newer = matches.import_matches(reply_text(), **{**IMPORT, "api_version": "1.2"})
    assert newer.code == "API_VERSION_NOT_VALIDATED" and VALIDATED_API_VERSIONS == ("1.1",)
    assert matches.import_matches(reply_text(), **{**IMPORT, "node": "bad node!"}).code == "BAD_NODE"
    assert matches.import_matches("nope", **IMPORT).code == "REPLY_NOT_JSON"
    assert len(audit) == 0 and matches.records() == ()


def test_triage_follows_the_move_table_and_every_move_writes_one_audit_row():
    matches, audit = book()
    match_id = matches.import_matches(reply_text(), **IMPORT).record[0].match_id
    step = dict(actor=OWNER, role="owner", session=HUMAN, at=T)
    assert matches.triage(match_id, "closed", **step).code == "ILLEGAL_TRIAGE_MOVE"
    for target in ("reviewing", "follow_up", "closed"):
        assert matches.triage(match_id, target, **step).ok
    assert matches.get(match_id).triage == "closed" and matches.triage(match_id, "reviewing", **step).code == "ILLEGAL_TRIAGE_MOVE"
    assert [r["action"] for r in audit.rows] == ["match.import", "match.triage", "match.triage", "match.triage"]
    assert matches.triage("match_unknown", "reviewing", **step).code == "UNKNOWN_MATCH"
    assert matches.triage(match_id, "reviewing", actor=OWNER, role="commenter", session=HUMAN, at=T).code == "ROLE_NOT_ALLOWED"


def test_the_move_table_only_names_known_states_and_closed_is_final():
    assert set(TRIAGE_MOVES) == set(TRIAGE_STATES)
    assert all(set(v) <= set(TRIAGE_STATES) for v in TRIAGE_MOVES.values()) and TRIAGE_MOVES["closed"] == ()


def test_a_reply_is_a_draft_and_the_book_has_no_send_function():
    matches, _ = book()
    match_id = matches.import_matches(reply_text(), **IMPORT).record[0].match_id
    draft = matches.reply_draft(match_id)
    assert draft.ok and "does not answer a match" in draft.record and "[your text here]" in draft.record
    assert matches.reply_draft("nope").code == "UNKNOWN_MATCH"
    assert not [n for n in dir(matches) if n.lstrip("_").startswith(("send", "post", "submit", "poll", "call"))]
    assert matches.labels[0].value == "prepare_files_only" and matches.labels[0].decision_id == "D50"


def test_node_payload_is_a_test_file_with_a_typed_contact_and_a_what_leaves_summary():
    data = example_input()["node_file"]
    out = build_node_payload(case_ref=CASE, node="NODE-SYN", **data)
    assert out.ok
    patient = out.record["payload"]["patient"]
    assert patient["test"] is True and patient["features"] == [{"id": "HP:9990021"}, {"id": "HP:9990022"}] and set(patient["contact"]) == {"name", "href"}
    leaves = out.record["what_leaves"]
    assert leaves["feature_count"] == 2 and leaves["payload_sha256"] == sha256_hex(out.record["payload"])
    assert out.record["notices"][-1] == release_message("NODE-SYN") and out.message.endswith("Nothing was sent.")


@pytest.mark.parametrize(
    "change",
    [
        {"hpo_ids": ["HP:12"]},
        {"hpo_ids": [], "gene_symbols": []},
        {"gene_symbols": ["bad symbol"]},
        {"contact": {"name": "only a name"}},
        {"contact": {"name": " ", "href": "x"}},
        {"node": "bad node!"},
        {"case_ref": "bad ref!"},
    ],
)
def test_node_payload_refuses_what_is_not_in_shape(change):
    args = {"case_ref": CASE, "node": "NODE-SYN", **example_input()["node_file"], **change}
    out = build_node_payload(**args)
    assert not out.ok and out.code in {"BAD_PAYLOAD", "BAD_NODE"}


def test_the_payload_goes_through_the_review_ledger_as_prepared_not_sent():
    out = build_node_payload(case_ref=CASE, node="NODE-SYN", **example_input()["node_file"])
    payload = out.record["payload"]
    audit = new_audit()
    ledger = ExportLedger(audit=audit)
    version = VersionStore().add(dossier())
    code = "-".join(["synthetic", "action", "code", "0002"])
    issued = ledger.issue_token(
        secret=code,
        case_id=CASE,
        version_id=version.version_id,
        destination="third_party_node",
        payload_sha256=sha256_hex(payload),
        actor=OWNER,
        role="owner",
        session=HUMAN,
        at=T,
    )
    assert issued.ok, issued
    done = ledger.prepare(
        secret=code,
        export_id="exp_node1",
        record=gov_record(),
        version=version,
        kind="node_file",
        destination="third_party_node",
        payload=payload,
        actor=OWNER,
        role="owner",
        session=HUMAN,
        at="2026-12-25T09:02:00Z",
    )
    assert done.ok and done.record.state == "prepared_not_sent"
    assert (
        ledger.prepare(
            secret=code,
            export_id="exp_node2",
            record=gov_record(),
            version=version,
            kind="node_file",
            destination="third_party_node",
            payload=payload,
            actor=OWNER,
            role="owner",
            session=HUMAN,
            at="2026-12-25T09:03:00Z",
        ).ok
        is False
    )


def test_only_file_preparation_exists():
    with pytest.raises(ValueError):
        ExtSettings(node_mode="node")


def test_an_unknown_role_is_refused_without_echoing_it():
    matches, _ = book()
    out = matches.import_matches(reply_text(), **{**IMPORT, "role": "super" + "admin"})
    assert out.code == "ROLE_NOT_ALLOWED" and "superadmin" not in out.message
