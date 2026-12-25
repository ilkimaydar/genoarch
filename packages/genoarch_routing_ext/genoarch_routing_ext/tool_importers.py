"""SB7-09: importers for the result tables of RaMeDiES, TRAPD, SAIGE-GENE+ and REGENIE, the counts-only summary and the hand-off to 8a (SB7 section 4
8e; backlog row 09, flag LICENCE).

Built under DEFAULT_ASSUMED SB7-D4 ("read tool LICENSE files first"): those files and the tools' output documentation were NOT read here (UNVERIFIED). The
tools run in a separate process on the user's machine and only their TABLES are imported, so no linked code is used (SB7 section 3, ENG01). Because the real
column layouts are unread, an importer is driven by a COLUMN MAP: the default maps below are IMP66 PLACEHOLDERS, and a person supplies the real one. The
specification names no statistic to read, so the importer reads a gene symbol, a p-value (or a minus-log10 p) and an optional family count, nothing else.

On top of the tool's own p-values the platform adds what 8e adds to its native test: one multiplicity step over the declared gene count, an optional
neutral-variant
check, abstention for a small cohort, a counts-only summary (cells of 1 to 4 print `<5`) and a hand-off of significant gene symbols only (checks E1 to E7).
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional

from genoarch_routing.cohort import CORRECTIONS, bh_adjust, bonferroni_adjust, neutral_ratio_ok, suppress
from genoarch_routing.common import RoutingError, make_abstention

from .common_ext import ext_output
from .settings import DEFAULT_IMPORTER, ImporterPolicy

TOOLS = ("ramedies", "trapd", "saigegene", "regenie")
COMMENT_PREFIXES = ("#", "SYNTHETIC")  # a line that starts so is a header comment, not data
P_KINDS = ("p", "neg_log10_p")
COLUMN_MAP_STATUS = "UNVERIFIED: placeholder column names; the real layout of each tool was not read. A person supplies the column map."
DEFAULT_COLUMN_MAPS: Dict[str, Dict[str, Optional[str]]] = {
    "ramedies": {"gene": "gene", "p": "p_value", "p_kind": "p", "families": "n_families"},
    "trapd": {"gene": "gene", "p": "p_value", "p_kind": "p", "families": "n_cases"},
    "saigegene": {"gene": "gene", "p": "p_value", "p_kind": "p", "families": "n_cases"},
    "regenie": {"gene": "gene", "p": "log10p", "p_kind": "neg_log10_p", "families": "n_cases"},
}
_GENE = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,24}$")


def _p_value(raw: str, kind: str) -> float:
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("not finite")
    p = 10.0 ** (-value) if kind == "neg_log10_p" else value
    if not (0.0 <= p <= 1.0) or (kind == "neg_log10_p" and value < 0):
        raise ValueError("outside the unit interval")
    return p


def import_table(tool: str, text: str, column_map: Optional[Mapping[str, Optional[str]]] = None) -> Dict[str, Any]:
    """Parse one tab-separated result table. Returns `{tool, column_map_status, rows, rejected}`; rows hold `gene_symbol`, `p`, `families` (int or
    None) and `line`.

    The first non-comment line is the header. A missing column is an error for the whole table. A bad row is rejected with a closed reason and its line number:
    `gene_symbol_invalid`, `p_not_in_unit_interval`, `families_not_a_count`, `duplicate_gene` (the first row of a gene is kept), `wrong_column_count`.
    """
    if tool not in TOOLS:
        raise RoutingError("tool is not one of ramedies, trapd, saigegene, regenie")
    cmap = dict(DEFAULT_COLUMN_MAPS[tool] if column_map is None else column_map)
    if cmap.get("p_kind") not in P_KINDS or not cmap.get("gene") or not cmap.get("p"):
        raise RoutingError("the column map needs gene, p and a p_kind of p or neg_log10_p")
    lines = [(n, line) for n, line in enumerate(text.splitlines(), start=1) if line.strip() and not line.startswith(COMMENT_PREFIXES)]
    if not lines:
        raise RoutingError("the table has no header line")
    header = lines[0][1].split("\t")
    for needed in ("gene", "p"):
        if cmap[needed] not in header:
            raise RoutingError("a column named by the column map is missing from the header")
    families_col = cmap.get("families")
    if families_col is not None and families_col not in header:
        families_col = None
    rows: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    seen = set()
    for number, line in lines[1:]:
        cells = line.split("\t")
        if len(cells) != len(header):
            rejected.append({"line": number, "reason": "wrong_column_count"})
            continue
        record = dict(zip(header, cells))
        gene = record[cmap["gene"]]
        if not _GENE.match(gene):
            rejected.append({"line": number, "reason": "gene_symbol_invalid"})
            continue
        try:
            p = _p_value(record[cmap["p"]], cmap["p_kind"])
        except ValueError:
            rejected.append({"line": number, "reason": "p_not_in_unit_interval"})
            continue
        families: Optional[int] = None
        if families_col is not None:
            raw = record[families_col]
            if not (raw.isascii() and raw.isdigit()):  # str.isdigit() also accepts superscripts and other scripts, which int() then refuses or misreads
                rejected.append({"line": number, "reason": "families_not_a_count"})
                continue
            families = int(raw)
        if gene in seen:
            rejected.append({"line": number, "reason": "duplicate_gene"})
            continue
        seen.add(gene)
        rows.append({"gene_symbol": gene, "p": p, "families": families, "line": number})
    return {"tool": tool, "column_map_status": COLUMN_MAP_STATUS if column_map is None else "supplied_by_person", "rows": rows, "rejected": rejected}


def summarise(imported: Mapping[str, Any], params: Mapping[str, Any], *, policy: ImporterPolicy = DEFAULT_IMPORTER) -> Dict[str, Any]:
    """The 8e-style summary of one imported table, as a sealed output.

    `params`: `cohort_families` (families behind the table), `min_families`, `tested_genes` (the declared gene count for the multiplicity step), `correction`
    (bonferroni or bh), `alpha`, and optionally `syn_observed`, `syn_expected`, `syn_ratio_bounds`. Abstains with `cohort_too_small` or `control_mismatch`.
    """
    for name in ("cohort_families", "min_families", "tested_genes", "correction", "alpha"):
        if name not in params:
            raise RoutingError("params is missing " + name)
    if params["correction"] not in CORRECTIONS or not (0 < params["alpha"] < 1):
        raise RoutingError("correction or alpha is outside its allowed values")
    notes = [policy.note("SB7-09")]
    common = {
        "tool": imported["tool"],
        "integration": "tables_only_separate_process",
        "column_map_status": imported["column_map_status"],
        "rejected_rows": len(imported["rejected"]),
    }
    families = params["cohort_families"]
    if isinstance(families, bool) or not isinstance(families, int) or families < 0:
        raise RoutingError("cohort_families must be a non-negative whole number")
    cohort = {"families_in": families, "syn_ratio": None}
    if cohort["families_in"] < params["min_families"]:
        abstention = make_abstention(
            "cohort_too_small", {"families": cohort["families_in"], "min_families": params["min_families"]}, n=cohort["families_in"], min=params["min_families"]
        )
        return ext_output(
            "ABSTAINED", notes, cascade_status="ABSTAINED", abstention=abstention, cohort=cohort, genes=[], summary_export=[], handoff_8a=[], **common
        )
    if all(name in params for name in ("syn_observed", "syn_expected", "syn_ratio_bounds")):
        ok, ratio = neutral_ratio_ok(params["syn_observed"], params["syn_expected"], params["syn_ratio_bounds"])
        cohort["syn_ratio"] = float(f"{ratio:.6g}")
        if not ok:
            abstention = make_abstention("control_mismatch", {"syn_ratio": round(ratio, 6)}, r=format(ratio, ".3f"))
            return ext_output(
                "ABSTAINED", notes, cascade_status="ABSTAINED", abstention=abstention, cohort=cohort, genes=[], summary_export=[], handoff_8a=[], **common
            )
    rows = imported["rows"]
    m = params["tested_genes"]
    if not (isinstance(m, int) and m >= len(rows) and m >= 1):
        raise RoutingError("the declared number of tested genes is smaller than the number of genes in the table")
    p_values = [row["p"] for row in rows]
    adjusted = bonferroni_adjust(p_values, m) if params["correction"] == "bonferroni" else bh_adjust(p_values, m)
    genes = [
        {
            "gene_symbol": row["gene_symbol"],
            "test": imported["tool"],
            "p": float(f"{row['p']:.6g}"),
            "p_adj": float(f"{adj:.6g}"),
            "families": row["families"],
            "significant": bool(adj < params["alpha"]),
        }
        for row, adj in zip(rows, adjusted)
    ]
    genes.sort(key=lambda g: (g["p"], g["gene_symbol"]))
    summary = [
        {"gene_symbol": g["gene_symbol"], "families": None if g["families"] is None else suppress(g["families"]), "significant": g["significant"]}
        for g in genes
    ]
    multiplicity = {"correction": params["correction"], "tested_genes": m, "alpha": params["alpha"]}
    return ext_output(
        "ANSWERED",
        notes,
        cohort=cohort,
        genes=genes,
        summary_export=summary,
        handoff_8a=sorted(g["gene_symbol"] for g in genes if g["significant"]),
        multiplicity=multiplicity,
        **common,
    )
