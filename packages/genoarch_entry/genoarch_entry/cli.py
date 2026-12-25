"""The worked examples as two small commands (research use only; every input is SYNTHETIC).

    python -m genoarch_entry question examples/question_run.input.synthetic.json
    python -m genoarch_entry consent examples/consent_run.input.synthetic.json withdrawn

Both commands read one input file, print a short, byte-stable summary and exit 0 (or 1 when the question or event was refused). Neither reads a clock, an
environment variable or a network: the question runs on the SYNTHETIC replay client, and the consent time is the event's own `effective_at` unless `--now`
is given.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .allowlist import AllowList
from .audit import verify_rows
from .consent import ConsentCase, asof_replay
from .dossier import run_question
from .egress import ReplayStepClient

HEADER_KEY = "header"
MARKER = "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"


def _load(path: str) -> Dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("example_marker") != MARKER or not str(data.get(HEADER_KEY, "")).startswith("SYNTHETIC"):
        raise SystemExit("refused: the input file does not carry the SYNTHETIC header")
    return data


def question_report(data: Dict[str, Any], *, owner_flag: bool = False) -> List[str]:
    """The lines printed for one question input (also used by the tests and the golden file)."""
    allow = AllowList.from_mapping(data["allowlist"])
    client = ReplayStepClient()
    run = run_question(
        data["question"], allow, data["gate_records"], data.get("audience", "outside"), client, attestation_made=True, drug_development_research=owner_flag
    )
    if run.dossier is None:
        return ["refused " + str(run.check.code), str(run.check.text)]
    dossier = run.dossier
    lines = [
        "SYNTHETIC question %s, audience %s, allow-list %s" % (dossier["case"]["question_id"], dossier["run"]["audience"], dossier["run"]["allowlist_version"])
    ]
    for envelope in dossier["envelopes"]:
        lines.append("%s %s %s" % (envelope["stage"], envelope["status"], envelope.get("skip_reason") or envelope.get("code") or "ok"))
    lines.append("sub_blocks %s" % ",".join(dossier["sub_blocks"]) if dossier["sub_blocks"] else "sub_blocks none")
    lines.append("sent %d payloads, identifiers only: %s" % (len(run.egress), ", ".join(json.loads(p)["stage"] for p in run.egress)))
    lines.append("governance %s %s %s" % (dossier["governance"]["kind"], dossier["governance"]["data_class"], dossier["governance"]["egress_ceiling"]))
    lines.append(dossier["sentence"])
    lines.append("dossier_digest " + dossier["dossier_digest"])
    return lines


def consent_report(data: Dict[str, Any], event_key: str, actor_key: str, now: Optional[str]) -> List[str]:
    """The lines printed for one consent event applied to the scenario case."""
    case = ConsentCase(data["chain"], data["artefacts"])
    event = data["events"][event_key]
    moment = now or event["effective_at"]
    before = case.head
    result = case.apply(event, data["actors"][actor_key], now=moment)
    lines = ["SYNTHETIC consent event %s (%s) by %s" % (event["event_id"], event["kind"], actor_key)]
    if not result.ok:
        return lines + ["refused " + str(result.code), str(result.text)]
    lines.append("record version %d -> %d, status %s -> %s" % (before.record_version, case.head.record_version, before.status, case.head.status))
    lines.append("receipts %d" % len(result.receipts))
    for receipt in result.receipts:
        lines.append("  %s %s %s audit_seq %d" % (receipt.artefact_kind, receipt.action, receipt.outcome, receipt.audit_seq))
    queued = [a for a in case.artefacts if a.state == "purge_queued"]
    if queued:
        lines.append("purge queued %d, due %s" % (len(queued), queued[0].purge_due))
    for art in case.artefacts:
        if art.kind == "export_sent":
            lines.append("sent export state %s, consent_void %s, recipient_notice_due %s" % (art.state, art.consent_void, art.recipient_notice_due))
    lines.append(
        "use run %s, use export %s"
        % (" ".join(str(x) for x in case.use_decision("run", moment)), " ".join(str(x) for x in case.use_decision("export", moment)))
    )
    lines.append("as-of replay " + asof_replay(case.head))
    lines.append(str(result.notice))
    lines.append("audit rows %d, chain problems %d" % (len(case.audit.rows), len(verify_rows(case.audit.rows))))
    return lines


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_entry", description="SX1 F1b and F1c worked examples (SYNTHETIC inputs only; research use only).")
    sub = parser.add_subparsers(dest="command", required=True)
    q = sub.add_parser("question", help="run a question input on the SYNTHETIC replay client")
    q.add_argument("input")
    q.add_argument("--purpose", action="store_true", help="switch the drug_development_research flag on for this question (step 11 needs it)")
    c = sub.add_parser("consent", help="apply one scenario event to the scenario case")
    c.add_argument("input")
    c.add_argument("event")
    c.add_argument("--actor", default="human_admin")
    c.add_argument("--now", default=None)
    args = parser.parse_args(argv)
    data = _load(args.input)
    lines = question_report(data, owner_flag=args.purpose) if args.command == "question" else consent_report(data, args.event, args.actor, args.now)
    sys.stdout.write("\n".join(lines) + "\n")
    return 1 if lines[0 if args.command == "question" else 1].startswith("refused") else 0
