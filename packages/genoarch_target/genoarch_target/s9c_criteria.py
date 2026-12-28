"""Step 9c: the oligonucleotide variant-criteria screen (SB9 sections 2 and 4; backlog SB9-14, SB9-15, SB9-16 in part).

Published criteria are compared with a variant CLASS (never one person's variant): for three approaches (splice correction, exon skipping, RNA knockdown)
a category is `met`, `partly_met`, `not_met` or `cannot_assess`, with the criteria that decided it. A person completes the assessor-only criteria; the platform
never runs a calculator and never sets `assessed` itself (C5). Class mode is the default and never reaches `met` because functional evidence is always
`not_searched` there. Variant mode is off: a request for it is downgraded to class mode with S09C-REFUSE-VARIANT_MODE and one audit event without free text.

The criteria table is data a person transcribes in their own words (SB9-14, owner decisions SB9-D2 and SB9-D5). Only a SYNTHETIC placeholder table is shipped
in this repository; no real criterion text is encoded. No output uses the word "eligible" (SB9 C1).
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .lint import lint_text
from .models import Variant
from .vocab import APPROACHES, ASSESSOR_TOOLS, SPLICE_CLASS, STALE_DAYS, VARIANT_MODE_FIRST_DATE

TESTS = ("consequence_in_splice_class", "splice_evidence_true", "exon_count_gt_1", "frame_preserved_if_skipped", "mechanism_has_gof_or_dn", "hi_not_sufficient")


class CriterionRow(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True)
    id: str
    kind: Literal["required", "exclusion", "assessor_only"]
    test: str | None = None
    ref: str
    text: str

    @model_validator(mode="after")
    def _test_matches_kind(self) -> "CriterionRow":
        if self.kind == "assessor_only":
            if self.test is not None:
                raise ValueError("an assessor-only criterion has no machine test")
        elif self.test not in TESTS:
            raise ValueError(f"unknown machine test {self.test!r}")
        return self


class CriteriaSource(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True)
    name: str
    version: str
    dated: str
    transcribed_by_role: str | None = None
    second_check: bool = False

    @model_validator(mode="after")
    def _date(self) -> "CriteriaSource":
        dt.date.fromisoformat(self.dated)
        return self


class CriteriaTable(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True, populate_by_name=True)
    label: str | None = Field(default=None, alias="_label")
    source: CriteriaSource
    approaches: dict[str, list[CriterionRow]]

    @model_validator(mode="after")
    def _closed(self) -> "CriteriaTable":
        if set(self.approaches) != set(APPROACHES):
            raise ValueError(f"approaches must be exactly {list(APPROACHES)}")
        ids = [row.id for rows in self.approaches.values() for row in rows]
        if len(ids) != len(set(ids)):
            raise ValueError("criterion ids must be unique")
        return self


def stale(dated: str, as_of: str, newer_known: bool = False) -> bool:
    """Criteria older than 365 days at the as-of date, or a newer version known, are stale (SB9 section 4; the 365 is my pick)."""
    return bool(newer_known) or (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(dated)).days > STALE_DAYS


def asof_refused(as_of: str) -> bool:
    """An as-of date before the online date of the published criteria is refused."""
    return dt.date.fromisoformat(as_of) < dt.date.fromisoformat(VARIANT_MODE_FIRST_DATE)


def build_context(variants: Sequence[Variant], mech_set: Sequence[str], hi_state: str) -> dict[str, Any]:
    """What the machine tests read: variant CLASSES, splice evidence (only a positive result counts for True), exon context, the set and the HI state."""
    splice = [v.splice_evidence for v in variants if v.splice_evidence is not None]
    exons = [v.exon_context for v in variants if v.exon_context is not None]
    return {
        "consequences": {v.consequence for v in variants},
        "splice_evidence": (any(splice) if splice else None),
        "exon_context": exons[0] if exons else None,
        "mech_set": set(mech_set),
        "hi_state": hi_state,
    }


def eval_test(test: str, ctx: Mapping[str, Any]) -> bool | None:
    """One machine test: True, False or None (unknown). Unknown never becomes False."""
    exon = ctx.get("exon_context")
    if test == "consequence_in_splice_class":
        return bool(ctx["consequences"] & SPLICE_CLASS) if ctx["consequences"] else None
    if test == "splice_evidence_true":
        return ctx["splice_evidence"]
    if test == "exon_count_gt_1":
        return None if exon is None else exon.exon_count > 1
    if test == "frame_preserved_if_skipped":
        return None if exon is None else exon.frame_preserved_if_skipped
    if test == "mechanism_has_gof_or_dn":
        return bool(ctx["mech_set"] & {"GoF", "DN"})
    if test == "hi_not_sufficient":
        return None if ctx["hi_state"] == "unavailable" else ctx["hi_state"] != "sufficient"
    raise KeyError(test)


def category(criteria: Sequence[Mapping[str, Any]], functional: str) -> tuple[str, str | None]:
    """The published tiers as categories (my mapping): functional evidence against, or any criterion not met, gives not_met; a machine criterion unknown
    gives cannot_assess; all met with supporting functional evidence and no assessor criterion pending gives met; anything else partly_met."""
    if functional == "contradicts":
        return "not_met", "functional_failure"
    failed = [c for c in criteria if c["state"] == "not_met"]
    if failed:
        return "not_met", ("molecular_exclusion" if any(c["kind"] == "exclusion" for c in failed) else "molecular_unlikely")
    if any(c["state"] == "unknown" and c["kind"] != "assessor_only" for c in criteria):
        return "cannot_assess", "insufficient"
    pending = [c for c in criteria if c["kind"] == "assessor_only" and c["state"] != "met"]
    if functional == "supports" and not pending:
        return "met", None
    return "partly_met", None


def eval_approach(approach: str, rows: Sequence[CriterionRow], ctx: Mapping[str, Any], functional: str = "not_searched") -> dict[str, Any]:
    """Evaluate one approach: machine criteria from the context, assessor-only criteria left `unknown` for a person."""
    criteria: list[dict[str, Any]] = []
    for row in rows:
        if row.kind == "assessor_only":
            criteria.append({"id": row.id, "state": "unknown", "by": "assessor", "kind": row.kind, "ref": row.ref})
            continue
        verdict = eval_test(str(row.test), ctx)
        criteria.append(
            {"id": row.id, "state": "unknown" if verdict is None else ("met" if verdict else "not_met"), "by": "machine", "kind": row.kind, "ref": row.ref}
        )
    cat, basis = category(criteria, functional)
    return {
        "approach": approach,
        "category": cat,
        "functional_evidence": functional,
        "basis": basis,
        "criteria": criteria,
        "assay_needed": cat == "partly_met" and functional in ("none", "not_searched"),
    }


def lint_table(table: CriteriaTable) -> list[str]:
    """Ids of criteria whose transcribed text fails the stand-in output check (production: F2b)."""
    return [row.id for rows in table.approaches.values() for row in rows if lint_text(row.text)]


def build_oligo_criteria(
    *,
    table: CriteriaTable,
    variants: Sequence[Variant],
    mech_set: Sequence[str],
    hi_state: str,
    as_of: str,
    requested_mode: str = "class",
    newer_known: bool = False,
    run_ref: str = "SYNTH-RUN-0000",
    run_utc: str = "1970-01-01T00:00:00Z",
) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    """The `oligo_criteria` block in class mode (state `prefill`) and the audit events. None when the as-of date is refused (the block is omitted)."""
    if asof_refused(as_of):
        return None, []
    ctx = build_context(variants, mech_set, hi_state)
    approaches = [eval_approach(name, table.approaches[name], ctx) for name in APPROACHES]
    flags = ["S09C-CLASS_MODE"]
    events: list[dict[str, str]] = []
    block: dict[str, Any] = {
        "mode": "class",
        "state": "prefill",
        "criteria_source": {"name": table.source.name, "version": table.source.version, "dated": table.source.dated},
        "approaches": approaches,
        "assessor": None,
        "note_id": "criteria_scope_note",
        "flags": flags,
    }
    if requested_mode == "variant":
        flags.append("S09C-REFUSE-VARIANT_MODE")
        block["requested_mode"] = "variant"
        events.append({"event": "scope_guard_refusal", "code": "S09C-REFUSE-VARIANT_MODE", "run_ref": run_ref, "at": run_utc})
    if stale(table.source.dated, as_of, newer_known):
        flags.append("S09C-CRITERIA_STALE")
    if lint_table(table):
        flags.append("S09C-REFUSE-LINT")
    if any(a["assay_needed"] for a in approaches):
        flags.append("S09C-ASSAY_NEEDED")
    return block, events


def apply_assessor_record(block: Mapping[str, Any], record: Mapping[str, Any], table: CriteriaTable) -> dict[str, Any]:
    """Merge a PERSON's completed assessor record into a prefill block (C5). This package never makes such a record.

    The record holds `role`, `ref`, `date`, `tool` (manual, n1c_calculator or avec), `tool_version`, `criteria_version` (it must equal the table version),
    `criteria` (assessor-only criterion id to met or not_met, every one of them) and optionally `functional_evidence` (approach to supports,
    contradicts or none).
    """
    need = {"role", "ref", "date", "tool", "tool_version", "criteria_version", "criteria"}
    missing = need - set(record)
    if missing:
        raise ValueError(f"assessor record incomplete: {sorted(missing)}")
    if record["tool"] not in ASSESSOR_TOOLS:
        raise ValueError("assessor tool is not in the closed list")
    if record["criteria_version"] != table.source.version:
        raise ValueError("assessor record was made against another criteria version")
    dt.date.fromisoformat(str(record["date"]))
    assessor_ids = {row.id for rows in table.approaches.values() for row in rows if row.kind == "assessor_only"}
    answered = dict(record["criteria"])
    if set(answered) != assessor_ids or any(v not in ("met", "not_met") for v in answered.values()):
        raise ValueError("an assessed record resolves every assessor-only criterion with met or not_met")
    functional = dict(record.get("functional_evidence") or {})
    if any(v not in ("supports", "contradicts", "none") for v in functional.values()) or set(functional) - set(APPROACHES):
        raise ValueError("functional evidence uses supports, contradicts or none, per approach")
    approaches = []
    for item in block["approaches"]:
        criteria = [dict(c, state=answered[c["id"]]) if c["id"] in answered else dict(c) for c in item["criteria"]]
        fe = functional.get(item["approach"], "not_searched")
        cat, basis = category(criteria, fe)
        if block.get("mode") == "class" and cat == "met":  # class mode never reaches `met` (SB9 C4); the person's record raises it at most to partly_met
            cat = "partly_met"
        approaches.append(
            {
                **item,
                "criteria": criteria,
                "functional_evidence": fe,
                "category": cat,
                "basis": basis,
                "assay_needed": cat == "partly_met" and fe in ("none", "not_searched"),
            }
        )
    flags = [f for f in block["flags"] if f != "S09C-ASSAY_NEEDED"] + (["S09C-ASSAY_NEEDED"] if any(a["assay_needed"] for a in approaches) else [])
    assessor = {k: record[k] for k in ("role", "ref", "date", "tool", "tool_version", "criteria_version")}
    return {**block, "state": "assessed", "approaches": approaches, "assessor": assessor, "flags": flags}


__all__ = ["CriteriaTable", "build_oligo_criteria", "apply_assessor_record", "category", "eval_approach", "stale", "asof_refused"]
