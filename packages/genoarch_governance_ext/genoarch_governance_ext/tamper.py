"""Tamper simulation for the audit chain (SF2 acceptance test AT-3; SF2 section 4.2 "Limits").

Builds a synthetic chain, applies each class of change, and records which are detected and by which check. SF2 section 4.2 ran 10,000 events with anchors
every 1,000 and 100 trials per class; this module runs a REDUCED size (default 1,000 events, anchors every 100 up to 900, 10 random trials per class plus one
trial placed inside the unanchored tail) so a CI run takes well under a second. The SF2 figures (200/200, 273/273, 0/27, 0/100, 100/100, 1/1) are NOT reproduced
here; this run checks the same classes and the same limits at the smaller size, and its own counts are what it prints.

The limits it demonstrates, which are properties of a hash chain and not defects: a rewrite with every later hash recomputed is caught only inside the anchored
range; dropping the last events is caught only when the log ends before the last anchor; an action that was never logged leaves no row at all (class M8, not
simulated: the route-inventory test in `audit.RouteInventory` is the control).
"""

from __future__ import annotations

import copy
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from .audit import GENESIS, AuditChain, row_hash, verify_rows

_EVENTS = (
    ("case.view", {}),
    ("run.start", {"tier": "t1"}),
    ("export.create", {"kind": "bundle", "profile": "internal"}),
    ("grant.create", {"flags": "see+run", "expires_days": "7"}),
    ("key.use", {"provider": "llm_a", "key_id": "k-01", "purpose": "s01_rank"}),
    ("export.denied", {"kind": "bundle", "reason": "no_export_right"}),
    ("consent.attest", {"scope": "level1", "basis": "consent", "version": "v1"}),
)
CLASSES = (
    "M0 control: untouched log",
    "M1 edit one event, no rehash",
    "M2 edit one event, rehash everything after it",
    "M3 delete one event, no renumber, no rehash",
    "M4 delete one event, renumber and rehash after it",
    "M5 insert a forged event, renumber and rehash after it",
    "M6a drop the last events, inside the unanchored tail",
    "M6b drop the last events, past the last anchor",
    "M7 replace the whole log by a forged chain",
)


def make_rows(n: int, seed: int) -> list[dict[str, Any]]:
    """`n` synthetic rows from a seeded generator; time advances one second a row from a fixed start (no clock read)."""
    rnd = random.Random(seed)
    state = {"i": 0}
    start = datetime(2026, 12, 23, 0, 0, 0, tzinfo=timezone.utc)

    def clock() -> datetime:
        state["i"] += 1
        return start + timedelta(seconds=state["i"])

    chain = AuditChain(clock)
    for i in range(1, n + 1):
        action, detail = _EVENTS[rnd.randrange(len(_EVENTS))]
        chain.append(
            actor_type="user", actor_id="usr_synth%05d" % rnd.randrange(50), action=action, object_type="case", object_id="c-%d" % rnd.randrange(400),
            case_id=None, outcome="denied" if action.endswith("denied") else "allowed", request_id="req-%d" % i, detail=detail,
        )  # fmt: skip
    return chain.rows()


def _rehash_from(rows: list[dict[str, Any]], index: int) -> list[dict[str, Any]]:
    out = rows[:index]
    prev = bytes.fromhex(out[-1]["row_hash"]) if out else GENESIS
    for row in rows[index:]:
        fresh = dict(row)
        fresh["prev_hash"] = prev.hex()
        fresh["row_hash"] = row_hash(prev, fresh).hex()
        out.append(fresh)
        prev = bytes.fromhex(fresh["row_hash"])
    return out


def _renumber(rows: list[dict[str, Any]], index: int) -> None:
    for j in range(index, len(rows)):
        rows[j]["seq"] = j + 1


def simulate(n: int = 1000, trials: int = 10, anchor_every: int = 100, seed: int = 20261223) -> dict[str, dict[str, Any]]:
    """Run every class. Returns `{class: {trials, detected, covered: [n, detected], uncovered: [n, detected], by: {check: count}}}`."""
    rnd = random.Random(seed)
    base = make_rows(n, seed)
    last_anchor = (n - n // 10) // anchor_every * anchor_every  # leaves about a tenth of the log unanchored
    anchors = [{"seq": s, "head_hash": base[s - 1]["row_hash"]} for s in range(anchor_every, last_anchor + 1, anchor_every)]
    result: dict[str, dict[str, Any]] = {}

    def record(name: str, rows: list[dict[str, Any]], position: int = 0) -> None:
        findings = verify_rows(rows, anchors)
        entry = result.setdefault(name, {"trials": 0, "detected": 0, "covered": [0, 0], "uncovered": [0, 0], "by": {}})
        entry["trials"] += 1
        entry["detected"] += bool(findings)
        if findings:
            entry["by"][findings[0][1]] = entry["by"].get(findings[0][1], 0) + 1
        if position:
            side = "covered" if position <= last_anchor else "uncovered"
            entry[side][0] += 1
            entry[side][1] += bool(findings)

    record(CLASSES[0], copy.deepcopy(base))
    positions = [rnd.randrange(1, n - 10) for _ in range(trials)] + [n - 20]
    for p in positions:
        edit = copy.deepcopy(base)
        edit[p]["outcome"] = "allowed" if edit[p]["outcome"] == "denied" else "denied"
        record(CLASSES[1], edit)
        record(CLASSES[2], _rehash_from(edit, p), p + 1)
        gone = copy.deepcopy(base)
        del gone[p]
        record(CLASSES[3], gone)
        _renumber(gone, p)
        record(CLASSES[4], _rehash_from(gone, p), p + 1)
        forged = copy.deepcopy(base)
        fake = dict(forged[p])
        fake["action"], fake["detail"] = "export.create", {"kind": "bundle", "profile": "internal"}
        forged.insert(p, fake)
        _renumber(forged, p)
        record(CLASSES[5], _rehash_from(forged, p), p + 1)
        record(CLASSES[6], copy.deepcopy(base[: n - rnd.randrange(1, n - last_anchor)]))
        record(CLASSES[7], copy.deepcopy(base[: n - rnd.randrange(n - last_anchor + 1, n - last_anchor + 4 * anchor_every)]))
    record(CLASSES[8], make_rows(n, seed + 1))
    return result


def expectations(result: dict[str, dict[str, Any]]) -> list[tuple[str, bool]]:
    """The rule each class must meet, as (statement, met). Detection inside the anchored range and none outside it is the documented limit."""
    r = result
    always = (CLASSES[1], CLASSES[3], CLASSES[7], CLASSES[8])
    rewrite = (CLASSES[2], CLASSES[4], CLASSES[5])
    out = [("the untouched log raises no finding", r[CLASSES[0]]["detected"] == 0)]
    out += [("%s is always detected" % name.split(" ")[0], r[name]["detected"] == r[name]["trials"]) for name in always]
    out += [
        (
            "%s is detected whenever the rewrite is inside the anchored range" % name.split(" ")[0],
            r[name]["covered"][0] > 0 and r[name]["covered"][1] == r[name]["covered"][0],
        )
        for name in rewrite
    ]
    out += [
        ("%s is not detected inside the unanchored tail (the limit)" % name.split(" ")[0], r[name]["uncovered"][0] > 0 and r[name]["uncovered"][1] == 0)
        for name in rewrite
    ]
    out.append(("M6a is not detected (the limit)", r[CLASSES[6]]["detected"] == 0))
    return out
