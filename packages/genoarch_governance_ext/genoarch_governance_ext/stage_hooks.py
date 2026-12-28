"""Stage hooks: what each neighbouring stage reads from the governance record (SF1 backlog tasks 13 and 8, the wiring half; SF1 section 2 table "Reader").

Every function reads the stage-facing projection (`genoarch_gov.project`: enums, two booleans and the record hash; no legal basis, attestations or
register detail) or asks the gate. None of them stores, sends or decides anything for a person. A record that cannot be loaded is a refusal.

S08's reuse of the attestation rule is already in `genoarch_routing.consent` (R12); it is not repeated here. The hooks named for S01, S02, S13 and S15
return small typed values the stage can pass on; the neighbour owners still have to call them (SF1 task 13 flag: neighbour owners), which this module
cannot do for them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

import genoarch_gov as gov


@dataclass(frozen=True)
class S01TextPolicy:
    """S01: may free text go to a server? Only at E3 with the deployment switch on and a gate that allows it (my pick in SF1 section 2: text sent to
    a worker is E3)."""

    send_text_to_server: bool
    reason: str
    review_panel_stays: bool = True  # S01-11 review panel stays (SF1 section 2)
    code: Optional[str] = None


def s01_text_policy(record: Any, profile: Any, now: datetime) -> S01TextPolicy:
    """Browser-only is the default: the answer is true only when the case has free text, the ceiling is E3, the deployment offers E3 and the gate allows E3."""
    try:
        view = gov.project(record)
    except gov.RecordRejected as error:
        return S01TextPolicy(False, "the governance record is not usable", True, error.code.value)
    if not view.contains_free_text:
        return S01TextPolicy(False, "the case holds no free text", True)
    if view.egress_ceiling != "E3":
        return S01TextPolicy(False, "the ceiling is below E3, so text stays in the browser", True)
    decision = gov.check(record, "egress", {"level": "E3"}, profile, now=now)
    if not decision.allowed:
        return S01TextPolicy(False, decision.reason, True, decision.code.value if decision.code else None)
    return S01TextPolicy(True, "E3 is allowed for this case on this deployment", True)


@dataclass(frozen=True)
class S02Custody:
    """S02: the governance hash every E2 ledger row carries, and where a case's genotype data lives (R0 means the sealed bundle, task T-13)."""

    governance_hash: str
    custody: str  # sealed_bundle or per_retention_class
    retention_class: str


def s02_custody(record: Any) -> Optional[S02Custody]:
    """None when the record is unusable (the stage then refuses to write an E2 row)."""
    try:
        view = gov.project(record)
    except gov.RecordRejected:
        return None
    return S02Custody(view.governance_hash, "sealed_bundle" if view.retention_class == "R0" else "per_retention_class", view.retention_class)


def stamp_ledger_row(row: dict[str, Any], record: Any) -> dict[str, Any]:
    """A copy of an E2 ledger row with `governance_hash` added. Raises ValueError when the record is unusable: a row without a hash is not written."""
    custody = s02_custody(record)
    if custody is None:
        raise ValueError("no usable governance record: the E2 ledger row is not written")
    return {**row, "governance_hash": custody.governance_hash}


@dataclass(frozen=True)
class WatchDecision:
    """S08: hosted watch needs local mode, or C0 or C1 at R2 or R3 and the owner decision D-S08-2 (not decided here)."""

    allowed: bool
    needs: tuple[str, ...]
    reason: str


def s08_hosted_watch(record: Any) -> WatchDecision:
    try:
        view = gov.project(record)
    except gov.RecordRejected:
        return WatchDecision(False, (), "the governance record is not usable")
    if view.deployment_kind == "local_only":
        return WatchDecision(True, (), "local mode")
    if view.data_class in ("C0", "C1") and view.retention_class in ("R2", "R3"):
        return WatchDecision(True, ("D-S08-2",), "class and retention allow a hosted watch once D-S08-2 is decided by the owner")
    return WatchDecision(False, (), "a hosted watch needs C0 or C1 at R2 or R3, or local mode")


@dataclass(frozen=True)
class S13Gate:
    """S13: LICENCE_BLOCKED comes from the gate; the text is the S13 line of SF1 section 5."""

    blocked: bool
    abstention_code: Optional[str]
    message: str
    gov_code: Optional[str]


def s13_licence_gate(
    record: Any, licence_class: str, profile: Any, now: datetime, *, noncommercial_only: bool = False, human_accepted_terms: bool = False
) -> S13Gate:
    """Ask the gate whether a source of this licence class (A, B, C or D, as the gate names them) may be used; any refusal is LICENCE_BLOCKED,
    unknown classes included."""
    decision = gov.check(
        record,
        "licence_use",
        {"licence_class": licence_class, "noncommercial_only": noncommercial_only, "human_accepted_terms": human_accepted_terms},
        profile,
        now=now,
    )
    if decision.allowed:
        return S13Gate(False, None, "", None)
    return S13Gate(True, "LICENCE_BLOCKED", "This source is off under your settings.", decision.code.value if decision.code else None)


@dataclass(frozen=True)
class OperatorViews:
    """SF1 task 8: one operator status read by S04 (`licence_mode`), S06 and S13 (`operator_profile`) instead of asking again."""

    s04_licence_mode: str
    s06_operator_profile: str
    s13_operator_profile: str
    s13_licence_mode: str
    charged_counts_as_commercial: bool


def operator_views(record: Any) -> Optional[OperatorViews]:
    """The values each consumer reads, from the projection. `charged_counts_as_commercial` is always true: any charging counts as commercial (SF1
    section 4, conservative)."""
    try:
        view = gov.project(record)
    except gov.RecordRejected:
        return None
    return OperatorViews(view.licence_mode, view.operator_profile, view.operator_profile, view.licence_mode, True)


@dataclass(frozen=True)
class S15Refusal:
    """S15: the CONSENT refusal comes from an `export` denial."""

    refused: bool
    stage_code: Optional[str]
    gov_code: Optional[str]
    message: str


_CONSENT_CODES = frozenset({"GOV_CONSENT", "GOV_ATTESTATION_REQUIRED", "GOV_SHARING_LEVEL", "GOV_CONTROLLED_ACCESS"})


def s15_consent_refusal(record: Any, sharing_level: int, profile: Any, now: datetime) -> S15Refusal:
    decision = gov.check(record, "export", {"sharing_level": sharing_level}, profile, now=now)
    if decision.allowed:
        return S15Refusal(False, None, None, "")
    code = decision.code.value if decision.code else None
    return S15Refusal(True, "CONSENT" if code in _CONSENT_CODES else "GOVERNANCE", code, decision.message)
