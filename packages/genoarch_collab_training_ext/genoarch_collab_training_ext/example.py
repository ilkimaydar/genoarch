"""Worked example (README): one synthetic session through the panels, the matching file, an inbound reply, the inbox and a kind C case.

Run from the repository root with the package and its sibling packages on PYTHONPATH (the exact line is in the README):
`python -m genoarch_collab_training_ext.example FILE`. The output is plain text and is the same on every run: no clock is read, every time is a fixed string.
Nothing is sent and no service is contacted.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from genoarch_review import AuditChain, Session
from genoarch_training import demo_cases_dir

from ._base import EXAMPLE_HEADER, RUO_NOTICE
from .gallery import admit
from .inbox import DraftLog, Inbox, prepare_mailto
from .kinds import build_kind_c, lint_kind_c
from .matches import MatchBook, build_node_payload
from .panels import PanelStore, curated_input_stamp
from .settings import ExtSettings

T = "2026-12-25T09:00:00Z"
OWNER_SESSION = Session(session_id="sess_owner", kind="interactive_human")


def run(data: dict, settings: ExtSettings = ExtSettings()) -> list[str]:
    """Build the example report as a list of lines."""
    out = [EXAMPLE_HEADER, RUO_NOTICE, ""]
    audit = AuditChain()
    labels = {label.decision_id: label.line() for d in ("D-SL08-7", "D50", "D-SL11-1", "D-SL11-4") for label in settings.labels(d)}
    out += ["labels:"] + [f"  {labels[k]}" for k in sorted(labels)] + [""]

    panels = PanelStore(audit=audit, scope_id=data["workspace_id"], settings=settings)
    published = panels.publish(panel_id="panel_a", kind="prior_hits", source_type="imported", actor="acct_owner", role="owner", at=T, text=data["panel_file"])
    version = published.record
    out.append(
        f"panel {version.panel_id} v{version.n}: {len(version.entries)} symbols, hash {version.content_sha256[:12]}, "
        f"licence_status {version.source.licence_status}"
    )
    out.append(f"  release before terms: {panels.release_state('panel_a', 1).code}")
    panels.record_terms_read(panel_id="panel_a", n=1, licence_class="OPEN_CC_BY", actor="acct_owner", role="owner", session=OWNER_SESSION, at=T)
    out.append(f"  release after terms recorded as read: {panels.release_state('panel_a', 1).code}")
    stamp = curated_input_stamp([version], "filter")
    out.append(f"  run stamp: {stamp.input_class}, calibrated label allowed: {stamp.calibration_label_allowed}")

    book = MatchBook(audit=audit, case_id=data["case_id"], settings=settings)
    imported = book.import_matches(
        json.dumps(data["reply"]), node=data["node"], api_version=data["api_version"], imported_by="acct_owner", role="owner", session=OWNER_SESSION, at=T
    )
    out += ["", f"matches: {imported.code}, {len(imported.record)} new"]
    first = imported.record[0]
    book.triage(first.match_id, "reviewing", actor="acct_owner", role="owner", session=OWNER_SESSION, at=T)
    book.triage(first.match_id, "follow_up", actor="acct_owner", role="owner", session=OWNER_SESSION, at=T)
    for rec in book.records():
        out.append(
            f"  {rec.match_id}: triage {rec.triage}, features {rec.feature_count}, genomic {rec.genomic_feature_count}, "
            f"node score {rec.node_score} ({rec.node_score_note})"
        )
    out.append("  reply draft: " + book.reply_draft(first.match_id).record.splitlines()[0])

    node = build_node_payload(case_ref=data["case_id"], node=data["node"], settings=settings, **data["node_file"])
    leaves = node.record["what_leaves"]
    out += [
        "",
        f"node file: {node.code}, test {leaves['test']}, features {leaves['feature_count']}, "
        f"genes {leaves['genomic_feature_count']}, digest {leaves['payload_sha256'][:12]}",
    ]
    out.append("  " + node.record["notices"][-1])

    inbox, drafts = Inbox(), DraftLog(settings)
    message = inbox.post("match_imported", recipient="acct_owner", ref="ref_case_1", at=T, holders={"acct_owner"}).record
    out += ["", f"inbox: {message.body}"]
    address = "synthetic" + "@" + "example.invalid"  # built at run time so that no file holds an address
    link = prepare_mailto("invitation", to=address, ref="ref_case_1", at=T, log=drafts).record
    out.append(f"  mail draft: link starts {link[:7]}, log says {drafts.entries()[0].state}")

    base = json.loads((demo_cases_dir() / f"demo_case_{data['kind_c']['base_case']}.synthetic.json").read_text(encoding="utf-8"))
    spec = data["kind_c"]
    built = build_kind_c(
        base, case_number=spec["case_number"], seed=spec["seed"], spike_pos=spec["pos"], spike_ref=spec["ref"], spike_alt=spec["alt"], settings=settings
    )
    envelope = built.record
    out += ["", f"kind C {envelope['case_id']}: lint problems {len(lint_kind_c(envelope, settings))}, vcf digest {envelope['genotype']['vcf_digest'][:12]}"]
    out.append(f"  gallery under {settings.gallery_composition}: {admit(envelope, settings).verdict}")
    out.append(f"  external spiker: {envelope['genotype']['spiker']['status']}")
    out += ["", f"audit rows: {len(audit)}, chain head {audit.head_hash[:12]}"]
    return out


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m genoarch_collab_training_ext.example <session.synthetic.json>", file=sys.stderr)
        return 2
    data = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    if data.get("synthetic_notice") != EXAMPLE_HEADER:
        print("refused: the input does not carry the synthetic notice", file=sys.stderr)
        return 2
    print("\n".join(run(data)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
