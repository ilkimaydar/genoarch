"""AT-8 in the parts that need no server: a canary typed into a note must leave the record only where the user switched notes on."""

import json

from genoarch_review import (
    AuditChain,
    ExportLedger,
    NoteBook,
    ReviewPolicy,
    ScreenResult,
    ShareRegistry,
    VersionReview,
    VersionStore,
    carry_notes,
    diff_versions,
    export_bibtex,
    export_eln,
    export_notebook,
    export_obsidian,
    export_ris,
    genomic_interpretations,
    make_second_read_request,
)

from ._helpers import ANALYST, CASE, G1, HUMAN, OWNER, T0, dossier, gov_record, item

CANARY = "CANARY-HERON-" + "9042"


def test_a_canary_in_a_note_appears_only_in_the_note_book_and_in_exports_the_user_switched_notes_on():
    items = [item("gate", {"n": 1}), item("expression", stage="S06")]
    store = VersionStore()
    version = store.add(dossier(items))
    audit = AuditChain()
    book = NoteBook(screen=lambda t: ScreenResult(True, t, "OK"), audit=audit)
    assert book.add(
        note_id="n1",
        version=version,
        item_key=version.manifest[0].item_key,
        motivation="commenting",
        scope="case",
        author=ANALYST,
        role="analyst",
        at=T0,
        body=f"remark {CANARY}",
    ).ok
    notes = book.visible_to(CASE, viewer=ANALYST, role="analyst")
    review = VersionReview.open(version, ReviewPolicy(policy_id="policy_x"), [G1], actor=ANALYST, session=HUMAN, at=T0, request_id="req_o", audit=audit)
    review.record_decision(actor=ANALYST, role="analyst", session=HUMAN, at=T0, request_id="req_d", subject=G1, decision="retain")
    review.submit(actor=ANALYST, role="analyst", session=HUMAN, at="2026-12-07T09:00:00Z", request_id="req_s", reviewer="acct_reviewer")
    later = store.add(dossier([item("gate", {"n": 2}), item("expression", stage="S06")], run_id="run_2"), origin="reanalysis", parent_id=version.version_id)
    refs = []
    leaving = [
        repr(store.get(version.version_id)),
        repr(store.items(version.version_id)),
        audit.to_jsonl(),
        repr(review.events),
        repr(review.decisions),
        json.dumps(make_second_read_request(review, store.items(version.version_id))),
        repr(diff_versions(version, later)),
        repr(genomic_interpretations(review.decisions, subject_id="SYN-SUBJECT-1")),
        repr(carry_notes([], later)),
        "\n".join(
            export_obsidian(version, items, audit_seq=1, review_state="SUBMITTED", decisions=review.decisions, notes=notes, include_notes=False).values()
        ),
        export_notebook(version, items, audit_seq=1)[0],
        export_bibtex(refs, version=version, audit_seq=1)[0],
        export_ris(refs, version=version, audit_seq=1)[0],
        repr(export_eln(version, items, audit_seq=1, notes=notes, include_notes=False)),
    ]
    for text in leaving:
        assert CANARY not in text
    registry = ShareRegistry(audit=audit)
    assert registry.grant(
        grant_id="g1",
        record=gov_record(),
        version=version,
        grantee="acct_collab",
        flags=("see",),
        actor=OWNER,
        role="owner",
        session=HUMAN,
        at="2026-12-11T09:30:00Z",
        expires_at="2027-01-10T09:30:00Z",
    ).ok
    ledger = ExportLedger(audit=audit)
    assert CANARY not in registry.stored_text + ledger.stored_text + audit.to_jsonl()
    on = "\n".join(export_obsidian(version, items, audit_seq=1, review_state="SUBMITTED", notes=notes, include_notes=True).values())
    assert CANARY in on and CANARY in repr(book.visible_to(CASE, viewer=ANALYST, role="analyst"))
