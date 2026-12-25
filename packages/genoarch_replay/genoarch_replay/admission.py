"""Cohort preview and admission (SX2-02) and idempotent submission (SX2 section 4, F6b step 2).

Admission is one side-effect-free call, in this order (SX2 section 4, F6b step 1): shape, stage rule, tier size, ``gov.check`` per case, credits,
member cap. Nothing is created, held or written; a refusal comes back with its exact message and one audit event, so SG-3's counter moves once per
manifest. The need shown in a cost refusal is rounded UP to two significant figures, so a refused cohort never reads as affordable.

OWNER decision SX2-D2 (cohort size) is open: the tier limits are an argument that defaults to the spec's picks in ``decisions.TIER_CASE_LIMITS``.
The per-case governance check is an injected callable of the contract that ``genoarch_dag`` already uses (``GateDecision``);
``gov_case_gate`` builds one from ``genoarch_gov.check`` for a caller that holds the governance records.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Tuple

from genoarch_dag import GateDecision

from .audit import AuditEvent, make_event
from .catalogue import StageCatalogue, UnknownStage
from .decisions import TIER_CASE_LIMITS
from .manifest import CohortManifest, ManifestInvalid, parse_manifest
from .messages import ceil2, fmt_int, render

CaseGate = Callable[[str], GateDecision]


@dataclass(frozen=True)
class PreviewModel:
    """How the per-case range is shown. ``high`` is the hold (the most a case can be charged); ``likely`` and ``low`` scale it.

    ``likely_permille`` is the ratio of settled credits to held credits fitted on past runs (SX2 acceptance test E08 fits 0.8636 on 100 synthetic runs);
    ``low_permille`` is the share of ``likely`` shown as ``low`` (the SX2 fixture uses 0.85, its own pick). The default is the identity: no ratio is
    claimed until one is fitted. Real accuracy of a fitted ratio is unmeasured (SX2 section 8).
    """

    likely_permille: int = 1000
    low_permille: int = 850

    def per_case(self, hold: int) -> Dict[str, float]:
        likely_tenths = (hold * self.likely_permille + 50) // 100
        low_tenths = (likely_tenths * self.low_permille + 500) // 1000
        return {"low": low_tenths / 10, "likely": likely_tenths / 10, "high": float(hold)}

    @staticmethod
    def fit(runs: Sequence[Tuple[int, int]], low_permille: int = 850) -> "PreviewModel":
        """Fit the ratio settled/hold over (hold, settled) pairs, as the SX2 reference model does; needs at least one run with a hold."""
        held = sum(h for h, _ in runs)
        if held <= 0:
            raise ValueError("no held credits to fit a ratio on")
        return PreviewModel(likely_permille=(sum(s for _, s in runs) * 1000 + held // 2) // held, low_permille=low_permille)


@dataclass(frozen=True)
class AdmissionContext:
    """What admission knows about the caller and the deployment. ``labels`` is the workspace's closed list (F2a)."""

    tier: str
    labels: Tuple[str, ...]
    available: int
    sg4_passed: bool = False
    cap_remaining: Optional[int] = None
    case_gate: Optional[CaseGate] = None
    preview_model: PreviewModel = field(default_factory=PreviewModel)
    tier_limits: Mapping[str, int] = field(default_factory=lambda: dict(TIER_CASE_LIMITS))


@dataclass(frozen=True)
class CohortPreview:
    """SX2 section 2 ``CohortPreview``: the decision, a code and message on DENY, the per-case range and the totals."""

    decision: str
    need: Optional[int]
    available: int
    code: Optional[str] = None
    message: Optional[str] = None
    per_case: Optional[Mapping[str, float]] = None
    cap_remaining: Optional[int] = None
    n_cases: int = 0

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"decision": self.decision, "need": self.need, "available": self.available, "n_cases": self.n_cases}
        if self.code is not None:
            out["code"], out["message"] = self.code, self.message
        if self.per_case is not None:
            out["per_case"] = dict(self.per_case)
        if self.cap_remaining is not None:
            out["cap_remaining"] = self.cap_remaining
        return out


@dataclass(frozen=True)
class Admission:
    """The result of one admission call. No cohort, hold or ledger row exists after it, whatever the decision (the three counts prove it)."""

    preview: CohortPreview
    audit_events: Tuple[AuditEvent, ...]
    manifest: Optional[CohortManifest] = None
    cohort_created: bool = False
    holds_placed: int = 0
    ledger_rows_added: int = 0

    @property
    def allowed(self) -> bool:
        return self.preview.decision == "ALLOW"


def admit(raw_manifest: Any, ctx: AdmissionContext, catalogue: StageCatalogue) -> Admission:
    """Preview and admit a manifest, side-effect free. Never raises for a bad manifest: it returns a DENY with the exact message."""
    available = ctx.available
    try:
        manifest = parse_manifest(raw_manifest, ctx.labels)
    except ManifestInvalid as err:
        return _deny(None, ctx, "COHORT_MANIFEST_INVALID", {"reason": err.reason}, {"code": "COHORT_MANIFEST_INVALID"}, need=None)
    for stage in manifest.stages:
        if stage not in catalogue:
            return _deny(manifest, ctx, "COHORT_MANIFEST_INVALID", {"reason": "unknown_stage"}, {"code": "COHORT_MANIFEST_INVALID"}, need=None)
        if not catalogue.batchable(stage, sg4_passed=ctx.sg4_passed):
            return _deny(manifest, ctx, "COHORT_STAGE_NOT_BATCHABLE", {"stage": stage}, {"code": "COHORT_STAGE_NOT_BATCHABLE", "stage": stage}, need=None)
    limit = ctx.tier_limits.get(ctx.tier)
    if limit is None:
        return _deny(manifest, ctx, "COHORT_MANIFEST_INVALID", {"reason": "unknown_tier"}, {"code": "COHORT_MANIFEST_INVALID"}, need=None)
    if manifest.n_cases > limit:
        return _deny(manifest, ctx, "COHORT_TIER_LIMIT", {"limit": fmt_int(limit), "n": fmt_int(manifest.n_cases)}, {"code": "COHORT_TIER_LIMIT"}, need=None)
    if ctx.case_gate is not None:
        refused = sum(1 for ref in manifest.case_refs if not _gate_allows(ctx.case_gate, ref))
        if refused:
            return _deny(manifest, ctx, "COHORT_CASE_NOT_ALLOWED", {"k": refused}, {"code": "COHORT_CASE_NOT_ALLOWED"}, need=None)
    hold = catalogue.hold_per_case(manifest.stages)
    need = hold * manifest.n_cases
    per_case = ctx.preview_model.per_case(hold)
    if need > available:
        return _deny(manifest, ctx, "COHORT_COST_EXCEEDS_CREDITS", {"credits_needed": fmt_int(ceil2(need)), "credits_available": fmt_int(available)},
                     {"code": "COHORT_COST_EXCEEDS_CREDITS"}, need=need, per_case=per_case)
    if ctx.cap_remaining is not None and need > ctx.cap_remaining:
        return _deny(manifest, ctx, "COHORT_COST_EXCEEDS_CAP", {"credits_needed": fmt_int(ceil2(need)), "cap_remaining": fmt_int(ctx.cap_remaining)},
                     {"code": "COHORT_COST_EXCEEDS_CAP"}, need=need, per_case=per_case)
    preview = CohortPreview("ALLOW", need, available, per_case=per_case, cap_remaining=ctx.cap_remaining, n_cases=manifest.n_cases)
    return Admission(preview, (make_event("cohort.create", "allowed", n=manifest.n_cases, tier=ctx.tier),), manifest)


def _gate_allows(gate: CaseGate, case_ref: str) -> bool:
    """A gate that raises or answers badly counts as a denial (fail closed, as in genoarch_dag)."""
    try:
        decision = gate(case_ref)
    except Exception:  # fail closed on any error inside the injected gate
        return False
    return isinstance(decision, GateDecision) and decision.allowed


def _deny(manifest: Optional[CohortManifest], ctx: AdmissionContext, code: str, fields: Mapping[str, Any], detail: Mapping[str, Any], *, need: Optional[int],
          per_case: Optional[Mapping[str, float]] = None) -> Admission:
    shown_cap = ctx.cap_remaining if code == "COHORT_COST_EXCEEDS_CAP" else None
    preview = CohortPreview("DENY", need, ctx.available, code=code, message=render(code, **fields), per_case=per_case, cap_remaining=shown_cap,
                            n_cases=manifest.n_cases if manifest else 0)
    return Admission(preview, (make_event("cohort.create", "denied", **detail),), manifest)


def gov_case_gate(records: Mapping[str, Any], *, action: str, context: Mapping[str, Any], profile: Any = None, now: Any = None) -> CaseGate:
    """A per-case gate over ``genoarch_gov.check``: allow and allow_with_conditions pass; deny and needs_human refuse (nothing runs).

    ``records`` maps a case reference to its governance record (a dict or model); a case with no record is refused. ``action`` and ``context`` are the
    SF1 action name and its context fields that the deployment checks before a hosted run; SX2 says only ``gov.check`` per case, so the caller names them.
    """
    import genoarch_gov as gov  # imported here so that importing this package does not load the gate library unless a caller asks for it

    def gate(case_ref: str) -> GateDecision:
        decision = gov.check(records.get(case_ref), action, dict(context), profile, now=now)
        if decision.verdict in (gov.Verdict.ALLOW, gov.Verdict.ALLOW_WITH_CONDITIONS):
            return GateDecision.allow()
        code = decision.code.value if decision.code is not None else "GOV_GATE_ERROR"
        return GateDecision.deny(code, decision.resolves_with or "")

    return gate


class SubmissionStore:
    """Idempotent submission: the same manifest hash returns the existing cohort; the same key with other content is refused (HTTP 422).

    SX2 section 4, F6b step 2 says the existing cohort is returned "within 24 hours" (A10 section 5.4). This in-memory model has no clock, so the
    24-hour window is NOT modelled: an entry never expires here (UNVERIFIED how a later duplicate should behave).
    """

    def __init__(self) -> None:
        self._by_hash: Dict[str, str] = {}
        self._by_key: Dict[str, str] = {}

    def submit(self, manifest: CohortManifest, idempotency_key: str) -> Dict[str, Any]:
        """Return ``{http, cohort_id, new}`` (201 new, 200 existing) or ``{http: 422, code: IDEMPOTENCY_CONFLICT}``."""
        if not isinstance(idempotency_key, str) or not idempotency_key:
            raise ValueError("an idempotency key is a non-empty string")
        if idempotency_key in self._by_key and self._by_key[idempotency_key] != manifest.cohort_hash:
            return {"http": 422, "code": "IDEMPOTENCY_CONFLICT"}
        existing = self._by_hash.get(manifest.cohort_hash)
        if existing is not None:
            return {"http": 200, "cohort_id": existing, "new": False}
        cohort_id = cohort_id_of(manifest)
        self._by_hash[manifest.cohort_hash] = cohort_id
        self._by_key[idempotency_key] = manifest.cohort_hash
        return {"http": 201, "cohort_id": cohort_id, "new": True}


def cohort_id_of(manifest: CohortManifest) -> str:
    """``coh_`` plus the first eight characters of the manifest hash (the SX2 reference model's form)."""
    return "coh_" + manifest.cohort_hash[:8]


__all__ = [
    "Admission", "AdmissionContext", "CaseGate", "CohortPreview", "PreviewModel", "SubmissionStore", "UnknownStage", "admit", "cohort_id_of", "gov_case_gate",
]
