"""The run-policy fields that S15 and S17 carry (task SX1-15, the consumer side that R12 left out; OWNER SX1-D6).

DEFAULT_ASSUMED SX1-D6(a): the settings-tried counter is read from the audit chain, so deleting run records cannot lower it. Option (b), the run records,
is built as ``counter_source="run_records"`` because the specification lists it as the alternative (and says deletion lowers it); option (c), no counter, is
not built.

``genoarch_runpolicy`` builds the header block, the counter and the record addendum. What was missing is the hand-over to the two consumers. S15's dossier
header takes the guard-released ``header_lines`` as they are. S17's ``Methods`` block keeps unknown keys (``extra="allow"``), so the policy goes there under
one key, ``run_policy``, without a change to ``genoarch_report``. The lines pass the shared output guard first (``release_header``), because a policy name
is user text; a name that reads as a directive is refused with the fixed text and nothing from the name.

The count is stamped when the run completes, not when it is read, so that a seal cannot drift (SX2 conflicts table); ``stamp`` is the dictionary to seal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from genoarch_runpolicy import RunPolicy, record_addendum, release_header, settings_tried
from genoarch_runpolicy.texts import render

from .decisions import label
from .registry import UnifiedAuditLog

COUNTER_SOURCES = ("audit_chain", "run_records")
COUNTER_SOURCE = "audit_chain"  # SX1-D6 option a; "run_records" is option b
METHODS_KEY = "run_policy"


@dataclass(frozen=True)
class PolicyFields:
    """What the two consumers receive. ``ok`` is False when the guard refused the header (``refusal`` then holds the fixed text and no input)."""

    ok: bool
    policy_hash: str
    settings_tried: Mapping[str, int]
    header_lines: Tuple[str, ...]
    stamp: Mapping[str, Any]
    counter_source: str
    refusal: Optional[Any]
    labels: Tuple[str, ...]


def count_settings(
    rows: Sequence[Mapping[str, Any]], case_id: str, spec: str, *, source: str = COUNTER_SOURCE, run_records: Iterable[Mapping[str, Any]] = ()
) -> Dict[str, int]:
    """``{version, case}``: distinct policies tried on this case version and on the whole case, from the audit rows (a) or the run records (b)."""
    if source not in COUNTER_SOURCES:
        raise ValueError("counter source must be one of %s (option c, no counter, is not built)" % (COUNTER_SOURCES,))
    if source == "audit_chain":
        return {"version": settings_tried(rows, case_id, spec), "case": settings_tried(rows, case_id)}
    records = [r for r in run_records if r.get("case_id") == case_id]
    return {"version": len({r["policy_hash"] for r in records if r.get("spec") == spec}), "case": len({r["policy_hash"] for r in records})}


def policy_fields(
    policy: RunPolicy,
    *,
    case_id: str,
    spec: str,
    log: UnifiedAuditLog,
    budgets: Mapping[str, str],
    at: str,
    counter_source: str = COUNTER_SOURCE,
    run_records: Iterable[Mapping[str, Any]] = (),
) -> PolicyFields:
    """Build the header lines and the stamp for one completed run. The run's own ``run.start`` row must already be in ``log`` (option a)."""
    tried = count_settings(log.rows, case_id, spec, source=counter_source, run_records=run_records)
    ok, released = release_header(log, policy, tried["version"], budgets, at)
    marks = (label("SX1-D6"),)
    if not ok:
        return PolicyFields(False, policy.policy_hash, tried, (), {}, counter_source, released, marks)
    stamp = record_addendum(policy, tried_version=tried["version"], tried_case=tried["case"])
    return PolicyFields(True, policy.policy_hash, tried, tuple(released), stamp, counter_source, None, marks)


def methods_block(methods: Mapping[str, Any], fields: PolicyFields) -> Dict[str, Any]:
    """S17: the methods block with the policy added under ``run_policy``. Refuses a refused header and never overwrites an existing key."""
    if not fields.ok:
        raise ValueError("the header was refused by the output guard; there is nothing to add")
    if METHODS_KEY in methods:
        raise ValueError("the methods block already has a %s key" % METHODS_KEY)
    out = dict(methods)
    out[METHODS_KEY] = {
        "policy_hash": fields.policy_hash,
        "policy": dict(fields.stamp["policy"]),
        "settings_tried": dict(fields.settings_tried),
        "budget_note": render("BUDGET_NOTE"),
        "counter_source": fields.counter_source,
        "labels": list(fields.labels),
    }
    return out


def s15_header(fields: PolicyFields) -> List[str]:
    """S15: the lines the dossier header prints (the same guard-released lines S17 reads)."""
    if not fields.ok:
        raise ValueError("the header was refused by the output guard; there is nothing to print")
    return list(fields.header_lines)
