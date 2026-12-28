"""Group usage and cost rollup (SX2-19, SX2-20, SX2-21; SX2 section 2 ``UsageRollup``, ``RechargeCSV``, ``LabPlanPreview``, section 4 F2a, section 7).

A workspace admin sets a closed list of client labels (up to 32, ids ``CL-nn``, the spec's own pick); a display name passes a name check (the spec says F3
``assess``; the detector layer under ``assess`` is used here, see ``privacy_name_check``). Usage events carry a workspace and a label id; a rollup groups
one month by workspace, label and stage. ``runs`` counts the runs that have a settled stage in the group, a zero-credit event is not usage, an event
without a label (or with one outside the closed list) falls under ``unlabelled``. No output holds a case, run or member identifier: the CSV has six
columns and counts and credits only. Lab admins see their workspace, institution admins their labs and members nothing (the row-level security of SL06
section 4.2 is modelled as a scope check on the caller; the database policy itself is not built).

Integration shims: ``UsageEvent`` stands in for SL06's ``usage_event`` plus the three new columns (``workspace_id``, ``client_label_id``, ``cohort_id``);
SL06's ledger and price versions are not a package yet. Events keep their price version, so a later price change never rewrites a past month (SX2 section 6):
nothing here re-prices an event. Late events: a closed month is recomputed with an as-of stamp, and a total that differs from the ledger is flagged and the
CSV is withheld (section 7). OWNER decision SX2-D6 (per-member rows) is open; option (a), admins only, is the recommended default, and no member row exists.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .admission import PreviewModel
from .audit import AuditEvent, make_event
from .catalogue import StageCatalogue
from .decisions import MAX_CLIENT_LABELS
from .messages import render

LABEL_ID = re.compile(r"CL-[0-9]{2}")
UNLABELLED = "unlabelled"
RECHARGE_HEADER = ("period", "workspace", "client_label", "stage", "runs", "credits")  # SX2 section 2, RechargeCSV
ADMIN_ROLES = ("lab_admin", "institution_admin")
PERIOD = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")
_IDENTIFIER_IN_CSV = re.compile(r"case_[0-9a-f]{12}|run_[A-Za-z0-9]|@")
NameCheck = Callable[[str], Optional[str]]


class UsageError(ValueError):
    """A malformed usage call (bad period, label list or event)."""


class CsvWithheld(RuntimeError):
    """The recharge CSV is not written: the rollup total differs from the ledger (SX2 section 7)."""


@lru_cache(maxsize=1)
def _privacy_context() -> Any:
    """The detector context (dictionaries and label table), built once on first use."""
    from genoarch_privacy.detect import build_context

    return build_context()


def privacy_name_check(text: str) -> Optional[str]:
    """Name check over the F3 detector layer: returns a reason token when the display name holds a span the detectors flag, else None.

    ``genoarch_privacy.assess`` needs a full request with a governance projection, which a label list has none of, so this calls the detectors that
    ``assess`` is built on. It is strict on purpose: a word the detectors do not know is an ``UNRESOLVED`` span and also refuses the name, as ``assess``
    abstains on a residual span. Imported on first use, so importing this package does not load the privacy dictionaries.
    """
    from genoarch_privacy.detect import detect_text

    hits = detect_text(text, _privacy_context())
    return f"identifier_like_span:{hits[0].cls}" if hits else None


def basic_name_check(text: str) -> Optional[str]:
    """A dependency-free check: letters, digits, spaces and hyphens, one to 40 characters, and no run of seven or more digits."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 \-]{0,39}", text) or re.search(r"[0-9]{7,}", text):
        return "name_shape"
    return None


class LabelList:
    """A workspace's closed list of client labels: ids ``CL-nn`` (at most 32) with display names that pass the shape check (``basic_name_check``) and, when one
    is given, the stricter ``name_check`` as well."""

    def __init__(self, workspace: str, labels: Mapping[str, str], *, name_check: NameCheck = basic_name_check) -> None:
        if not isinstance(workspace, str) or not workspace:
            raise UsageError("a workspace id is a non-empty string")
        if len(labels) > MAX_CLIENT_LABELS:
            raise UsageError("a workspace may hold up to 32 labels")
        for label_id, name in labels.items():
            if not isinstance(label_id, str) or not LABEL_ID.fullmatch(label_id):
                raise UsageError("a label id has the form CL-nn")
            # the shape check always runs; a stricter `name_check` is added to it and never replaces it (VER15-35)
            if not isinstance(name, str) or basic_name_check(name) is not None or name_check(name) is not None:
                raise UsageError("a label display name did not pass the name check")
        self.workspace = workspace
        self._labels = dict(sorted(labels.items()))

    def ids(self) -> Tuple[str, ...]:
        return tuple(self._labels)

    def display_name(self, label_id: str) -> str:
        return self._labels[label_id]

    def __contains__(self, label_id: object) -> bool:
        return label_id in self._labels


@dataclass(frozen=True)
class UsageEvent:
    """One settled stage of one run (integration shim for SL06's ``usage_event`` with the three new columns)."""

    event_date: str
    workspace_id: str
    member: str
    client_label_id: str
    run_id: str
    stage: str
    units: int
    price_version: str
    credits_settled: int
    cohort_id: Optional[str] = None


@dataclass(frozen=True)
class Caller:
    """Who asks: a role and the workspaces that role may see (the scope row-level security would apply)."""

    role: str
    workspaces: Tuple[str, ...]


@dataclass(frozen=True)
class RollupRow:
    client_label: str
    stage: str
    runs: int
    credits: int

    def to_dict(self) -> Dict[str, Any]:
        return {"client_label": self.client_label, "stage": self.stage, "runs": self.runs, "credits": self.credits}


@dataclass(frozen=True)
class UsageRollup:
    """SX2 section 2 ``UsageRollup`` for one workspace and one month. ``as_of`` is set when a closed month was recomputed for late events."""

    period: str
    workspace: str
    rows: Tuple[RollupRow, ...]
    total: int
    as_of: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"period": self.period, "workspace": self.workspace, "rows": [r.to_dict() for r in self.rows], "total": self.total}
        if self.as_of is not None:
            out["as_of"] = self.as_of
        return out


@dataclass(frozen=True)
class UsageReport:
    """The answer to one usage request: a refusal, an empty period, or one rollup per visible workspace. Ledger mismatches are listed by workspace."""

    refused_code: Optional[str]
    message: Optional[str]
    rollups: Tuple[UsageRollup, ...]
    ledger_mismatch: Tuple[str, ...] = ()

    @property
    def empty(self) -> bool:
        return self.refused_code is None and not self.rollups

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"rollups": [r.to_dict() for r in self.rollups], "ledger_mismatch": list(self.ledger_mismatch)}
        if self.refused_code is not None:
            out["code"] = self.refused_code
        if self.message is not None:
            out["message"] = self.message
        return out


def usage_report(caller: Caller, period: str, events: Iterable[UsageEvent], labels: Mapping[str, LabelList], *,
                 ledger_settled: Optional[Mapping[str, int]] = None, as_of: Optional[str] = None) -> UsageReport:
    """Roll up one month for the workspaces the caller may see. A caller that is not an admin gets USAGE_NOT_ADMIN and nothing else.

    ``ledger_settled`` maps a workspace to the ledger's settled credits for the month; a rollup whose total differs is listed in ``ledger_mismatch``.
    """
    if not isinstance(period, str) or not PERIOD.fullmatch(period):
        raise UsageError("period is YYYY-MM")
    if caller.role not in ADMIN_ROLES:
        return UsageReport("USAGE_NOT_ADMIN", render("USAGE_NOT_ADMIN"), ())
    scope = set(caller.workspaces)
    credits: Dict[Tuple[str, str, str], int] = {}
    runs: Dict[Tuple[str, str, str], set] = {}
    for event in events:
        if event.event_date[:7] != period or event.workspace_id not in scope or event.credits_settled <= 0:
            continue
        known = labels.get(event.workspace_id)
        label = event.client_label_id if known is not None and event.client_label_id in known else UNLABELLED
        key = (event.workspace_id, label, event.stage)
        credits[key] = credits.get(key, 0) + event.credits_settled
        runs.setdefault(key, set()).add(event.run_id)
    if not credits:
        return UsageReport(None, render("USAGE_EMPTY", period=period), ())
    rollups: List[UsageRollup] = []
    for workspace in sorted({k[0] for k in credits}):
        rows = tuple(RollupRow(lab, stage, len(runs[(ws, lab, stage)]), credits[(ws, lab, stage)]) for (ws, lab, stage) in sorted(credits) if ws == workspace)
        rollups.append(UsageRollup(period, workspace, rows, sum(r.credits for r in rows), as_of))
    mismatch = tuple(r.workspace for r in rollups if ledger_settled is not None and ledger_settled.get(r.workspace) != r.total)
    return UsageReport(None, None, tuple(rollups), mismatch)


def recharge_csv(rollup: UsageRollup, *, ledger_settled: Optional[int] = None, header_comment: Optional[str] = None) -> Tuple[str, AuditEvent]:
    """The recharge CSV for one rollup and the ``usage.export`` audit event. Raises CsvWithheld when ``ledger_settled`` is given and differs from the total.

    Six columns, counts and credits only. A last check refuses output that holds a case reference, a run id or an at-sign.
    """
    if ledger_settled is not None and ledger_settled != rollup.total:
        raise CsvWithheld("the rollup total differs from the ledger")
    out = io.StringIO()
    if header_comment:
        out.write("# " + header_comment + "\n")
    if rollup.as_of is not None:
        out.write("# recomputed for late events, as of " + rollup.as_of + "\n")
    out.write("# counts and credits only; no case, run or member identifiers\n")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(RECHARGE_HEADER)
    for row in rollup.rows:
        writer.writerow([rollup.period, rollup.workspace, row.client_label, row.stage, row.runs, row.credits])
    text = out.getvalue()
    if _IDENTIFIER_IN_CSV.search(text):
        raise CsvWithheld("the CSV would hold an identifier")
    return text, make_event("usage.export", "allowed", period=rollup.period, rows=len(rollup.rows))


@dataclass(frozen=True)
class LabelPlan:
    client_label: str
    planned_runs: int
    low: float
    likely: float
    high: float

    def to_dict(self) -> Dict[str, Any]:
        return {"client_label": self.client_label, "planned_runs": self.planned_runs, "low": self.low, "likely": self.likely, "high": self.high}


@dataclass(frozen=True)
class LabPlanPreview:
    """SX2 section 2 ``LabPlanPreview``: planned credits per label as a low, likely and high range."""

    workspace: str
    by_label: Tuple[LabelPlan, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {"workspace": self.workspace, "by_label": [p.to_dict() for p in self.by_label]}


def plan_preview(labels: LabelList, planned_runs: Mapping[str, int], stages: Sequence[str], catalogue: StageCatalogue, *,
                 model: Optional[PreviewModel] = None) -> LabPlanPreview:
    """Planned credits per label for ``planned_runs`` (label -> runs) over ``stages``. A label outside the closed list is counted under ``unlabelled``.

    The range comes from the same per-case model as a cohort preview (``high`` is the hold, the most a run can be charged). Runs are whole numbers.
    """
    per_case = (model or PreviewModel()).per_case(catalogue.hold_per_case(stages))
    merged: Dict[str, int] = {}
    for label, runs in planned_runs.items():
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 0:
            raise UsageError("planned runs are non-negative whole numbers")
        key = label if label in labels else UNLABELLED
        merged[key] = merged.get(key, 0) + runs
    plans = tuple(LabelPlan(k, n, round(per_case["low"] * n, 1), round(per_case["likely"] * n, 1), round(per_case["high"] * n, 1))
                  for k, n in sorted(merged.items()))
    return LabPlanPreview(labels.workspace, plans)


def within_fraction(preview_total: float, settled_total: float, fraction: float = 0.10) -> bool:
    """True when the previewed total is within ``fraction`` of the settled total (SX2 acceptance test E08 uses 10 percent, pooled over runs)."""
    if settled_total <= 0:
        raise UsageError("settled total must be positive")
    return abs(preview_total - settled_total) / settled_total <= fraction
