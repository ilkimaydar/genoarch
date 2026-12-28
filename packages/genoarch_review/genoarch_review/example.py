"""The worked example of the README: one SYNTHETIC case walked through layer L8, from two runs of a dossier to an outward step. Not a real person.

`python -m genoarch_review.example examples/walkthrough.input.json` prints the lines in `examples/walkthrough.golden.txt`. The input file is written by
`build_input()` (`python -m genoarch_review.example --write-input PATH`), so the fixture can be regenerated; a test checks that the committed file is what
the generator writes. The timeline follows SL08 section 2.5 (two runs of one case, a diff, a retain and a reject, a second read, a lock, a pinned share,
a prepared outward file) with this package's own synthetic items; the hashes in the spec's example were never shipped and are not reproduced here.

The governance record is the SYNTHETIC C0 example of `genoarch_gov` (copied into `examples/`, unedited). Nothing is sent anywhere.
"""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

from genoarch_gov import check as gov_check
from genoarch_schema import sha256_hex

from . import (
    AuditChain,
    ExportLedger,
    NoteBook,
    Reference,
    ReviewPolicy,
    S15Dossier,
    ScreenResult,
    Session,
    ShareRegistry,
    Subject,
    VersionReview,
    VersionStore,
    apply_diff,
    bound_sha256,
    carry_notes,
    check_notebook,
    check_obsidian_links,
    decisions_sha256,
    describe_diff,
    diff_versions,
    evidence_tsv,
    export_bibtex,
    export_eln,
    export_notebook,
    export_obsidian,
    export_ris,
    genomic_interpretations,
    release_message,
    statement_sha256,
    verify_rows,
)
from .vocab import RUO_NOTICE

HEADER = "SYNTHETIC, not a real person"
CASE_ID = "case_synth00001"  # the case id of the SYNTHETIC C0 governance example


def _item(stage: str, subject: str, predicate: str, obj: str, source: str, value: Any, **extra: Any) -> dict[str, Any]:
    return {"stage": stage, "subject": subject, "predicate": predicate, "object": obj, "source": source, "value": value, **extra}


def build_input() -> dict[str, Any]:
    """The synthetic input: two assemblies of one dossier, the candidates, the accounts and the references. Every name and number is invented."""
    attribution = "SYNTHETIC attribution string for the invented ClinVar-like resource, shown exactly as the resource record gives it."
    s06 = _item(
        "S06",
        "SYNTHG1",
        "expression",
        "tissue_panel",
        "synthetic_expression_table",
        {"tissue": "synthetic_tissue", "level": "high"},
        label="expression",
        licence_class="D",
        link="https://example.invalid/synthetic/record/SYN-EXP-0001",
    )
    v1_items = [
        _item("S05", "SYNTHG1", "gate", "reconciliation", "s05_engine", {"verdict": "ABSTAINED", "score": 0.384, "threshold": 0.78}, label="gate"),
        s06,
        _item(
            "S04", "SYNTHG1", "clinvar_assertion", "assertion", "synthetic_clinvar_extract", {"assertion": "none"}, licence_class="B", attribution=attribution
        ),
        _item("S08", "SYNTHG1", "novelty_check", "novelty", "s08_engine", {"novelty": "absent"}),
    ]
    v2_items = [
        _item("S05", "SYNTHG1", "gate", "reconciliation", "s05_engine", {"verdict": "ABSTAINED", "score": 0.512, "threshold": 0.78}, label="gate"),
        s06,
        _item(
            "S04",
            "SYNTHG1",
            "clinvar_assertion",
            "assertion",
            "synthetic_clinvar_extract",
            {"assertion": "recorded"},
            licence_class="B",
            attribution=attribution,
        ),
        _item(
            "S04",
            "SYNTHG1",
            "clinvar_record",
            "record",
            "synthetic_clinvar_extract",
            {"accession": "SYN-REC-0001", "release": "2026-11-05"},
            licence_class="B",
            attribution=attribution,
        ),
    ]
    return {
        "header": HEADER,
        "synthetic": True,
        "case_id": CASE_ID,
        "governance_record": "cgr_c0_public_case.synthetic.json",
        "accounts": {"owner": "acct_owner_o", "analyst": "acct_analyst_a", "reviewer": "acct_reviewer_b", "collaborator": "acct_collab_c"},
        "candidates": ["SYNTHG1", "SYNTHG2"],
        "v1": {
            "run_id": "run_syn_0001",
            "profile": "internal",
            "knowledge_asof": "2026-10-01",
            "assembled_at": "2026-12-02T09:00:00Z",
            "pins": [{"resource": "synthetic_clinvar_extract", "version": "2026-10-01"}],
            "items": v1_items,
        },
        "v2": {
            "run_id": "run_syn_0002",
            "profile": "partner_share",
            "knowledge_asof": "2026-11-05",
            "assembled_at": "2026-12-06T09:00:00Z",
            "pins": [{"resource": "synthetic_clinvar_extract", "version": "2026-11-05"}],
            "items": v2_items,
        },
        "references": [
            {
                "ref_id": "pmid35705716",
                "kind": "article",
                "authors": ["Jacobsen, Julius O. B. and others"],
                "title": "The {GA4GH} Phenopacket schema defines a computable representation of clinical data",
                "journal": "Nature Biotechnology",
                "year": 2022,
                "doi": "10.1038/s41587-022-01357-4",
            },
            {"ref_id": "pin_synthetic_clinvar", "kind": "dataset", "title": "synthetic_clinvar_extract", "version": "2026-11-05", "retrieved": "2026-12-06"},
            {"ref_id": "paper_doi_only", "kind": "article", "doi": "10.1000/synthetic.0001"},
        ],
    }


def _dossier(case_id: str, block: dict[str, Any]) -> S15Dossier:
    return S15Dossier.model_validate(
        {
            "case_id": case_id,
            "run_id": block["run_id"],
            "profile": block["profile"],
            "items": block["items"],
            "pins": block["pins"],
            "knowledge_asof": block["knowledge_asof"],
            "assembled_at": block["assembled_at"],
        }
    )


def run(data: dict[str, Any], governance_record: dict[str, Any]) -> list[str]:
    """Run the walkthrough and return the printed lines. Every time stamp comes from the input; nothing reads a clock."""
    out: list[str] = [data["header"], RUO_NOTICE]
    acct = data["accounts"]
    human = {name: Session(session_id=f"sess_{name}", kind="interactive_human") for name in acct}
    audit = AuditChain()
    store = VersionStore()
    case = data["case_id"]

    # 1. Two runs of one case.
    v1 = store.add(_dossier(case, data["v1"]), origin="run")
    out.append(f"run 1: {v1.version_id} content {v1.content_sha256[:8]} items {len(v1.manifest)}")
    items1 = store.items(v1.version_id)
    anchor = next(item for item in items1 if item.predicate == "clinvar_assertion")

    def screen(text: str) -> ScreenResult:  # a stand-in for the SF3 screen (the real adapter is `screen_from_assess`); it only upper-cases nothing
        return ScreenResult(True, text, "OK")

    book = NoteBook(screen=screen, audit=audit)
    note = book.add(
        note_id="note_1",
        version=v1,
        item_key=anchor.key(),
        motivation="tagging",
        scope="case",
        author=acct["analyst"],
        role="analyst",
        at="2026-12-05T10:00:00Z",
        tag={"kind": "needs_followup", "evidence_type": "segregation"},
    )
    gaps = book.followups_for_l4(case)
    out.append(f"note {note.record.note_id}: tag needs_followup, to L4 as asserted_by={gaps[0].asserted_by} calibrated={gaps[0].calibrated}")

    v2 = store.add(_dossier(case, data["v2"]), origin="reanalysis", parent_id=v1.version_id)
    items2 = store.items(v2.version_id)
    diff = diff_versions(v1, v2, cause={"source": "S08 delta, shown as given", "changed_resource": "synthetic_clinvar_extract"})
    counts = {kind: sum(1 for e in diff.entries if e.change == kind) for kind in ("added", "removed", "changed")}
    out.append(f"run 2: {v2.version_id} content {v2.content_sha256[:8]} items {len(v2.manifest)}")
    out.append(f"diff {diff.diff_sha256[:8]}: added {counts['added']}, changed {counts['changed']}, removed {counts['removed']}, unchanged {diff.unchanged}")
    out.extend("  " + line for line in describe_diff(diff, items1, items2))
    out.append(f"apply diff to run 1 gives run 2: {apply_diff(v1.manifest, diff) == v2.manifest}")
    carried = carry_notes([note.record], v2)[0]
    out.append(f"note {carried.note_id} on run 2: {carried.state} ({carried.display})")

    # 2. Decisions, second read, lock.
    candidates = [Subject(gene=name) for name in data["candidates"]]
    policy = ReviewPolicy(policy_id="policy_default")
    review = VersionReview.open(
        v2, policy, candidates, actor=acct["analyst"], session=human["analyst"], at="2026-12-08T09:00:00Z", request_id="req_open", audit=audit
    )
    kw = {"role": "analyst", "session": human["analyst"], "at": "2026-12-08T09:05:00Z"}
    review.record_decision(actor=acct["analyst"], request_id="req_d1", subject=candidates[0], decision="retain", **kw)
    review.record_decision(actor=acct["analyst"], request_id="req_d2", subject=candidates[1], decision="reject", reason_code="phenotype_mismatch", **kw)
    mistaken = review.submit(actor=acct["analyst"], request_id="req_submit_0", reviewer=acct["analyst"], **kw)
    out.append(f"submit naming the author as reviewer: {mistaken.code}, bound {review.bound_hash[:8]}")
    own = review.open_second_read(actor=acct["analyst"], role="reviewer", session=human["analyst"], at="2026-12-08T09:10:00Z", request_id="req_self")
    out.append(f"second read by the author: {own.code}: {own.message}")
    recalled = review.recall(
        actor=acct["owner"], role="owner", session=human["owner"], at="2026-12-08T09:15:00Z", request_id="req_recall", reason="reviewer_reassigned"
    )
    out.append(f"owner recalls: {recalled.code}, state {review.state}, bound hash cleared {review.bound_hash is None}")
    submitted = review.submit(actor=acct["analyst"], request_id="req_submit", reviewer=acct["reviewer"], **kw)
    out.append(f"submit naming the reviewer: {submitted.code}, bound {review.bound_hash[:8]}")
    flipped = bound_sha256(
        v2.content_sha256,
        decisions_sha256([d.model_copy(update={"decision": "retain", "reason_code": None}) if d.subject.gene == "SYNTHG2" else d for d in review.decisions]),
        policy.digest(),
    )
    out.append(f"flipping the reject to retain would bind {flipped[:8]}, so endorsement would be refused: {flipped != review.bound_hash}")
    rkw = {"role": "reviewer", "session": human["reviewer"]}
    review.open_second_read(actor=acct["reviewer"], at="2026-12-10T09:00:00Z", request_id="req_open2", **rkw)
    verdicts = {"SYNTHG1": "agree", "SYNTHG2": "agree"}
    endorsed = review.endorse(
        actor=acct["reviewer"],
        at="2026-12-10T09:30:00Z",
        request_id="req_endorse",
        verdicts=verdicts,
        statement_sha256=statement_sha256("SYNTHETIC investigator statement"),
        **rkw,
    )
    out.append(f"endorse: {endorsed.code} ({endorsed.message})")
    locked = review.lock(actor=acct["owner"], role="owner", session=human["owner"], at="2026-12-11T09:00:00Z", request_id="req_lock")
    out.append(f"lock: {locked.code}, state {review.state}, single_reader {review.single_reader}")
    out.append(f"computed evidence unchanged by the review: {_dossier(case, data['v2']).content_sha256() == v2.content_sha256}")
    out.append(
        "decisions as Phenopacket statuses: "
        + ", ".join(f"{r['gene']['symbol']}={r['interpretationStatus']}" for r in genomic_interpretations(review.decisions, subject_id="SYN-SUBJ-0001"))
    )

    # 3. A pinned read-only share for the outside collaborator.
    shares = ShareRegistry(audit=audit)
    granted = shares.grant(
        grant_id="grant_1",
        record=governance_record,
        version=v2,
        grantee=acct["collaborator"],
        flags=("see",),
        actor=acct["owner"],
        role="owner",
        session=human["owner"],
        at="2026-12-11T09:30:00Z",
        expires_at="2027-01-10T09:30:00Z",
    )
    out.append(f"share: {granted.code}; {granted.message}")
    seen = shares.view("grant_1", presenter=acct["collaborator"], at="2026-12-12T08:00:00Z", version=v2, items=items2)
    out.append(f"collaborator view: {seen.code}, {len(seen.record.items)} items, watermark {seen.record.watermark[:30]}")
    klass_d = [i for i in seen.record.items if i["licence_class"] == "D"][0]
    out.append(f"class D item leaves as id and link only: {sorted(klass_d)}")
    later = shares.view("grant_1", presenter=acct["collaborator"], at="2027-01-11T08:00:00Z", version=v2, items=items2)
    out.append(f"view after expiry: {later.code}")

    # 4. Exports, then the outward step: a draft, one human confirmation, one recorded assertion.
    ledger = ExportLedger(audit=audit)
    payload = {"test": True, "draft": "SYNTHETIC node file", "content_sha256": v2.content_sha256}
    secret = "YOUR_TOKEN_HERE_0001"
    issued = ledger.issue_token(
        secret=secret,
        case_id=case,
        version_id=v2.version_id,
        destination="third_party_node",
        payload_sha256=sha256_hex(payload),
        actor=acct["owner"],
        role="owner",
        session=human["owner"],
        at="2026-12-12T09:00:00Z",
    )
    out.append(f"{release_message('SYNTHETIC-NODE')} -> token {issued.code}")
    prepared = ledger.prepare(
        secret=secret,
        export_id="exp_node_1",
        record=governance_record,
        version=v2,
        kind="node_file",
        destination="third_party_node",
        payload=payload,
        actor=acct["owner"],
        role="owner",
        session=human["owner"],
        at="2026-12-12T09:02:00Z",
    )
    out.append(f"prepare: {prepared.code}, state {prepared.record.state}, audit_seq {prepared.record.audit_seq}")
    replay = ledger.prepare(
        secret=secret,
        export_id="exp_node_2",
        record=governance_record,
        version=v2,
        kind="node_file",
        destination="third_party_node",
        payload=payload,
        actor=acct["owner"],
        role="owner",
        session=human["owner"],
        at="2026-12-12T09:03:00Z",
    )
    out.append(f"replay of the same action: {replay.code}")
    api = ledger.prepare(
        secret=secret,
        export_id="exp_node_3",
        record=governance_record,
        version=v2,
        kind="node_file",
        destination="third_party_node",
        payload=payload,
        actor=acct["owner"],
        role="owner",
        session=Session(session_id="sess_key", kind="api_key"),
        at="2026-12-12T09:03:30Z",
    )
    out.append(f"attempt from an API-key session: {api.code}")
    said = ledger.confirm_sent("exp_node_1", user_ref="SYN-NODE-REF-0001", actor=acct["owner"], role="owner", session=human["owner"], at="2026-12-12T10:00:00Z")
    out.append(f"user says sent: {said.code}, state {said.record.state} (an assertion; the platform sent nothing)")
    out.append(f"stale after a newer run: {ledger.is_stale('exp_node_1', v1)}")

    refs = [Reference.model_validate(r) for r in data["references"]]
    bib, skipped = export_bibtex(refs, version=v2, audit_seq=prepared.record.audit_seq)
    ris, _ = export_ris(refs, version=v2, audit_seq=prepared.record.audit_seq)
    folder = export_obsidian(v2, items2, audit_seq=prepared.record.audit_seq, review_state=review.state, decisions=review.decisions)
    notebook, _tsv = export_notebook(v2, items2, audit_seq=prepared.record.audit_seq)
    eln = export_eln(v2, items2, audit_seq=prepared.record.audit_seq)
    out.append(f"obsidian files {sorted(p.split('/')[-1] for p in folder)}, link problems {len(check_obsidian_links(folder))}")
    out.append(f"bibtex entries {bib.count('@article') + bib.count('@misc')}, ris records {ris.count('ER  - ')}, not written {len(skipped)}")
    with zipfile.ZipFile(io.BytesIO(eln)) as archive:
        eln_names = sorted(name.split("/", 1)[1] for name in archive.namelist())
    out.append(f"notebook problems {len(check_notebook(notebook))}, evidence rows {evidence_tsv(items2).count(chr(10)) - 1}, eln files {eln_names}")
    problems = verify_rows(list(audit.rows))
    out.append(f"audit rows {len(audit)}, chain problems {len(problems)}, actions {sorted({row['action'] for row in audit.rows})}")
    out.append(f"gate check on the record itself (export, level 1): {gov_check(governance_record, 'export', {'sharing_level': 1}, now=_now()).verdict.value}")
    return out


def _now() -> Any:
    from .timeutil import to_datetime

    return to_datetime("2026-12-12T09:00:00Z")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "--write-input":
        Path(args[1]).write_text(json.dumps(build_input(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return 0
    if len(args) != 1:
        print("usage: python -m genoarch_review.example INPUT.json | --write-input PATH", file=sys.stderr)
        return 2
    path = Path(args[0])
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("header") != HEADER:  # the shipped input carries the header; any other file is refused (VER15-31)
        print(f"refused: the input file must be a JSON object whose header is: {HEADER}", file=sys.stderr)
        return 2
    record = json.loads((path.parent / data["governance_record"]).read_text(encoding="utf-8"))
    print("\n".join(run(data, record)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
