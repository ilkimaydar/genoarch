"""15l (dossier claim-traceability audit) and the claim-record emitter for renderers, SB13 section 4.6 (tasks SB13-13 to SB13-15).

15l checks structure, never meaning: every non-fixed claim points to a stored, dated source, and the numbers in the sentence equal the numbers in the
block they were rendered from. A pass means the cited item exists, is dated on or before the as-of date, is not marked retracted, and its numbers
match; it does not mean the source supports the sentence, and `semantic_check` is the constant `not_performed`. No network: citation status comes from
the SB3 4d records, which the caller passes in. Research use only.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from . import vocab as V
from .contract import ClaimRecord, S15lOutput, finish
from .messages import abstention, refusal
from .shared import Refused, base, item_key, measured, sha_text
from .shims import CaseView

NOT_FOUND_PIN = 0  # the pin used for the zero counts of an abstained audit, where no claim file exists (it is not a resolvable pin)


class Citation(BaseModel):
    """One SB3 4d citation record (integration shim): the status, the publication date, and the preprint facts."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[V.CITATION_STATUS]
    published: Optional[date] = None
    preprint: bool = False
    published_version: bool = False


class AuditEnv(BaseModel):
    """What 15l may resolve a reference against, all local: pin dates, regulatory-table dates, ledger stage ids, prov event numbers, 4d citations."""

    model_config = ConfigDict(extra="forbid")

    pin_dates: dict[str, Optional[date]] = Field(default_factory=dict)
    regs: dict[str, Optional[date]] = Field(default_factory=dict)
    ledger: list[str] = Field(default_factory=list)
    prov_events: list[int] = Field(default_factory=list)
    citations: dict[str, Citation] = Field(default_factory=dict)  # keys are "doi:<id>" or "pmid:<id>"


def format_number(value: Any) -> str:
    """The text of a number as a renderer formats it: integers as they are, other numbers with six significant digits."""
    return str(value) if isinstance(value, int) and not isinstance(value, bool) else "%.6g" % value


def deref(document: Any, pointer: str) -> Any:
    """Follow a JSON pointer such as `/s15j/n_returned` through dictionaries and lists; None when any step is missing."""
    node = document
    for part in [p for p in pointer.split("/") if p]:
        if isinstance(node, list):
            node = node[int(part)] if part.isdigit() and int(part) < len(node) else None
        elif isinstance(node, dict):
            node = node.get(part)
        else:
            return None
        if node is None:
            return None
    return node


def _is_measured(node: Any) -> bool:
    return isinstance(node, dict) and {"value", "unit", "prov", "label"} <= set(node)


def make_claim_record(key: str, origin: str, text: str, numbers: Optional[list[dict]] = None, refs: Optional[list[dict]] = None) -> dict:
    """The record a renderer emits for one sentence (SB13-13): a claim id that is stable across runs, the hash of the text (the text itself is not
    kept), the number tokens with the pointer of the `Measured` each came from, and the references. Validated against `ClaimRecord`."""
    record = {
        "claim_id": item_key("S15l", f"claim:{key}", "claim", origin, "renderer"), "origin": origin, "text_sha256": sha_text(text),
        "numbers": numbers or [], "refs": refs or [],
    }  # fmt: skip
    return ClaimRecord.model_validate(record).model_dump(mode="json")


def _resolve(ref: dict, env: AuditEnv, asof: date) -> tuple[dict, list[str], list[str]]:
    kind, rid = ref["kind"], ref["id"]
    out: dict = {"kind": kind, "id": rid, "found": False, "dated_on": None, "citation_status": None, "preprint": None}
    reasons: list[str] = []
    flags: list[str] = []
    dated = True
    if kind == "pin":
        out["found"], out["dated_on"] = rid in env.pin_dates, env.pin_dates.get(rid)
    elif kind == "reg":
        out["found"], out["dated_on"] = rid in env.regs, env.regs.get(rid)
    elif kind == "ledger":
        out["found"], dated = rid in env.ledger, False
    elif kind == "prov_event":
        out["found"], dated = rid.isdigit() and int(rid) in env.prov_events, False
    else:  # doi or pmid: the citation record comes from 4d and is never fetched here
        record = env.citations.get(f"{kind}:{rid}")
        out["found"] = record is not None
        if record is not None:
            out["dated_on"], out["citation_status"], out["preprint"] = record.published, record.status, record.preprint
            if record.status == "retracted":
                reasons.append("RETRACTED_REF")
            elif record.status == "corrected":
                flags.append("corrected")
            elif record.status == "unchecked":
                flags.append("status_unchecked")
            if record.preprint:
                flags.append("preprint")
                if record.published_version:
                    flags.append("published_version_exists")
    if not out["found"]:
        reasons.append("REF_NOT_FOUND")
    elif dated and out["dated_on"] is None:
        flags.append("undated_ref")
    elif out["dated_on"] is not None and out["dated_on"] > asof:
        reasons.append("REF_AFTER_ASOF")
    if out["dated_on"] is not None:
        out["dated_on"] = out["dated_on"].isoformat()
    return out, reasons, flags


def build_15l(case: CaseView, claims: list[dict], env: AuditEnv, dossier: dict, *, claims_pin: Optional[int] = None) -> dict:
    """The audit block. `claims` are `ClaimRecord` dictionaries, `dossier` maps block keys (`s15j`, ...) to the blocks the numbers point into. With no
    claim records the block is ABSTAINED. The export gate is `open` with no failure, else `banner`, and for a partner-share profile `blocked` (SB13-D1)."""
    unverified_empty = ["UNVERIFIED:citation_status:4d records not available"]
    if not claims:
        zero = measured(0, "claims", [f"pin:{claims_pin or NOT_FOUND_PIN}"], "derived")
        out = base(case, [], ["claim_audit_note"], unverified_empty, "ABSTAINED", [abstention("S15L-NO_CLAIM_RECORDS")])
        out.update({
            "stage": "S15l", "semantic_check": "not_performed", "rows": [], "unsupported": [], "n_claims": zero, "n_fail": zero, "n_unsupported": zero,
            "n_preprint": zero, "export_gate": "open", "reporting_links": [],
        })  # fmt: skip
        return finish(S15lOutput, out)
    pin = claims_pin if claims_pin is not None else case.pins.get("claims")
    if pin is None:
        raise ValueError("the claim-record file needs a pin (claims_pin or case.pins['claims'])")
    asof = case.knowledge_asof
    rows: list[dict] = []
    for raw in sorted(claims, key=lambda c: c["claim_id"]):
        claim = ClaimRecord.model_validate(raw)
        reasons: list[str] = []
        flags: list[str] = []
        refs: list[dict] = []
        if claim.origin != "fixed" and not claim.refs:
            reasons.append("NO_REF")
        for ref in claim.refs:
            resolved, ref_reasons, ref_flags = _resolve(ref.model_dump(), env, asof)
            refs.append(resolved)
            reasons += ref_reasons
            flags += ref_flags
        for number in claim.numbers:
            node = deref(dossier, number.pointer)
            if not _is_measured(node) or format_number(node["value"]) != number.token:
                reasons.append("NUMBER_MISMATCH")
        reasons = [r for r in V.AUDIT_REASONS if r in reasons]
        flags = [f for f in V.AUDIT_FLAGS if f in flags]
        rows.append(
            {"claim_id": claim.claim_id, "origin": claim.origin, "result": "fail" if reasons else "pass", "reasons": reasons, "flags": flags, "refs": refs}
        )
    n_fail = sum(r["result"] == "fail" for r in rows)
    gate = "open" if not n_fail else ("blocked" if case.profile == "partner_share" else "banner")
    prov = [f"pin:{pin}"]
    unverified = ["UNVERIFIED:citation_status:taken from 4d records, europe pmc retraction fields not verified"]
    out = base(case, [pin], ["claim_audit_note"], unverified, "SUCCEEDED", [])
    out.update({
        "stage": "S15l", "semantic_check": "not_performed", "rows": rows, "unsupported": [r["claim_id"] for r in rows if "NO_REF" in r["reasons"]],
        "n_claims": measured(len(rows), "claims", prov, "derived"), "n_fail": measured(n_fail, "claims", prov, "derived"),
        "n_unsupported": measured(sum("NO_REF" in r["reasons"] for r in rows), "claims", prov, "derived"),
        "n_preprint": measured(sum("preprint" in r["flags"] for r in rows), "claims", prov, "derived"),
        "export_gate": gate, "reporting_links": ["TRIPOD_LLM"] if any(r["origin"] == "model" for r in rows) else [],
    })  # fmt: skip
    return finish(S15lOutput, out)


def gate_audit(block: dict) -> dict:
    """The partner-share gate: a blocked audit raises `S15L-REFUSE-AUDIT` with the number of failed claims, and nothing is exported."""
    if block["export_gate"] == "blocked":
        event = {"event": "refusal", "stage": "S15l", "code": "S15L-REFUSE-AUDIT", "rule_id": "claims_failed", "pointer": "/export_gate"}
        raise Refused(refusal("S15L-REFUSE-AUDIT", n=block["n_fail"]["value"]), event)
    return block


def epmc_to_citation(record: dict, status: str = "unchecked") -> dict:
    """Map a Europe PMC lite record to a 4d-style citation record. Preprints carry source PPR and pubType preprint (seen on 2026-12-23). The retraction
    fields were not verified (UNVERIFIED), so the status is never set here beyond the one passed in from 4d."""
    preprint = record.get("source") == "PPR" or record.get("pubType") == "preprint"
    return {"status": status, "published": record.get("firstPublicationDate"), "preprint": preprint, "published_version": False}
