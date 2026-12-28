"""Sub-step 3c (SB2 sections 2 and 4): virtual gene panels as stamped snapshots, and the tiers P1, P2 and P3.

The tiers are a way to order a shortlist for a researcher. They are not clinical classes. A tier never moves because of an inheritance hint, a panel is
used only after it is named (the `restrict` mode also needs an explicit confirmation), and every module result carries an abstention with its reason when
the input is incomplete. Research use only.

Integration shims (no package exists for these neighbours yet): the S01 gene table (`genes`: symbol and hgnc_id), the SL08 panel snapshot (`snapshots`)
and the 4c record shape (`four_c`). They are plain dictionaries here, in the shape of the SYNTHETIC fixtures of the spec.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .codes import (
    CLASS_RANK,
    ENTRY_CLASSES,
    HISTORY_CLASSES,
    LICENCE_CLASSES,
    MOI_CHECKS,
    PANEL_ASOF_REFUSED,
    PANEL_EXCLUSION_REASONS,
    PANEL_MODES,
    PANEL_NOT_CHOSEN,
    PANEL_TERMS_REFUSED,
    RUO_NOTICE,
    SB2_MESSAGES,
    SB2_RESOLVES,
    TIERS,
    abstention,
)

OPEN_CLASSES = ("A", "B")  # licence classes that an `open_only` run accepts, beside the lab's own panels (SB2 section 4)
DEFAULT_MIN_ENTRY_CLASS = "high"  # SB2-D7 is an owner decision: the default is the value the SB2 worked example uses
SUGGESTION_RULE = "overlap_top%d_v0"
COVERAGE_DEFAULT = "coverage_unknown"

# SB2 section 4, MOI hint: the models that a panel's mode of inheritance allows. The hint never moves a tier. `None` means the panel says nothing.
MOI_MODELS: Dict[str, Optional[Set[str]]] = {
    "biallelic": {"ar_hom", "ar_comp_het"},
    "monoallelic": {"de_novo", "ad_inherited"},
    "monoallelic_not_imprinted": {"de_novo", "ad_inherited"},
    "monoallelic_maternally_imprinted": {"de_novo", "ad_inherited"},
    "monoallelic_paternally_imprinted": {"de_novo", "ad_inherited"},
    "monoallelic_and_biallelic": {"de_novo", "ad_inherited", "ar_hom", "ar_comp_het"},
    "monoallelic_and_more_severe_biallelic": {"de_novo", "ad_inherited", "ar_hom", "ar_comp_het"},
    "xlinked_biallelic": {"xl"},
    "xlinked_monoallelic": {"xl"},
    "mitochondrial": {"mt"},
    "unknown": None,
}

# SB2 section 2: GenCC through the 4c resolver. Pairs in the states UNKNOWN or UNGRADED are not listed at all.
FOUR_C_CLASS: Dict[Tuple[str, Optional[str]], str] = {
    ("OK", "Definitive"): "high",
    ("OK", "Strong"): "high",
    ("OK", "Moderate"): "moderate",
    ("LIMITED_OR_BELOW", None): "low",
    ("CONFLICT", None): "not_evaluated",
}


class PanelInputError(ValueError):
    """The 3c input is malformed (a wrong type, an unknown panel, a class that is not in the vocabulary). `code` is a short internal name
    (UNVERIFIED naming) and `path` says where."""

    def __init__(self, code: str, path: str, detail: str = ""):
        super().__init__("%s at %s" % (code, path))  # the message names the code and the place only; typed words stay out of it (VER11-027)
        self.code, self.path, self.detail = code, path, detail


def _require(condition: bool, code: str, path: str, detail: str = "") -> None:
    if not condition:
        raise PanelInputError(code, path, detail)


# --- snapshots ----------------------------------------------------------------------------------------------------------------
def snapshot_digest(entries: Sequence[Mapping[str, Any]]) -> str:
    """SHA-256 of the entries in canonical JSON (sorted keys, compact separators). The same recipe as the SYNTHETIC panel fixtures of the spec."""
    return hashlib.sha256(json.dumps(list(entries), sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def gene_ids(genes: Iterable[Mapping[str, Any]]) -> Dict[str, str]:
    """symbol -> hgnc_id from the S01 gene table (integration shim)."""
    table: Dict[str, str] = {}
    for index, gene in enumerate(genes):
        _require(
            isinstance(gene, Mapping) and isinstance(gene.get("symbol"), str) and isinstance(gene.get("hgnc_id"), str),
            "gene_row_malformed",
            "genes[%d]" % index,
        )
        table[gene["symbol"]] = gene["hgnc_id"]
    return table


def panel_from_four_c(four_c: Mapping[str, Any], disease: str, ids: Mapping[str, str]) -> List[Dict[str, Any]]:
    """A virtual panel from 4c resolver output, for one disease. No second GenCC reader exists: only what 4c states is mapped, with the mapping of
    SB2 section 2."""
    entries: List[Dict[str, Any]] = []
    for gene in four_c.get("genes", []):
        for pair in gene.get("pairs", []):
            if pair.get("disease_mondo") != disease:
                continue
            state, headline = pair.get("state"), pair.get("headline")
            entry_class = FOUR_C_CLASS.get((state, headline)) or FOUR_C_CLASS.get((state, None))
            if entry_class is None:  # UNKNOWN, UNGRADED or a state that is not in the table: not listed
                continue
            hgnc_id = ids.get(gene["hgnc"])
            if hgnc_id is None:
                continue
            entries.append(
                {"hgnc_id": hgnc_id, "symbol": gene["hgnc"], "source_term": "%s:%s" % (state, headline), "entry_class": entry_class, "moi": pair.get("moi")}
            )
    return sorted(entries, key=lambda e: e["hgnc_id"])


def check_snapshot(snapshot: Mapping[str, Any], path: str = "snapshot") -> None:
    """Shape and vocabulary checks, and the stored content digest when one is present. Raises PanelInputError."""
    _require(isinstance(snapshot, Mapping), "snapshot_not_object", path)
    for field in ("source", "panel_id", "source_version", "retrieved_utc", "licence_class", "history", "entries"):
        _require(field in snapshot, "snapshot_field_missing", "%s.%s" % (path, field))
    _require(snapshot["licence_class"] in LICENCE_CLASSES, "licence_class_unknown", path + ".licence_class", str(snapshot["licence_class"]))
    _require(snapshot["history"] in HISTORY_CLASSES, "history_class_unknown", path + ".history", str(snapshot["history"]))
    _require(isinstance(snapshot["entries"], list), "entries_not_list", path + ".entries")
    for index, entry in enumerate(snapshot["entries"]):
        _require(isinstance(entry, Mapping), "entry_not_object", "%s.entries[%d]" % (path, index))
        if "entry_class" in entry:
            _require(entry["entry_class"] in ENTRY_CLASSES, "entry_class_unknown", "%s.entries[%d].entry_class" % (path, index), str(entry["entry_class"]))
    stored = snapshot.get("content_sha256")
    if stored is not None:
        _require(stored == snapshot_digest(snapshot["entries"]), "content_digest_mismatch", path + ".content_sha256")


def normalise_snapshot(snapshot: Mapping[str, Any], ids: Mapping[str, str]) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
    """Entries as `{hgnc_id, entry_class, source_term, moi}`, the source terms that the snapshot's term_map does not know (they become
    `not_evaluated`), and the symbols that could not be resolved.

    An entry that carries its own `entry_class` keeps it. A user panel that names symbols only gets the term `user_listed`; its class comes from the term_map.
    """
    entries: List[Dict[str, Any]] = []
    unmapped: Set[str] = set()
    unresolved: Set[str] = set()
    term_map = snapshot.get("term_map") or {}
    for entry in snapshot["entries"]:
        if "entry_class" in entry:
            entry_class, term = entry["entry_class"], entry.get("source_term")
        else:
            term = entry.get("source_term", "user_listed")
            entry_class = term_map.get(term)
            if entry_class is None:
                unmapped.add(term)
                entry_class = "not_evaluated"
            _require(entry_class in ENTRY_CLASSES, "term_map_class_unknown", "term_map", str(entry_class))
        symbol = entry.get("hgnc_symbol") or entry.get("symbol")
        hgnc_id = entry.get("hgnc_id") or ids.get(symbol)
        if hgnc_id is None:
            unresolved.add(str(symbol))
            continue
        entries.append({"hgnc_id": hgnc_id, "entry_class": entry_class, "source_term": term, "moi": entry.get("moi")})
    return entries, sorted(unmapped), sorted(unresolved)


def snapshot_gate(snapshot: Mapping[str, Any], as_of: Optional[str], open_only: bool) -> Optional[str]:
    """The licence-class gate and the history-class as-of gate (SB2 section 4). Returns an abstention code or None.

    A class U or D source without recorded terms is refused. With `open_only`, only classes A and B (and the lab's own panels) pass. With an as-of date, a
    source
    with no history is refused, a snapshot taken from the live source is refused when it was pinned after the date (otherwise it is shown as approximate), and a
    user panel passes only when it was created by the date. A history class outside the vocabulary is treated like `none`.
    """
    licence = snapshot["licence_class"]
    if licence in ("U", "D") and not snapshot.get("terms_recorded"):
        return PANEL_TERMS_REFUSED
    if open_only and licence not in OPEN_CLASSES and licence != "lab":
        return PANEL_TERMS_REFUSED
    if as_of:
        day = as_of[:10]
        history = snapshot["history"]
        if history == "snapshot_from_now":
            if str(snapshot.get("pinned_at") or "9999-99-99")[:10] > day:
                return PANEL_ASOF_REFUSED
        elif history == "user_versioned":
            if str(snapshot.get("created") or "9999-99-99")[:10] > day:
                return PANEL_ASOF_REFUSED
        else:
            return PANEL_ASOF_REFUSED
    return None


def as_of_label(snapshot: Mapping[str, Any], as_of: Optional[str]) -> Optional[str]:
    """`exact` for a user panel versioned by the date, `approximate` for a snapshot taken from the live source, None without an as-of date."""
    if not as_of:
        return None
    return "approximate" if snapshot["history"] == "snapshot_from_now" else "exact"


def suggest(available: Sequence[Tuple[Mapping[str, Any], Sequence[Mapping[str, Any]]]], s01_genes: Sequence[Mapping[str, Any]], k: int = 4) -> Dict[str, Any]:
    """Rule `overlap_top4_v0`: panels ordered by how many of the top-k ranked S01 genes they contain (then by the smaller size, then by id). A
    suggestion needs confirmation and is never used by itself."""
    top = {gene["hgnc_id"] for gene in sorted(s01_genes, key=lambda g: g["rank"])[:k]}
    rows = []
    for snapshot, entries in available:
        members = {entry["hgnc_id"] for entry in entries}
        rows.append(
            {"panel_id": snapshot["panel_id"], "version": snapshot["source_version"], "overlap": len(members & top), "of": len(top), "size": len(members)}
        )
    rows.sort(key=lambda row: (-row["overlap"], row["size"], row["panel_id"]))
    return {"rule": SUGGESTION_RULE % k, "needs_confirmation": True, "rows": rows}


# --- the case ------------------------------------------------------------------------------------------------------------------
def case_from_s03(
    result: Mapping[str, Any], s01_genes: Optional[Sequence[Mapping[str, Any]]] = None, coverage: Optional[Mapping[str, str]] = None
) -> Dict[str, Any]:
    """The 3c case that follows an S03 result: the shortlisted variants (those that fit a model) with gene and impact, the models, the S01 ranking
    and the coverage map."""
    in_model = {vid for entries in result["models"].values() for entry in entries for vid in entry["variants"]}
    shortlist = []
    for variant in result["variants"]:
        if variant["id"] not in in_model:
            continue
        vep = variant.get("vep") or {}
        shortlist.append({"id": variant["id"], "vep": {"gene": vep.get("gene"), "consequence": vep.get("consequence"), "impact": vep.get("impact")}})
    return {
        "case_id": result["case_id"],
        "shortlist": shortlist,
        "models": result["models"],
        "s01_genes": list(s01_genes) if s01_genes else None,
        "coverage": dict(coverage or {}),
    }


def _check_case(case: Mapping[str, Any]) -> None:
    _require(isinstance(case, Mapping), "case_not_object", "case")
    _require(isinstance(case.get("case_id"), str) and case["case_id"], "case_id_missing", "case.case_id")
    _require(isinstance(case.get("shortlist"), list), "shortlist_not_list", "case.shortlist")
    seen: Set[str] = set()
    for index, item in enumerate(case["shortlist"]):
        path = "case.shortlist[%d]" % index
        _require(isinstance(item, Mapping) and isinstance(item.get("id"), str), "shortlist_item_malformed", path)
        _require(item["id"] not in seen, "shortlist_duplicate_id", path + ".id", item["id"])
        seen.add(item["id"])
        vep = item.get("vep")
        _require(vep is None or isinstance(vep, Mapping), "vep_not_object", path + ".vep")
    _require(isinstance(case.get("models"), Mapping), "models_missing", "case.models")
    for name, entries in case["models"].items():
        _require(isinstance(entries, list), "models_entry_not_list", "case.models.%s" % name)
        for index, entry in enumerate(entries):
            _require(isinstance(entry, Mapping) and isinstance(entry.get("variants"), list), "models_entry_malformed", "case.models.%s[%d]" % (name, index))


def run_3c(
    snapshots: Sequence[Mapping[str, Any]],
    genes: Sequence[Mapping[str, Any]],
    case: Mapping[str, Any],
    *,
    use: Sequence[str],
    run_utc: str,
    mode: str = "tier",
    min_entry_class: str = DEFAULT_MIN_ENTRY_CLASS,
    as_of: Optional[str] = None,
    open_only: bool = False,
    confirmed: bool = True,
) -> Dict[str, Any]:
    """Tier a shortlist against the chosen panels.

    Tier rule (SB2 section 4): a gene is eligible when its best entry class over the chosen panels reaches `min_entry_class`. In an eligible gene a variant with
    impact HIGH, or MODERATE and de novo, is P1 and the others are P2. Every other variant is P3. In `restrict` mode the P3 variants are removed, each with the
    reason `outside_panel` (no chosen panel lists the gene) or `below_min_class` and the panels as evidence. `restrict` needs `confirmed=True`.
    Counts always add up: in = P1 + P2 + P3 + excluded.
    """
    _require(mode in PANEL_MODES, "mode_unknown", "mode", mode)
    _require(min_entry_class in ENTRY_CLASSES, "min_entry_class_unknown", "min_entry_class", min_entry_class)
    _require(isinstance(run_utc, str) and len(run_utc) >= 10, "run_utc_missing", "run_utc")
    _check_case(case)
    ids = gene_ids(genes)
    by_id: Dict[str, Mapping[str, Any]] = {}
    for index, snapshot in enumerate(snapshots):
        check_snapshot(snapshot, "snapshots[%d]" % index)
        _require(snapshot["panel_id"] not in by_id, "panel_id_duplicate", "snapshots[%d].panel_id" % index, snapshot["panel_id"])
        by_id[snapshot["panel_id"]] = snapshot
    for panel_id in use:
        _require(panel_id in by_id, "panel_not_in_snapshots", "use", str(panel_id))
    date = run_utc[:10]
    shortlist = list(case["shortlist"])
    out: Dict[str, Any] = {
        "notice": RUO_NOTICE,
        "case_id": case["case_id"],
        "verdict": "complete",
        "abstentions": [],
        "resources": [],
        "panel_stamp": [],
        "variants": [],
        "panel_genes_without_variants": [],
        "excluded": [],
        "graph_edges": [],
        "risk_ledger": {"stage": "3c", "guarantee": "none"},
        "parameters": {"mode": mode, "min_entry_class": min_entry_class, "as_of": as_of, "open_only": open_only, "confirmed": confirmed, "use": list(use)},
    }

    available: List[Tuple[Mapping[str, Any], List[Dict[str, Any]]]] = []
    for snapshot in snapshots:
        if snapshot_gate(snapshot, as_of, open_only) is None:
            available.append((snapshot, normalise_snapshot(snapshot, ids)[0]))
    s01 = case.get("s01_genes")
    suggestions = suggest(available, s01) if s01 and available else None

    used: List[Tuple[Mapping[str, Any], List[Dict[str, Any]]]] = []
    for panel_id in [] if (mode == "restrict" and not confirmed) else list(dict.fromkeys(use)):  # a panel named twice is used once
        snapshot = by_id[panel_id]
        code = snapshot_gate(snapshot, as_of, open_only)
        if code is not None:
            out["abstentions"].append(abstention(code, SB2_MESSAGES, [SB2_RESOLVES[code]], extra={"panel": panel_id}, panel=panel_id, date=as_of))
            continue
        entries, unmapped, unresolved = normalise_snapshot(snapshot, ids)
        used.append((snapshot, entries))
        stamp = {key: snapshot.get(key) for key in ("source", "panel_id", "n", "source_version", "retrieved_utc", "content_sha256", "licence_class", "export")}
        stamp.update(curated_input=True, n_genes=len(entries), unmapped_terms=unmapped, unresolved_symbols=unresolved, asof=as_of_label(snapshot, as_of))
        out["panel_stamp"].append(stamp)
        out["resources"].append(
            {
                "name": snapshot["panel_id"],
                "version": snapshot["source_version"],
                "released": str(snapshot.get("version_created") or snapshot["retrieved_utc"])[:10],
                "endpoint": snapshot["source"],
                "retrieved_utc": snapshot["retrieved_utc"],
            }
        )

    if not used:
        out["verdict"] = "abstained"
        if not out["abstentions"] or not confirmed or not use:
            out["abstentions"].append(abstention(PANEL_NOT_CHOSEN, SB2_MESSAGES, [SB2_RESOLVES[PANEL_NOT_CHOSEN]]))
        out["variants"] = [{"id": item["id"], "gene": (item.get("vep") or {}).get("gene"), "panel_tier": None, "panels": []} for item in shortlist]
        out["counts"] = {"in": len(shortlist), "P1": 0, "P2": 0, "P3": 0, "excluded": 0}
        out["suggestions"] = suggestions
        return out
    if out["abstentions"]:
        out["verdict"] = "partial"

    model_of: Dict[str, Set[str]] = {}
    for name, entries_of_model in case["models"].items():
        for entry in entries_of_model:
            for vid in entry["variants"]:
                model_of.setdefault(vid, set()).add(name)
    de_novo = {vid for entry in case["models"].get("de_novo", []) for vid in entry["variants"]}
    floor = CLASS_RANK[min_entry_class]
    seen_genes: Set[Optional[str]] = set()
    counts = {"in": len(shortlist), "P1": 0, "P2": 0, "P3": 0, "excluded": 0}
    evidence = ",".join(sorted({"%s@%s" % (snapshot["panel_id"], snapshot["source_version"]) for snapshot, _ in used}))
    for item in shortlist:
        vep = item.get("vep") or {}
        gene, impact = vep.get("gene"), vep.get("impact")
        hgnc_id = ids.get(gene) if gene is not None else None
        seen_genes.add(hgnc_id)
        hits = [(snapshot, entry) for snapshot, entries in used for entry in entries if hgnc_id is not None and entry["hgnc_id"] == hgnc_id]
        best = max((CLASS_RANK[entry["entry_class"]] for _, entry in hits), default=-1)
        eligible = best >= floor
        have = model_of.get(item["id"], set())
        info = []
        for snapshot, entry in hits:
            allowed = MOI_MODELS.get(entry["moi"]) if entry["moi"] else None
            check = "unknown" if (allowed is None or not have) else ("consistent" if allowed & have else "inconsistent")
            info.append(
                {
                    "panel_id": snapshot["panel_id"],
                    "version": snapshot["source_version"],
                    "entry_class": entry["entry_class"],
                    "moi": entry["moi"],
                    "moi_check": check,
                }
            )
        if eligible:
            tier = "P1" if (impact == "HIGH" or (item["id"] in de_novo and impact == "MODERATE")) else "P2"
        else:
            tier = "P3"
        if mode == "restrict" and not eligible:
            out["excluded"].append({"id": item["id"], "reason": "outside_panel" if not hits else "below_min_class", "evidence": evidence})
            counts["excluded"] += 1
            continue
        counts[tier] += 1
        out["variants"].append({"id": item["id"], "gene": gene, "panel_tier": tier, "panels": info})
    out["variants"].sort(key=lambda row: (row["panel_tier"], row["id"]))
    coverage = case.get("coverage") or {}
    rows: List[Dict[str, Any]] = []
    for snapshot, entries in used:
        for entry in entries:
            if CLASS_RANK[entry["entry_class"]] >= floor and entry["hgnc_id"] not in seen_genes:
                row = {"hgnc_id": entry["hgnc_id"], "panel_id": snapshot["panel_id"], "coverage": coverage.get(entry["hgnc_id"], COVERAGE_DEFAULT)}
                if row not in rows:
                    rows.append(row)
    out["panel_genes_without_variants"] = sorted(rows, key=lambda row: (row["hgnc_id"], row["panel_id"]))
    out["counts"] = counts
    out["graph_edges"] = [
        {"from": row["id"], "to": "%s@%s" % (panel["panel_id"], panel["version"]), "type": "panel_member", "source": "3c", "date": date}
        for row in out["variants"]
        for panel in row["panels"]
    ]
    out["suggestions"] = suggestions
    return out


__all__ = [
    "COVERAGE_DEFAULT",
    "DEFAULT_MIN_ENTRY_CLASS",
    "FOUR_C_CLASS",
    "MOI_CHECKS",
    "MOI_MODELS",
    "OPEN_CLASSES",
    "PANEL_EXCLUSION_REASONS",
    "PanelInputError",
    "TIERS",
    "as_of_label",
    "case_from_s03",
    "check_snapshot",
    "gene_ids",
    "normalise_snapshot",
    "panel_from_four_c",
    "run_3c",
    "snapshot_digest",
    "snapshot_gate",
    "suggest",
]
