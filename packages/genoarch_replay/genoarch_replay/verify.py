"""Third-party verification of a sealed run record, without the case (SX2-07; SX2 section 2 ``VerificationReport``, section 4 F6c step 2).

What it does: recomputes every stage hash and the record hash, checks that each container is a ``sha256:`` pin, asks a pin resolver whether each pin can
still be resolved, and asks the register (when one is given) whether the platform issued the record and whether an advisory exists. What it says:

* ``consistent_issued``: every hash matches and the register issued this record hash;
* ``consistent_not_issued``: every hash matches and the register has no such record (a copy whose author recomputed every hash looks like this);
* ``inconsistent``: a hash does not match, or the record is not sealed;
* ``consistent_issuer_not_checked``: every hash matches and the register could not be asked (unreachable, or lookup limit reached, or none given).
  SX2 section 7 says "register unreachable: verdict says issuer not checked" while section 2 lists three verdict values; this fourth token is this
  package's reading (UNVERIFIED) and is listed under spec conflicts.

No verdict says valid, and none says anything about currency (SX2 section 4 F6c step 2, section 6). A container that is a tag and not a digest, and a pin
that cannot be resolved, are flags on the report, not changes of the verdict. The check needs only the record: no case, no input, no key.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Protocol, Tuple

from .audit import AuditEvent, make_event
from .canon import ALG, CANON_LABEL, SHA256_REF
from .register import LookupLimitReached, RegisterEntry, RegisterUnreachable
from .seal import compute_record_hash, compute_stage_hash

VERDICTS = ("consistent_issued", "consistent_not_issued", "consistent_issuer_not_checked", "inconsistent")
NOTE = "Consistent means the record matches its own hashes. It says nothing about whether the result is valid or current."


@dataclass(frozen=True)
class PinStatus:
    """Whether a pin can still be resolved and in what state (SX2 section 2 ``pins[]``)."""

    resolvable: bool
    state: str


class PinResolver(Protocol):
    """Resolves a recorded pin through F5. The default reads the record's own fields; a deployment passes one built on its resource register."""

    def __call__(self, pin: Mapping[str, Any]) -> PinStatus:  # pragma: no cover - protocol
        ...


def record_pin_resolver(pin: Mapping[str, Any]) -> PinStatus:
    """Default resolver: reads ``asof_mode`` and ``artifact_retained`` from the pin itself (the ``genoarch_dag`` record fields). No network, no register."""
    if pin.get("asof_mode") == "refused":
        return PinStatus(False, "refused")
    if pin.get("artifact_retained"):
        return PinStatus(True, "retained")
    return PinStatus(False, "not_retained")


class RegisterClient(Protocol):
    """What the verifier needs from the register: ``SealRegister.lookup`` has this shape."""

    def lookup(self, record_hash: str, account: str, now_s: int) -> Optional[RegisterEntry]:  # pragma: no cover - protocol
        ...


@dataclass(frozen=True)
class StageCheck:
    stage: str
    stage_hash_ok: bool
    determinism_class: str
    container_pinned: bool
    hash_scope: str

    def to_dict(self) -> Dict[str, Any]:
        return {"stage": self.stage, "stage_hash_ok": self.stage_hash_ok, "determinism_class": self.determinism_class,
                "container_pinned": self.container_pinned, "hash_scope": self.hash_scope}


@dataclass(frozen=True)
class VerificationReport:
    """SX2 section 2 ``VerificationReport`` plus the flags and note that make the limits visible."""

    record_hash_ok: bool
    stages: Tuple[StageCheck, ...]
    pins: Tuple[Dict[str, Any], ...]
    issued_by_platform: Optional[bool]
    issued_on: Optional[str]
    advisory: Optional[Dict[str, str]]
    verdict: str
    issuer_checked: bool
    flagged_stages: Tuple[str, ...]
    flags: Tuple[str, ...]
    audit_event: AuditEvent
    note: str = NOTE

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "record_hash_ok": self.record_hash_ok, "stages": [s.to_dict() for s in self.stages], "pins": [dict(p) for p in self.pins],
            "issued_by_platform": self.issued_by_platform, "verdict": self.verdict, "issuer_checked": self.issuer_checked,
            "flagged_stages": list(self.flagged_stages), "flags": list(self.flags), "note": self.note,
        }
        if self.issued_on is not None:
            out["issued_on"] = self.issued_on
        if self.advisory is not None:
            out["advisory"] = dict(self.advisory)
        return out


def verify_record(record: Mapping[str, Any], *, register: Optional[RegisterClient] = None, account: str = "", now_s: int = 0,
                  pin_resolver: Optional[PinResolver] = None) -> VerificationReport:
    """Verify a sealed record. Never raises for a tampered or unsealed record: it reports. ``account`` and ``now_s`` are used for the register lookup only."""
    flags: List[str] = []
    seal = record.get("seal")
    sealed = isinstance(seal, Mapping) and isinstance(seal.get("record_hash"), str)
    if not sealed:
        flags.append("not_sealed")
    elif seal.get("alg") != ALG or seal.get("canon") != CANON_LABEL:
        flags.append("seal_form_unsupported")
    checks: List[StageCheck] = []
    flagged: List[str] = []
    for stage_run in record.get("stage_runs", []):
        ok = stage_run.get("stage_hash") == compute_stage_hash(stage_run)
        container = stage_run.get("container")
        pinned = isinstance(container, str) and SHA256_REF.fullmatch(container) is not None
        name = str(stage_run.get("stage"))
        checks.append(StageCheck(name, ok, str(stage_run.get("determinism_class")), pinned, str(stage_run.get("hash_scope"))))
        if not ok:
            flagged.append(name)
        if not pinned:
            flags.append(f"container_not_pinned:{name}")
    try:
        recomputed = compute_record_hash(record)
    except ValueError:
        recomputed = None
        flags.append("record_incomplete")
    stored = seal.get("record_hash") if sealed else None
    record_ok = bool(sealed and recomputed is not None and recomputed == stored and "seal_form_unsupported" not in flags)
    resolver = pin_resolver or record_pin_resolver
    pins = []
    for pin in record.get("resource_pins", []):
        status = resolver(pin)
        pins.append({"resource": str(pin.get("resource")), "resolvable": status.resolvable, "state": status.state})
        if not status.resolvable:
            flags.append(f"pin_not_resolvable:{pin.get('resource')}")
    internally = record_ok and not flagged
    issued: Optional[bool] = None
    issued_on: Optional[str] = None
    advisory: Optional[Dict[str, str]] = None
    checked = False
    if register is not None and stored is not None:
        try:
            entry = register.lookup(stored, account, now_s)
            checked = True
            issued = entry is not None
            if entry is not None:
                issued_on = entry.issued_on
                advisory = entry.advisory.to_dict() if entry.advisory else None
        except RegisterUnreachable:
            flags.append("register_unreachable")
        except LookupLimitReached:
            flags.append("lookup_limit_reached")
    if not internally:
        verdict = "inconsistent"
    elif not checked:
        verdict = "consistent_issuer_not_checked"
    else:
        verdict = "consistent_issued" if issued else "consistent_not_issued"
    event = make_event("record.verify", "allowed", n_stage=len(flagged), result="flagged" if (flagged or not record_ok) else "clean")
    return VerificationReport(record_ok, tuple(checks), tuple(pins), issued, issued_on, advisory, verdict, checked, tuple(flagged), tuple(flags), event)
