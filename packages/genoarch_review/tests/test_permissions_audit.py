"""The permission matrix of SL08 2.3 (a cell-by-cell transcription check, the part of AT-1 that needs no database) and the audit chain (SL08 4.6)."""

import pytest
from genoarch_review import ACTIONS, MATRIX, AuditChain, AuditRejected, allowed, cell, verify_rows
from genoarch_review.audit import AuditChain as Chain
from genoarch_review.permissions import metadata_only, needs_footnote
from genoarch_review.vocab import ACTIONS_AUDIT, ROLES

# Typed again from the table in SL08 2.3, row by row, in the order Owner, Analyst, Reviewer, Commenter, Reader, Auditor.
SPEC_TABLE = {
    "view_version": "Y Y Y Y Y meta",
    "notes_read_write": "Y Y Y Y - -",
    "decisions_edit_submit_recall": "Y Y - - - -",
    "second_read_endorse": "- - Y1 - - -",
    "lock_reopen_withdraw": "Y - - - - -",
    "share_grant_revoke": "Y - - - - -",
    "local_exports": "Y Y Y - - -",
    "external_export_prepare": "Y2 - - - - -",
    "match_import_triage_panels": "Y Y - - - -",
    "case_timeline": "Y Y Y - - meta",
    "workspace_audit_views": "- - - - - Y",
    "delete_case": "Y - - - - -",
}


def test_every_cell_of_the_matrix_equals_the_spec_table():
    assert tuple(MATRIX) == tuple(SPEC_TABLE) == ACTIONS
    for action, row in SPEC_TABLE.items():
        for role, expected in zip(ROLES, row.split()):
            assert cell(action, role) == expected, (action, role)
    assert len(ACTIONS) * len(ROLES) == 72


def test_allowed_reads_the_cells_and_footnote_cells_need_the_callers_test():
    assert allowed("lock_reopen_withdraw", "owner") and not allowed("lock_reopen_withdraw", "analyst")
    assert not allowed("second_read_endorse", "reviewer") and allowed("second_read_endorse", "reviewer", footnote_ok=True)
    assert not allowed("external_export_prepare", "owner") and allowed("external_export_prepare", "owner", footnote_ok=True)
    assert not allowed("second_read_endorse", "owner", footnote_ok=True)  # a dash stays a dash
    assert not allowed("view_version", "auditor") and metadata_only("view_version", "auditor") and metadata_only("case_timeline", "auditor")
    assert (
        needs_footnote("second_read_endorse", "reviewer") == 1
        and needs_footnote("external_export_prepare", "owner") == 2
        and needs_footnote("delete_case", "owner") is None
    )


def test_an_unknown_action_or_role_is_an_error_never_an_allow():
    with pytest.raises(KeyError):
        allowed("approve_everything", "owner")
    with pytest.raises(KeyError):
        allowed("delete_case", "admin")


def test_no_role_can_both_decide_and_second_read():
    for role in ROLES:
        assert not (allowed("decisions_edit_submit_recall", role) and allowed("second_read_endorse", role, footnote_ok=True))


def row(chain: AuditChain, n: int = 1, **kw):
    return chain.append("note.create", actor="acct_a", case_id="case_synth00001", at=f"2026-12-06T09:00:0{n}Z", detail=kw or {"note_id": f"note_{n}"})


def test_rows_chain_and_verify_and_the_first_row_links_to_the_genesis_hash():
    chain = AuditChain()
    first, second = row(chain, 1), row(chain, 2)
    assert first["prev_hash"] == "0" * 64 and second["prev_hash"] == first["hash"] and len(chain) == 2
    assert verify_rows(list(chain.rows)) == []
    again = Chain.from_jsonl(chain.to_jsonl())
    assert again.rows == chain.rows and again.head_hash == chain.head_hash


def test_every_kind_of_tampering_is_found_by_the_chain():
    chain = AuditChain()
    for n in range(1, 5):
        row(chain, n)
    rows = [dict(r) for r in chain.rows]
    edited = [dict(r) for r in rows]
    edited[1] = {**edited[1], "actor": "acct_b"}
    assert (2, "HASH_MISMATCH") in verify_rows(edited)
    deleted = rows[:1] + rows[2:]
    assert any(code in ("PREV_HASH_MISMATCH", "BAD_SEQ") for _, code in verify_rows(deleted))
    swapped = [rows[1], rows[0]] + rows[2:]
    assert verify_rows(swapped)
    duplicated = rows + [rows[-1]]
    assert verify_rows(duplicated)
    assert verify_rows([{**rows[0], "extra": 1}]) == [(1, "BAD_FIELDS")]


def test_a_cut_tail_is_found_only_with_an_anchor():
    chain = AuditChain()
    for n in range(1, 4):
        row(chain, n)
    anchor = chain.anchor()
    cut = [dict(r) for r in chain.rows][:2]
    assert verify_rows(cut) == []  # the plain chain cannot see a cut tail
    assert verify_rows(cut, anchor=anchor) == [(2, "ANCHOR_MISMATCH")]
    assert verify_rows([dict(r) for r in chain.rows], anchor=anchor) == []


def test_a_chain_that_does_not_verify_is_refused_on_load():
    chain = AuditChain()
    row(chain)
    with pytest.raises(AuditRejected, match="AU-06"):
        Chain.from_jsonl(chain.to_jsonl().replace("acct_a", "acct_z"))


@pytest.mark.parametrize(
    "kwargs,rule",
    [
        ({"action": "note.rewrite"}, "AU-01"),
        ({"at": "2026-13-01T00:00:00Z"}, "AU-02"),
        ({"detail": {"Bad Key": "x"}}, "AU-03"),
        ({"detail": {"text": "free text with spaces"}}, "AU-04"),
        ({"detail": {"text": "name" + chr(64) + "example.invalid"}}, "AU-04"),
        ({"actor": "has space"}, "AU-05"),
        ({"case_id": "x" * 200}, "AU-05"),
    ],
)
def test_a_row_with_free_text_a_bad_time_or_an_unknown_action_is_refused_and_nothing_is_written(kwargs, rule):
    chain = AuditChain()
    args = {"action": "note.create", "actor": "acct_a", "case_id": "case_synth00001", "at": "2026-12-06T09:00:00Z", "detail": {}}
    args.update(kwargs)
    with pytest.raises(AuditRejected, match=rule):
        chain.append(args.pop("action"), **args)
    assert len(chain) == 0


def test_the_audit_actions_of_sl08_4_6_are_all_present():
    for name in (
        "note.create",
        "note.delete",
        "review.submit",
        "review.second_read",
        "review.endorse",
        "review.lock",
        "review.reopen",
        "review.withdraw",
        "share.view",
        "export.confirm_sent",
        "match.import",
        "match.triage",
        "panel.publish",
    ):
        assert name in ACTIONS_AUDIT
