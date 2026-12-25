"""Edits to the S03, S04, S05 and S06 contracts and their fixtures (S20 §2 table "Minimal changes to existing specs"; backlog S20-03; OWNER decision D-S20-6).

Built under the default `approved_one_amendment` (DEFAULT_ASSUMED: one consolidated amendment, DEC01 OD-044 option A; no owner has recorded it). These
are pure functions over plain
dicts: the real S03 to S06 packages are not edited here (a change in another package is a proposed diff in PATCH_NOTES.md), and their real field
shapes were not read in this build, so
every input shape below is a stand-in named after the stage (integration shim). Under `not_approved` each function returns the unedited behaviour, so
the output changes with the setting.
The S02 row of the table is not in this pool.

The five edits: S03 routes SV records as `routed_to_S20` and relabels an `ar_hom` SNV inside an S20 loss as `ar_comp_het` with the flag
`hemizygous_in_deletion` ("my reasoning", S20 §2);
S04 gets a reworded line and takes `suggested_evidence` only after a person accepts it; S05's variant-id pattern admits event ids and S20's
`resolves_with` reads as `rna_or_sv_analysis`;
S06 `variants[]` gains `class` and `genes[]`, and the event verdict is the best gene LLR minus ln(k) (S06's rule, S20 §4.4).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Optional

from .decisions import DEFAULT_SETTINGS, DecisionSettings

EVENT_ID_PATTERN = re.compile(
    r"^sv-(?:[0-9]{1,2}|X|Y|MT)-[0-9]+-[0-9]+-[A-Z]{3}$"
)  # S20 §2 `sv-<chrom>-<start>-<end>-<type>`; the type spelling (three capitals) is a PICK
SNV_ID_PATTERN = re.compile(r"^(?:[0-9]{1,2}|X|Y|MT)-[0-9]+-[ACGTN]+-[ACGTN]+$")  # stand-in for S05's existing pattern (its text was not read: UNVERIFIED)
S05_KIND = "rna_or_sv_analysis"  # S20 §2: "read S20's `resolves_with` as `rna_or_sv_analysis`"
# own words for the S04 §4.1 reword
S04_LINE = "SV and CNV classes belong to the structural-variant stage under clingen_cnv2020; the small-variant engine is unchanged."
VARIANT_CLASSES = ("SNV_INDEL", "SV", "CNV", "REPEAT")  # S20 §2, S06 row
KIND_CLASS = {
    "sv_vcf": "SV",
    "cnv_bed": "CNV",
    "cnv_vcf": "CNV",
    "repeat": "REPEAT",
    "small": "SNV_INDEL",
}  # PICK: file kind (S20 §2 `files[].kind`) to S06 class
REASON = "D-S20-6"


def _approved(settings: DecisionSettings) -> bool:
    return settings.contract_edits == "approved_one_amendment"


def exclusion_reason(record_kind: str, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """S03 `excluded`: an SV or CNV record is `routed_to_S20` once the edits are approved, `out_of_domain` before (S20 §2, S03 row)."""
    if record_kind not in ("sv", "cnv", "small"):
        raise ValueError("record_kind is sv, cnv or small")
    reason = "routed_to_S20" if record_kind in ("sv", "cnv") and _approved(settings) else ("out_of_domain" if record_kind in ("sv", "cnv") else None)
    return {"record_kind": record_kind, "excluded_as": reason, "default_assumed": settings.stamp(REASON)}


def relabel_hemizygous(
    models: Mapping[str, Sequence[Mapping[str, Any]]], handoffs: Iterable[Mapping[str, Any]], settings: DecisionSettings = DEFAULT_SETTINGS
) -> dict[str, Any]:
    """Move an `ar_hom` entry whose variant sits inside an S20 loss to `ar_comp_het`, keeping the variant and adding the event id and the flag
    `hemizygous_in_deletion` (S20 §2, S03 row).

    `models` maps a model name to entries `{gene, variants[...]}`; `handoffs` are `{event, variant, gene}` items. Nothing else moves; the input is not changed.
    """
    out: dict[str, list[dict[str, Any]]] = {name: [dict(e) for e in entries] for name, entries in models.items()}
    moved = []
    if _approved(settings):
        for hand in sorted(handoffs, key=lambda h: (h["event"], h["variant"])):
            for entry in list(out.get("ar_hom", [])):
                if hand["variant"] in entry.get("variants", ()) and entry.get("gene") == hand.get("gene"):
                    out["ar_hom"].remove(entry)
                    relabelled = {
                        **entry,
                        "variants": [*entry["variants"], hand["event"]],
                        "flags": sorted({*entry.get("flags", ()), "hemizygous_in_deletion"}),
                    }
                    out.setdefault("ar_comp_het", []).append(relabelled)
                    moved.append({"gene": entry.get("gene"), "variant": hand["variant"], "event": hand["event"]})
    return {"models": {name: out[name] for name in sorted(out)}, "relabelled": moved, "default_assumed": settings.stamp(REASON)}


def gate_suggested_evidence(suggestions: Iterable[Mapping[str, Any]], accepted: Iterable[str], settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """S04 §4.1: a suggestion (`id`, `event`, `code`, `points`) enters as `user_evidence` only when a person accepted its id AND gave a citation; the
    rest stay pending."""
    accepted_ids = set(accepted)
    entered, pending = [], []
    for item in suggestions:
        ok = _approved(settings) and item["id"] in accepted_ids and bool(str(item.get("citation", "")).strip())
        if ok:
            entered.append({"event": item["event"], "code": item["code"], "points": item["points"], "citation": item["citation"], "from": item["id"]})
        else:
            pending.append(item["id"])
    return {"user_evidence": entered, "pending": sorted(pending), "s04_line": S04_LINE, "default_assumed": settings.stamp(REASON)}


def admits_variant_id(variant_id: str, settings: DecisionSettings = DEFAULT_SETTINGS) -> bool:
    """S05: the variant-id pattern admits an S20 event id once the edits are approved; a small-variant id always passes."""
    return bool(SNV_ID_PATTERN.match(variant_id) or (_approved(settings) and EVENT_ID_PATTERN.match(variant_id)))


def read_resolves_with(item: Mapping[str, Any], settings: DecisionSettings = DEFAULT_SETTINGS) -> Optional[dict[str, Any]]:
    """S05 reads an S20 `resolves_with` item (a token with free text) as the kind `rna_or_sv_analysis`; None before the edits are approved."""
    if not _approved(settings):
        return None
    return {"kind": S05_KIND, "token": item.get("token"), "text": item.get("text", item.get("action")), "default_assumed": settings.stamp(REASON)}


def s06_variant_entry(event_id: str, file_kind: str, genes: Sequence[str], settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """S06 `variants[]` entry for an event: its `class` and `genes[]` (S20 §2, S06 row). Before the edits are approved the entry has neither field."""
    if file_kind not in KIND_CLASS:
        raise ValueError("unknown file kind")
    entry: dict[str, Any] = {"id": event_id}
    if _approved(settings):
        entry.update({"class": KIND_CLASS[file_kind], "genes": sorted(genes)})
    return {**entry, "default_assumed": settings.stamp(REASON)}


def event_verdict(gene_llrs: Mapping[str, float], k: int, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """S06's rule for an event (S20 §4.4, "my pick"): the best gene log-odds minus ln(k), k the protein-coding genes it covers. No gene, k below 1, or any
    gene value that is not a finite number gives no score, never zero and never a value that cannot be compared (VER23-014)."""
    base = {"rule": "best gene log-odds minus ln(k)", "k": k, "default_assumed": settings.stamp(REASON)}
    if not gene_llrs or isinstance(k, bool) or not isinstance(k, int) or k < 1:
        return {**base, "score": None, "best_gene": None}
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in gene_llrs.values()):
        return {**base, "score": None, "best_gene": None}
    best = max(sorted(gene_llrs), key=lambda g: gene_llrs[g])
    return {**base, "score": round(gene_llrs[best] - math.log(k), 6), "best_gene": best}
