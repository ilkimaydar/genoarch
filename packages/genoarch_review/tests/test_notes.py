"""Notes (backlog task 6; SL08 4.2): coded, anchored to an item key, screened before saving, append-only, private or case scope."""

import pytest
from genoarch_review import AuditChain, NoteBook, ScreenResult, screen_from_assess, verify_rows

from ._helpers import ANALYST, OWNER, T0, VersionStore, dossier

CANARY = "CANARY-ZEBRA-" + "7731"


def setup(screen="upper"):
    store = VersionStore()
    version = store.add(dossier())
    audit = AuditChain()
    stand_in = (lambda text: ScreenResult(True, text.upper(), "OK")) if screen == "upper" else screen
    return store, version, audit, NoteBook(screen=stand_in, audit=audit)


def add(book, version, n=1, **kw):
    args = {
        "note_id": f"n{n}",
        "version": version,
        "item_key": version.manifest[0].item_key,
        "motivation": "commenting",
        "scope": "case",
        "author": ANALYST,
        "role": "analyst",
        "at": T0,
        "body": "synthetic remark",
    }
    args.update(kw)
    return book.add(**args)


def test_a_note_stores_the_screened_text_and_the_item_hash_it_saw():
    _, version, audit, book = setup()
    out = add(book, version)
    assert out.ok and out.record.body == "SYNTHETIC REMARK" and out.record.item_hash_at_note == version.manifest[0].item_hash and out.record.status == "open"
    assert [r["action"] for r in audit.rows] == ["note.create"] and verify_rows(list(audit.rows)) == []


def test_without_a_screen_a_note_with_text_is_refused_and_a_tag_is_not():
    _, version, _, book = setup(screen=None)
    assert add(book, version).code == "NOTE_SCREEN_MISSING"
    assert add(book, version, 2, motivation="tagging", body=None, tag={"kind": "supports", "evidence_type": "segregation"}).ok


def test_a_screen_that_abstains_keeps_the_note_off_the_record():
    _, version, audit, book = setup(screen=lambda text: ScreenResult(False, None, "PRIV_IDENTIFIERS_REMAIN"))
    out = add(book, version)
    assert out.code == "NOTE_SCREEN_ABSTAINED" and "stays on your device" in out.message
    assert book.visible_to(version.case_id, viewer=ANALYST, role="analyst") == () and len(audit) == 0


def test_roles_and_scope_decide_who_reads_a_note():
    _, version, _, book = setup()
    add(book, version, 1, scope="private")
    add(book, version, 2, scope="case", author=OWNER, role="owner")
    mine = book.visible_to(version.case_id, viewer=ANALYST, role="analyst")
    theirs = book.visible_to(version.case_id, viewer="acct_commenter", role="commenter")
    assert {n.note_id for n in mine} == {"n1", "n2"} and {n.note_id for n in theirs} == {"n2"}
    for role in ("reader", "auditor"):
        assert book.visible_to(version.case_id, viewer=ANALYST, role=role) == ()
        assert add(book, version, 9, role=role).code == "ROLE_NOT_ALLOWED"
    assert add(book, version, 8, role="commenter").ok


def test_a_note_needs_a_known_item_a_new_id_and_an_existing_parent():
    _, version, _, book = setup()
    assert add(book, version, item_key="0" * 64).code == "UNKNOWN_ITEM"
    assert add(book, version, 1).ok and add(book, version, 1).code == "ILLEGAL_TRANSITION"
    assert add(book, version, 2, parent_id="missing").code == "NOTE_NOT_FOUND"
    assert add(book, version, 3, parent_id="n1").ok


@pytest.mark.parametrize(
    "kwargs,rule",
    [
        ({"body": None}, "NT-01"),
        ({"motivation": "tagging", "tag": None}, "NT-02"),
        ({"motivation": "assessing", "tag": {"kind": "contradicts"}, "body": None}, "NT-03"),
        ({"motivation": "commenting", "tag": {"kind": "supports"}}, "NT-01"),
    ],
)
def test_the_note_rules_are_refused_with_a_rule_id_and_never_echo_the_text(kwargs, rule):
    _, version, _, book = setup(screen=lambda t: ScreenResult(True, t, "OK"))
    out = add(book, version, **{"body": CANARY, **kwargs})
    assert out.code == "BAD_NOTE" and rule in out.message and CANARY not in out.message


def test_an_assessment_that_sets_an_item_aside_carries_a_reason_code():
    _, version, _, book = setup()
    assert add(book, version, 1, motivation="assessing", tag={"kind": "contradicts"}, body=None, reason_code="phenotype_mismatch").ok
    assert add(book, version, 2, motivation="assessing", tag={"kind": "supports"}, body=None).ok
    assert add(book, version, 3, motivation="assessing", tag={"kind": "not_relevant"}, body=None, reason_code="free text").code == "BAD_NOTE"


def test_resolution_is_an_appended_status_and_the_note_itself_never_changes():
    _, version, audit, book = setup()
    note = add(book, version).record
    assert book.status("n1") == "open"
    assert book.resolve("n1", actor=ANALYST, role="analyst", at="2026-12-07T09:00:00Z").ok
    assert book.status("n1") == "resolved" and note.status == "open"
    assert [e.status for e in book.status_history("n1")] == ["resolved"]
    assert book.resolve("n1", actor=ANALYST, role="analyst", at="2026-12-07T10:00:00Z").code == "ILLEGAL_TRANSITION"
    assert book.resolve("missing", actor=ANALYST, role="analyst", at=T0).code == "NOTE_NOT_FOUND"
    assert [r["action"] for r in audit.rows] == ["note.create", "note.resolve"]


def test_a_private_note_can_be_resolved_only_by_its_author():
    _, version, _, book = setup()
    add(book, version, scope="private")
    assert book.resolve("n1", actor=OWNER, role="owner", at=T0).code == "ROLE_NOT_ALLOWED"
    assert book.resolve("n1", actor=ANALYST, role="analyst", at=T0).ok


def test_only_case_scope_followups_go_to_l4_and_without_any_text():
    _, version, _, book = setup()
    tag = {"kind": "needs_followup", "evidence_type": "segregation"}
    add(book, version, 1, motivation="tagging", body=None, tag=tag)
    add(book, version, 2, motivation="tagging", body=None, tag=tag, scope="private")
    add(book, version, 3, motivation="tagging", body=None, tag={"kind": "supports"})
    add(book, version, 4)
    gaps = book.followups_for_l4(version.case_id)
    assert [g.note_id for g in gaps] == ["n1"] and "SYNTHETIC" not in repr(gaps)


def test_the_canary_in_a_note_body_reaches_no_audit_row_and_no_message():
    _, version, audit, book = setup(screen=lambda t: ScreenResult(True, t, "OK"))
    out = add(book, version, body=f"remark {CANARY}")
    assert out.ok
    assert CANARY not in audit.to_jsonl() and CANARY not in out.message and CANARY not in repr(book.followups_for_l4(version.case_id))


# The real adapter over genoarch_privacy.assess: it needs that package's data, so these two tests run only when `assess` can be imported and run.
PRIVACY_GOV = {
    "governance_id": "gov_synth00201",
    "record_version": 1,
    "data_class": "C2",
    "deid_method": "limited_data_set",
    "governance_hash": "6099c482dca0341ea442cd68ce0a256734a5781ade727fe8c587bbdf3ec7b207",
    "deployment_kind": "institution_hosted",
    "egress_ceiling": "E3",
    "processors_allowed": [],
    "generative_model_use": "none",
    "contains": {
        "genotype_data": False,
        "phenotype_terms": True,
        "free_text": True,
        "dates": True,
        "images": False,
        "family_members": True,
        "includes_minors": True,
    },
    "reid_tau": 0.05,
}


def privacy_screen(**kw):
    from genoarch_privacy import load_fixture_corpus, make_context, synthetic_label_table

    return screen_from_assess(
        case_id="case_synth00201", gov=PRIVACY_GOV, as_of="2026-12-23", corpus=load_fixture_corpus(), context=make_context(table=synthetic_label_table()), **kw
    )


def test_the_privacy_adapter_stores_the_redacted_text_not_the_original():
    screen = privacy_screen()
    result = screen("Pat Testcase seen 2026-03-14, mother 555-0100. Seizures since infancy.")
    assert result.ok and "Pat Testcase" not in result.text and "555-0100" not in result.text and "Seizures since infancy" in result.text
    _, version, _, book = setup(screen=screen)
    out = add(book, version, body="Pat Testcase seen 2026-03-14, mother 555-0100. Seizures since infancy.")
    assert out.ok and "Pat Testcase" not in out.record.body


def test_the_privacy_adapter_refuses_a_note_it_cannot_make_safe_at_an_outward_step():
    screen = privacy_screen(dest={"step": "E3", "service": "platform_worker", "payload": "text"})
    result = screen("Zxqwvbn Plmokn attended the clinic.")
    assert result.ok is False and result.text is None and result.code.startswith("PRIV_")
