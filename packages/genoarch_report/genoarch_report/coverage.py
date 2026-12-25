"""Coverage, what was not tested, and which nomenclature may be printed (S17 sections 4.3 and 4.5).

A gene with no candidate variant is never described as excluded: its sentence is filled from a fixed template by its typed coverage state, and the state
defaults to `coverage_unknown` when no source reported (coverage ingestion is R2). A modality counts as assessed only if an owning stage sent a SUCCEEDED
record. S04's transcript, `c.` and `p.` strings print only when every one of them has a passing validation record for that exact string and no record
for it says `invalid` or `error` (a validator that is down or two that disagree leave coordinates only, S17 section 7).
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .constants import MODALITIES
from .model import Envelope, HgvsCheck, S04Variant, S05Hypothesis, S17Input
from .templates import TemplateSet


def coverage_map(inp: S17Input) -> dict[str, dict[str, Any]]:
    """Coverage rows by gene, as plain dictionaries (the form hashed into a sign-off's evidence view)."""
    return {row.gene: row.model_dump(mode="json") for row in inp.coverage.rows}


def gene_coverage(hypotheses: Sequence[S05Hypothesis], coverage: Mapping[str, Mapping[str, Any]], templates: TemplateSet) -> list[dict[str, Any]]:
    """One entry per hypothesis gene. A gene with no candidate variant also gets the typed sentence of its coverage state."""
    genes: list[dict[str, Any]] = []
    for hyp in hypotheses:
        row = coverage.get(hyp.gene_symbol)
        state = row["state"] if row else "coverage_unknown"
        entry: dict[str, Any] = {
            "gene": hyp.gene_symbol,
            "state": state,
            "ref": row["ref"] if row else None,
            "detail": row.get("detail") if row else None,
            "statement": None,
        }
        if not hyp.variants:
            entry["statement"] = negative_statement(templates, state, hyp.gene_symbol, entry["ref"], entry["detail"])
        genes.append(entry)
    return genes


def negative_statement(templates: TemplateSet, state: str, gene: str, ref: Any, detail: Any) -> str:
    """The sentence for a gene with no candidate variant, by coverage state."""
    values = {"gene": gene, "ref": ref, "detail": detail}
    template_id = f"coverage.{state}"
    return templates.render(template_id, **{name: values[name] for name in templates.slots(template_id)})


def modality_rows(by: Mapping[str, Envelope]) -> list[dict[str, Any]]:
    """The modality register: assessed only when every owning stage of the SNV and indel row succeeded, or any owning stage of another row did."""
    rows: list[dict[str, Any]] = []
    for modality, owners in MODALITIES:
        if not owners:
            done = False
        elif modality == "snv_indel":
            done = all(by[o].status == "SUCCEEDED" for o in owners if o in by) and all(o in by for o in owners)
        else:
            done = any(o in by and by[o].status == "SUCCEEDED" for o in owners)
        rows.append({"modality": modality, "state": "assessed_see_gene_coverage" if done else "not_assessed", "owner_stages": list(owners)})
    return rows


def printable_nomenclature(variant: S04Variant, checks: Sequence[HgvsCheck]) -> tuple[list[str], str]:
    """(strings to print, status). Strings print only when each has a valid record and none of its records says invalid or error."""
    hgvs = variant.hgvs
    wanted = [f"{hgvs.transcript}:{value}" for value in (hgvs.c, hgvs.p) if value] if hgvs and hgvs.transcript else []
    mine = [c for c in checks if c.variant_id == variant.id]
    valid = {c.input for c in mine if c.status == "valid"}
    broken = {c.input for c in mine if c.status != "valid"}
    if wanted and all(w in valid and w not in broken for w in wanted):
        return wanted, "validated"
    return [], "not_printed_unvalidated"
