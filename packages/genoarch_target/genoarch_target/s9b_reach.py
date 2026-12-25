"""Step 9b: delivery and tissue-reach feasibility (SB9 sections 2 and 4; backlog SB9-11 and SB9-12).

A reviewer-owned rule table, not a model. A row names a reach family (replacement, oligonucleotide), a tissue set, a reach class, a strength and a source id;
it holds no administration plan, route or dose. A verdict is `reachable`, `conditional` or `not_assessable`, never "intractable". `reachable` needs a signed
table: a draft table caps every cell at `conditional` with S09B-RULE_UNREVIEWED. Small-molecule and antibody families are not assessable here (compound
exposure belongs to Steps 11 and 14). 9b sets only two S09 facts (invariant I2): `coding_sequence_fits_vector` by arithmetic, and `delivery_feasible`, which is
True or None, never False.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import ExpressionIn
from .vocab import MODALITY_FAMILY


class RuleRow(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True)
    id: str
    family: Literal["replacement", "oligonucleotide"]
    tissues: list[str] = Field(min_length=1)
    reach_class: Literal["local_compartment", "receptor_mediated", "vector_tropism"]
    strength: Literal["curated", "assumed"]
    source_ref: str
    note: str | None = None


class ReachRuleTable(BaseModel):
    """A versioned rule table. `signed` needs a signing date and a reviewer reference; `draft` has neither. The SYNTHETIC tables in the tests sign nobody."""

    label: str | None = Field(default=None, alias="_label")
    version: str
    state: Literal["draft", "signed"]
    signed_on: str | None = None
    reviewer_ref: str | None = None
    rows: list[RuleRow]

    @model_validator(mode="after")
    def _signing(self) -> "ReachRuleTable":
        if self.state == "signed" and not (self.signed_on and self.reviewer_ref):
            raise ValueError("a signed table needs signed_on and reviewer_ref")
        if self.state == "draft" and (self.signed_on or self.reviewer_ref):
            raise ValueError("a draft table has no signing date or reviewer")
        if self.signed_on:
            dt.date.fromisoformat(self.signed_on)
        return self

    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True, populate_by_name=True)


def select_table(tables: Sequence[ReachRuleTable], as_of: str) -> ReachRuleTable | None:
    """As-of D uses the latest table signed on or before D, else the latest draft (SB9 section 6)."""
    signed = sorted((t for t in tables if t.state == "signed" and t.signed_on and t.signed_on <= as_of), key=lambda t: (t.signed_on, t.version))
    if signed:
        return signed[-1]
    drafts = sorted((t for t in tables if t.state == "draft"), key=lambda t: t.version)
    return drafts[-1] if drafts else None


def capacity_state(cds: int | None, cap: int | None) -> str:
    """met when the coding length is at most the capacity entered, unmet when longer, unknown when either is missing. No default capacity (S09 section 4)."""
    if cds is None or cap is None:
        return "unknown"
    return "met" if cds <= cap else "unmet"


def expression_state(entry: ExpressionIn | None) -> str:
    """met when S06 covers the tissue and the median is above zero; unknown when the tissue is not covered (TISSUE_NOT_COVERED is not "unmet")."""
    if entry is None or not entry.covered or entry.median_tpm is None:
        return "unknown"
    return "met" if entry.median_tpm > 0 else "unmet"


def _find_row(table: ReachRuleTable | None, family: str, tissue: str) -> RuleRow | None:
    for row in table.rows if table else []:
        if row.family == family and tissue in row.tissues:
            return row
    return None


def reach_cells(
    considered: Sequence[str], tissues: Sequence[str], table: ReachRuleTable | None, cds: int | None, cap: int | None, expression: Mapping[str, ExpressionIn]
) -> list[dict[str, Any]]:
    """One cell per considered modality row and affected tissue. Rows that a mechanism class blocks get no cell."""
    signed = table is not None and table.state == "signed"
    cells: list[dict[str, Any]] = []
    for modality in considered:
        family = MODALITY_FAMILY[modality]
        for tissue in tissues:
            cell: dict[str, Any] = {"modality": modality, "tissue": tissue, "family": family, "verdict": "not_assessable", "conditions": [], "flags": []}
            if family != "small_molecule":
                row = _find_row(table, family, tissue)
                if row is None:
                    cell["flags"].append("S09B-NO_RULE")
                else:
                    cell["conditions"].append({"id": "tissue_in_documented_reach", "state": "met", "strength": row.strength})
                    if family == "replacement":
                        state = capacity_state(cds, cap)
                        cell["conditions"].append({"id": "cds_fits_vector", "state": state, "strength": None})
                        if state == "unknown":
                            cell["flags"].append("S09B-CAPACITY_MISSING")
                        elif state == "unmet":
                            cell["flags"].append("S09B-CDS_EXCEEDS_CAPACITY")
                    else:
                        cell["conditions"].append({"id": "target_expressed_in_tissue", "state": expression_state(expression.get(tissue)), "strength": None})
                    everything_met = all(c["state"] == "met" for c in cell["conditions"])
                    if signed:
                        cell["verdict"] = "reachable" if everything_met else "conditional"
                    else:
                        cell["verdict"] = "conditional"
                        cell["flags"].append("S09B-RULE_UNREVIEWED")
            cells.append(cell)
    return cells


def facts_9b(cells: Sequence[Mapping[str, Any]], table: ReachRuleTable | None, cds: int | None, cap: int | None) -> dict[str, bool | None]:
    """The only two S09 facts 9b may set (I2). `delivery_feasible` is True or None, never False; a draft table gives None."""
    fits = {"met": True, "unmet": False, "unknown": None}[capacity_state(cds, cap)]
    augment = [c for c in cells if c["modality"] == "augment_or_replace"]
    reached = bool(augment) and all(any(k["id"] == "tissue_in_documented_reach" and k["state"] == "met" for k in c["conditions"]) for c in augment)
    return {"coding_sequence_fits_vector": fits, "delivery_feasible": True if (table is not None and table.state == "signed" and reached) else None}


def build_reach_map(
    *, considered: Sequence[str], tissues: Sequence[str], table: ReachRuleTable | None, cds: int | None, cap: int | None, expression: Mapping[str, ExpressionIn]
) -> dict[str, Any]:
    """The `reach_map` block. No tissue: no cells and S09B-NO_TISSUE."""
    cells = reach_cells(considered, tissues, table, cds, cap, expression) if tissues else []
    flags: list[str] = ["S09B-NO_TISSUE"] if not tissues else []
    for cell in cells:
        for code in cell["flags"]:
            if code not in flags:
                flags.append(code)
    return {
        "rule_table": {
            "version": table.version if table else None,
            "state": table.state if table else "draft",
            "signed_on": table.signed_on if table else None,
        },
        "inputs": {"cds_length_nt": cds, "vector_capacity_nt": cap},
        "cells": cells,
        "flags": flags,
    }
