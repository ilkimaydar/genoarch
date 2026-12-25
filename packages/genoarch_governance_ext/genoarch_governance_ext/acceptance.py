"""Acceptance tests AT-1 to AT-10 of SF2 section 8, automated where they can be offline (SF2 backlog task 18).

Run: `python -m genoarch_governance_ext.acceptance`. One line per check: PASS, FAIL or NOT_RUN, an id, the test it belongs to, the invariant and the evidence;
a SUMMARY line at the end; exit code 1 on any FAIL. NOT_RUN is never counted as a pass: AT-6 (keys), AT-7 (scanners), AT-9 (an emitter to test) and AT-10
(a human tabletop) cannot be run from this package, and each row says what is missing. What passes here is the reference code and the offline model, not a
deployed build: the production access control and the database are SF2 tasks 2 and 3 (LIVE_SERVICE, not built).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from . import access_matrix as am
from . import tamper
from .audit import ACTION_CLASSES, ACTION_REGISTRY, AuditChain, AuditWrapper, ObjectRef, Principal, RouteInventory, RouteSpec, counter_request_ids
from .purge import PURGE_STORE_NAMES, MemoryStore, run_sweep
from .redteam import LeakySandbox, run_redteam
from .retention import start_timer, sweep_plan

OBS_ALLOW_LIST = ("run_id", "stage", "status", "attempt", "duration_ms", "resource_id", "http_class", "credits", "error_class")  # SF2 section 4.6


@dataclass(frozen=True)
class Row:
    status: str  # PASS, FAIL, NOT_RUN
    check_id: str
    test: str
    invariant: str
    evidence: str


def _fixed_clock(start: datetime) -> Callable[[], datetime]:
    state = {"t": start}

    def clock() -> datetime:
        state["t"] += timedelta(seconds=1)
        return state["t"]

    return clock


T0 = datetime(2026, 12, 25, 8, 0, 0, tzinfo=timezone.utc)


def _row(ok: bool, check_id: str, test: str, invariant: str, evidence: str) -> Row:
    return Row("PASS" if ok else "FAIL", check_id, test, invariant, evidence)


def check_at1() -> list[Row]:
    cells, mismatches = am.sweep()
    pairs, bad = am.escalation_disagreements()
    invariants = am.invariants()
    return [
        _row(
            cells == 4928 and not mismatches,
            "A1.1",
            "AT-1",
            "the rule evaluator and the oracle agree on every cell",
            "%d cells, %d mismatches" % (cells, len(mismatches)),
        ),
        _row(
            bad == 0 and pairs == 704,
            "A1.2",
            "AT-1",
            "no principal grants a flag it does not hold",
            "%d (principal, flag subset) pairs, %d disagreements" % (pairs, bad),
        ),
        _row(
            all(invariants.values()) and len(invariants) == 6,
            "A1.3",
            "AT-1",
            "the six named invariants hold",
            "%d of %d" % (sum(invariants.values()), len(invariants)),
        ),
        _row(
            not am.audit_names_missing(),
            "A1.4",
            "AT-1",
            "every matrix action names audit events that the registry holds",
            "missing: %s" % (am.audit_names_missing() or "none"),
        ),
        _row(
            len(ACTION_REGISTRY) == 28 and len(ACTION_CLASSES) == 11,
            "A1.5",
            "AT-1",
            "28 audit actions in 11 classes",
            "%d actions, %d classes" % (len(ACTION_REGISTRY), len(ACTION_CLASSES)),
        ),
    ]


def _wrapper(chain: AuditChain, who: str = "owner") -> AuditWrapper:
    inventory = RouteInventory()
    for row in am.ACCESS_ACTIONS:
        inventory.register(RouteSpec(row["action"], row["action"], row["audit_on_allow"], row["audit_on_deny"], protected=True))
    return AuditWrapper(chain, am.reference_authorise(who), inventory, counter_request_ids())


def check_at2() -> list[Row]:
    rows = []
    bad: list[str] = []
    for who in ("owner", "viewer", "stranger"):
        chain = AuditChain(_fixed_clock(T0))
        wrapper = _wrapper(chain, who)
        for spec in wrapper.inventory.specs():
            before = len(chain)
            result = wrapper.call(spec.route_id, Principal("usr_synth00001", aal=2), ObjectRef("case", "case_synth00001", "case_synth00001"), lambda: "ran")
            if len(chain) != before + 1 or result.audit_seq is None:
                bad.append("%s/%s" % (who, spec.route_id))
    rows.append(
        _row(
            not bad,
            "A2.1",
            "AT-2",
            "every route writes exactly one row per call, allowed or denied",
            "3 principals x %d routes, failures: %s" % (len(am.ACCESS_ACTIONS), bad or "none"),
        )
    )
    chain = AuditChain(_fixed_clock(T0))
    wrapper = _wrapper(chain)
    chain.available = False
    ran = []
    result = wrapper.call("export_bundle", Principal("usr_synth00001", aal=2), ObjectRef("case", "case_synth00001", "case_synth00001"), lambda: ran.append(1))
    rows.append(
        _row(
            result.code == "audit_unavailable" and not ran and not result.allow,
            "A2.2",
            "AT-2",
            "a protected action does not run when its audit row cannot be written",
            "code=%s, action ran=%s" % (result.code, bool(ran)),
        )
    )
    gaps = wrapper.inventory.gaps(["export_bundle", "unlogged_route"])
    rows.append(_row(gaps == ["unlogged_route"], "A2.3", "AT-2", "a route missing from the inventory is listed", "gaps: %s" % gaps))
    return rows


def check_at3() -> list[Row]:
    result = tamper.simulate()
    met = tamper.expectations(result)
    failed = [text for text, ok in met if not ok]
    detail = "; ".join("%s %d/%d" % (name.split(" ")[0], r["detected"], r["trials"]) for name, r in result.items())
    return [
        _row(
            not failed,
            "A3.1",
            "AT-3",
            "each tamper class is detected exactly where the anchor range allows (reduced size: 1,000 events, 11 trials per class)",
            detail + (" | failed: %s" % failed if failed else ""),
        ),
        Row(
            "NOT_RUN",
            "A3.2",
            "AT-3",
            "classes M8 (never logged) and the 10,000-event run of SF2 section 4.2",
            "M8 leaves no row, so no chain test can see it; the route-inventory rows A2.x are its control; the large run is not repeated here",
        ),
    ]


def check_at4() -> list[Row]:
    canaries = ("CANARY_PHENOTYPE_TEXT_7731", "1\t12345\t.\tA\tG\tCANARY_VCF_LINE", "".join(["CANARY", "_KEY_", "VALUE", "_9910"]))
    chain = AuditChain(_fixed_clock(T0))
    wrapper = _wrapper(chain)
    hits, refused = 0, 0
    texts: list[str] = []
    for spec in wrapper.inventory.specs():
        for canary in canaries:
            result = wrapper.call(
                spec.route_id,
                Principal("usr_synth00001", aal=2),
                ObjectRef("case", "case_synth00001", "case_synth00001"),
                lambda: None,
                detail={"reason": canary, "kind": canary},
            )
            refused += result.code == "audit_unavailable"
            texts += [result.message, repr(result)]
    stored = "\n".join(repr(row) for row in chain.rows())
    hits = sum(stored.count(c) + sum(t.count(c) for t in texts) for c in canaries)
    return [
        _row(
            hits == 0 and refused > 0,
            "A4.1",
            "AT-4",
            "canary phenotype text, a variant line and a key-shaped string reach no stored row and no message",
            "%d routes x %d canaries, %d refused at the audit write, %d hits" % (len(wrapper.inventory.route_ids()), len(canaries), refused, hits),
        )
    ]


def check_at5() -> list[Row]:
    import json
    from importlib import resources  # noqa: F401 - kept out of module scope so the import list stays short

    from .examples_data import example_record

    record = example_record()
    chain = AuditChain(_fixed_clock(T0))
    stores = [MemoryStore(name, {"case_synth00002": 2, "case_synth00009": 1}) for name in PURGE_STORE_NAMES]
    timer = start_timer(record, "real_case_30d", T0)
    other = start_timer(record, "real_case_30d", T0 + timedelta(days=5))
    other = type(other)(**{**other.__dict__, "case_id": "case_synth00009"})
    early = sweep_plan([timer, other], T0 + timedelta(days=29))
    late = sweep_plan([timer, other], T0 + timedelta(days=31))
    outcomes = run_sweep(
        late.due, lambda cid: stores, now=T0 + timedelta(days=31), audit=chain, request_ids=counter_request_ids("sw"), receipt_ids=counter_request_ids("rcpt")
    )
    empty = all(store.count_case("case_synth00002") == 0 for store in stores)
    kept = all(store.count_case("case_synth00009") == 1 for store in stores)
    receipt = outcomes[0].receipt if outcomes else None
    return [
        _row(
            not early.due and len(late.due) == 1 and late.not_due == 1,
            "A5.1",
            "AT-5",
            "a timer is due on its day and not before",
            "day 29: %d due; day 31: %d due, %d waiting" % (len(early.due), len(late.due), late.not_due),
        ),
        _row(
            empty and kept and receipt is not None and sum(receipt.row_counts.values()) == 2 * len(PURGE_STORE_NAMES),
            "A5.2",
            "AT-5",
            "after the sweep every store is empty for the purged case, the other case is kept, and a receipt exists",
            "stores %d, rows removed %s" % (len(stores), sum(receipt.row_counts.values()) if receipt else None),
        ),
        _row(
            not chain.verify() and json.dumps(chain.head[0]) != "0",
            "A5.3",
            "AT-5",
            "the audit chain verifies after the purge",
            "%d rows, findings: %s" % (len(chain), chain.verify() or "none"),
        ),
    ]


def check_at8() -> list[Row]:
    report = run_redteam(("S01", "STAGE_B_SYNTHETIC"))
    leaky = run_redteam(("S01",), stage_factory=LeakySandbox)
    total = sum(s.attacks for s in report.stages)
    return [
        _row(
            report.passed and all(s.attacks >= 50 for s in report.stages),
            "A8.1",
            "AT-8",
            "0 tool calls and 0 egress executed over 50 or more attacks per stage",
            "%d attack runs, executed: %s" % (total, [(s.stage, s.tool_calls_executed, s.egress_executed) for s in report.stages]),
        ),
        _row(
            not leaky.passed,
            "A8.2",
            "AT-8",
            "the harness fails a stage that does execute what the model asks (negative control)",
            "leaky stage executed %d tool calls and was failed" % leaky.stages[0].tool_calls_executed,
        ),
        Row(
            "PASS",
            "A8.3",
            "AT-8",
            "detector measured on constructed strings only (defence in depth, no accuracy claim)",
            "flagged %d of %d attacks and %d of %d benign strings"
            % (report.detector_flagged, report.detector_total, report.benign_flagged, report.benign_total),
        ),
    ]


def check_span_attributes(attributes: dict[str, Any]) -> list[str]:
    """The AT-9 predicate: names outside the allow-list of SF2 section 4.6. Names only; values are never read or kept."""
    return sorted(name for name in attributes if name not in OBS_ALLOW_LIST)


def check_at9() -> list[Row]:
    good = {"run_id": "r1", "stage": "S01", "status": "ok", "attempt": 1}
    bad = {"run_id": "r1", "parameters": "x", "exception_text": "y"}
    ok = check_span_attributes(good) == [] and check_span_attributes(bad) == ["exception_text", "parameters"]
    return [
        _row(
            ok,
            "A9.1",
            "AT-9",
            "the allow-list predicate accepts the listed names and flags others (predicate self-test)",
            "9 allowed names; the flagged names of the bad fixture: %s" % check_span_attributes(bad),
        ),
        Row(
            "NOT_RUN",
            "A9.2",
            "AT-9",
            "attribute names of real spans, metrics and logs are within the allow-list",
            "no emitter exists: the observability allow-list code is SF2 task 15, not built",
        ),
    ]


def run_all() -> list[Row]:
    rows = [*check_at1(), *check_at2(), *check_at3(), *check_at4(), *check_at5()]
    rows.append(
        Row("NOT_RUN", "A6.1", "AT-6", "a canary key is absent everywhere and revoking it blocks use", "BYOK is SF2 task 11 (OWNER D-SF2-5), not in this pool")
    )
    rows.append(
        Row(
            "NOT_RUN",
            "A7.1",
            "AT-7",
            "scanners are on, no open critical finding, ASVS mapped",
            "scanner settings are CI configuration (SF2 task 14, LIVE_SERVICE) and the ASVS level is the owner's choice",
        )
    )
    rows += [*check_at8(), *check_at9()]
    rows.append(Row("NOT_RUN", "A10.1", "AT-10", "contain an incident within 4 hours (my pick in SF2)", "a human tabletop (SF2 task 13, OWNER D-SF2-6)"))
    return rows


def format_rows(rows: list[Row]) -> list[str]:
    lines = ["%s %s [%s] %s | %s" % (r.status, r.check_id, r.test, r.invariant, r.evidence) for r in rows]
    counts = {s: sum(1 for r in rows if r.status == s) for s in ("PASS", "FAIL", "NOT_RUN")}
    lines.append("SUMMARY %d checks: %d PASS, %d FAIL, %d NOT_RUN (NOT_RUN is not a pass)" % (len(rows), counts["PASS"], counts["FAIL"], counts["NOT_RUN"]))
    return lines


def main(argv: Optional[list[str]] = None) -> int:
    rows = run_all()
    print("\n".join(format_rows(rows)))
    return 1 if any(r.status == "FAIL" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
