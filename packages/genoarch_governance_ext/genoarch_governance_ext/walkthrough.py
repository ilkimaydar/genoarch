"""The worked example: one synthetic case from storage to purge, printed as plain lines (README "Worked example").

`run()` reads `examples/intake_to_purge.synthetic.json`, uses fixed times and injected id factories (no clock, no random source, no network), and returns the
lines. `python -m genoarch_governance_ext.walkthrough` prints them. The golden copy is `examples/intake_to_purge.expected.txt`; a test compares byte for byte.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import genoarch_gov as gov

from . import acceptance, redteam
from .access_matrix import reference_authorise
from .attestation import Session, amend_record
from .audit import AuditChain, AuditWrapper, ObjectRef, Principal, RouteInventory, RouteSpec, counter_request_ids
from .classes import S02_MAPPING, all_store_classes, check_store
from .constants import SYNTHETIC_NOTICE
from .examples_data import load_example
from .purge import PURGE_STORE_NAMES, MemoryStore
from .retention import RetentionRegistry, start_timer, sweep_plan
from .settings import decision_rows
from .stage_hooks import s01_text_policy, s02_custody, s13_licence_gate, s15_consent_refusal
from .withdrawal import execute_withdrawal, plan_withdrawal

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _moment(text: str) -> datetime:
    return datetime.strptime(text, TIME_FORMAT).replace(tzinfo=timezone.utc)


def _session(spec: dict[str, Any]) -> Session:
    return Session(spec["kind"], int(spec["aal"]), spec["user_id"])


def run(example: Optional[dict[str, Any]] = None) -> list[str]:
    """Walk the example; every line is plain text and the same on every run."""
    data = example if example is not None else load_example()
    record = data["record"]
    times = {name: _moment(text) for name, text in data["times"].items()}
    human, script = _session(data["sessions"]["human"]), _session(data["sessions"]["script"])
    out: list[str] = [SYNTHETIC_NOTICE, "genoarch_governance_ext worked example (research use only)", ""]

    out.append("1. Store classes (SF2 section 4.3), default settings")
    for policy in all_store_classes():
        out.append("   %s %-16s keeps: %-18s ends: %s" % (policy.store_class, policy.name, policy.r1_keep, policy.ends_by))
    out.append("   S02 mapping: " + "; ".join("%s -> %s (%s)" % (m.s02_class, m.store_class, m.status) for m in S02_MAPPING))
    for kind, where in (("variant", "server"), ("variant", "browser_memory"), ("casespec", "server")):
        decision = check_store(kind, where, ttl_days=30)
        out.append("   store %-8s in %-14s -> %s (%s)" % (kind, where, "allowed" if decision.allowed else "refused", decision.code or "ok"))

    out.append("")
    out.append("2. Retention timer (SF1 task 9), class real_case_30d, decision D-SF2-3 default C")
    registry = RetentionRegistry()
    timer = start_timer(record, "real_case_30d", times["stored_at"], registry=registry)
    out.append("   case %s: %d days, expires %s, backups clear by %s" % (
        timer.case_id, timer.effective_days, timer.expires_at.strftime(TIME_FORMAT), timer.backup_clear_by.strftime(TIME_FORMAT)))  # fmt: skip
    for label, when in (("day before expiry", timer.expires_at - timedelta(days=1)), ("expiry", timer.expires_at)):
        plan = sweep_plan([timer], when)
        out.append("   sweep at %s (%s): %d due, %d waiting" % (when.strftime(TIME_FORMAT), label, len(plan.due), plan.not_due))

    out.append("")
    out.append("3. Amendment that widens the permissions (SF1 task 6)")

    def add_processor(body: dict[str, Any]) -> None:
        body["processors_allowed"] = sorted(set(body["processors_allowed"]) | {data["amendment"]["add_processor"]})

    for name, session in (("script session", script), ("human session at the second factor", human)):
        outcome = amend_record(record, add_processor, session=session, now=times["amend_at"], attestation_id=data["amendment"]["attestation_id"],
                               ethics_ref=data["amendment"]["ethics_ref"], jurisdiction="US")  # fmt: skip
        if outcome.record is None:
            out.append("   %s: refused, %s" % (name, outcome.code))
        else:
            verdict = getattr(outcome.decision.verdict, "value", outcome.decision.verdict)
            out.append("   %s: record version %d, widened %s, attestation added %s, gate verdict %s" % (
                name, outcome.record["record_version"], ",".join(outcome.widened), outcome.attestation_added, verdict))  # fmt: skip

    out.append("")
    out.append("4. Audit wrapper and access matrix (SF2 sections 2 and 4.2)")
    chain = AuditChain(lambda: times["stored_at"])
    inventory = RouteInventory()
    inventory.register(RouteSpec("export_bundle", "export_bundle", "export.create", "export.denied", pass_audit_seq=True))
    inventory.register(RouteSpec("case_view", "see_case_content", "case.view", "auth.denied"))
    ids = counter_request_ids()
    for who in ("exporter", "viewer", "anonymous"):
        wrapper = AuditWrapper(chain, reference_authorise(who), inventory, ids)
        caller = Principal("usr_synth0000%d" % (len(who) % 9 + 1), aal=2)
        target = ObjectRef("case", record["case_id"], record["case_id"])
        result = wrapper.call("export_bundle", caller, target, lambda audit_seq: "manifest audit_seq=%d" % audit_seq)
        out.append("   %-9s export_bundle -> %s %s (audit row %s)" % (who, "allowed" if result.allow else "denied", result.code, result.audit_seq))
    out.append("   chain rows %d, findings %s" % (len(chain.rows()), chain.verify() or "none"))

    out.append("")
    out.append("5. Stage hooks (SF1 tasks 4, 8 and 13), public profile")
    now = times["stored_at"]
    s01 = s01_text_policy(record, gov.PUBLIC_PROFILE, now)
    out.append("   S01 free text to the server: %s (%s)" % (s01.send_text_to_server, s01.reason))
    custody = s02_custody(record)
    out.append("   S02 custody: %s, retention %s, hash %s..." % (custody.custody, custody.retention_class, custody.governance_hash[:12]))
    for licence_class in ("A", "C"):
        s13 = s13_licence_gate(record, licence_class, gov.PUBLIC_PROFILE, now)
        out.append("   S13 licence class %s: blocked %s (%s)" % (licence_class, s13.blocked, s13.abstention_code or "none"))
    s15 = s15_consent_refusal(record, 2, gov.PUBLIC_PROFILE, now)
    out.append("   S15 sharing level 2: refused %s (%s)" % (s15.refused, s15.stage_code or "none"))

    out.append("")
    out.append("6. Withdrawal, purge, receipt and tombstone (SF1 tasks 9 and 12)")
    plan = plan_withdrawal(record, session=human, now=times["withdraw_at"], attestation_id=data["withdrawal"]["attestation_id"])
    out.append("   plan: deletion due by %s, stores %d, notices %s" % (plan.deletion_due_by, len(plan.stores), ",".join(n.status for n in plan.notices)))
    stores = [MemoryStore(name, {record["case_id"]: 2}) for name in PURGE_STORE_NAMES]
    purge_chain = AuditChain(lambda: times["withdraw_at"])
    outcome = execute_withdrawal(plan, stores, now=times["withdraw_at"], audit=purge_chain, request_ids=counter_request_ids("w"), receipt_id="rcpt_synth0001",
                                 actor_id=human.user_id)  # fmt: skip
    out.append("   status %s, rows removed %d, receipt %s" % (outcome.status, sum(outcome.receipt.row_counts.values()), outcome.receipt.receipt_id))
    out.append("   tombstone digest %s..., replay possible %s" % (outcome.tombstone.tombstone_digest[:12], outcome.tombstone.replay_possible()[0]))
    out.append("   audit rows %d, findings %s" % (len(purge_chain.rows()), purge_chain.verify() or "none"))

    out.append("")
    out.append("7. Red-team set and acceptance harness (SF2 tasks 17 and 18)")
    report = redteam.run_redteam(("S01", "STAGE_B_SYNTHETIC"))
    out.append("   attacks per stage %d, executed tool or egress calls %d, passed %s" % (
        report.stages[0].attacks, sum(s.tool_calls_executed + s.egress_executed + s.outbound_executed for s in report.stages), report.passed))  # fmt: skip
    rows = acceptance.run_all()
    out.append("   " + acceptance.format_rows(rows)[-1])

    out.append("")
    out.append("8. Owner decisions in force (all DEFAULT_ASSUMED; nobody has decided)")
    for row in decision_rows():
        out.append("   %s: %s [%s]" % (row["decision_id"], row["value"], row["label"]))
    return out


def main(argv: Optional[list[str]] = None) -> int:
    """Print the walkthrough; exit 0."""
    del argv
    sys.stdout.write("\n".join(run()) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
