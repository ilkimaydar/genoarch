"""Repeat module (S20 §4.5; backlog S20-13): imported caller output, a STRchive-style catalogue join, threshold status, a gnomAD size view and the
phenotype gate.

LICENCE flag D-S20-4 (OWNER+LICENCE), built under its default `import_only` (DEFAULT_ASSUMED): the caller's OUTPUT is imported, the caller is never
run (S20 §3 tool table; the
route goes through `licence.tool_route`, so a worker route is refused under the default). STRchive data are class B (CC BY 4.0 as the spec read its
README) and the gnomAD
STR table is class C (ODbL, terms UNVERIFIED), so both are read from SYNTHETIC fixtures only and nothing is downloaded.

What the spec gives (S20 §3, §4.5): catalogue fields `pathogenic_min`, `benign_max`, `intermediate_min`, `inheritance`, `disease`; "compare sizes with
benign, intermediate and
pathogenic bounds"; "flag loci whose disease matches the HPO terms"; other loci "computed but hidden unless the user opts in (predictive findings)";
"every positive carries
`needs_confirmation`". What it does NOT give, so it is a PICK here and UNVERIFIED: the shape of the caller files (a simplified synthetic shape is
read, not ExpansionHunter's
real JSON or VCF), the locus id and gene field names, a `disease_hpo` list (real STRchive rows may not carry one), the gap rule below, the cap on
calls and the gnomAD STR layout.

Status rule (PICK): `pathogenic_range` from `pathogenic_min` up; `intermediate_range` from `intermediate_min` up to just below `pathogenic_min`;
`within_normal` up to `benign_max`;
a size in the gap between `benign_max` and `intermediate_min` is `unassessable` (the spec states no word for it); a locus with neither bound is
`unassessable`. A positive is
`pathogenic_range` or `intermediate_range`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Optional

from .constants import LABEL, REPEAT_STATUSES, RUO_NOTICE, SYNTHETIC_NOTICE
from .decisions import DEFAULT_SETTINGS, DecisionSettings
from .licence import tool_route

MAX_CALLS = 5000  # PICK (UNVERIFIED): a cap on loci per file (S20 §7 asks for size caps and gives no number)
POSITIVE = ("pathogenic_range", "intermediate_range")
CONFIRMATION_MESSAGE = (
    "Caller estimate only. Confirm with an orthogonal assay: in 11,631 patients, 68 of 81 expansion calls were confirmed as full pathogenic "
    "(figures as quoted in S20 section 4.5)."
)
HIDDEN_NOTE = "Loci that do not match the phenotype are computed and not shown (predictive findings); opt in to list them."


class RepeatError(ValueError):
    """A catalogue or call file is not usable; the message names the rule, never the data."""


@dataclass(frozen=True)
class RepeatLocus:
    """One catalogue row in the shape of S20 §3 (`pathogenic_min`, `benign_max`, `intermediate_min`, `inheritance`, `disease`) plus a locus id, a gene
    and HPO terms (stand-ins)."""

    locus_id: str
    gene: str
    pathogenic_min: Optional[int]
    benign_max: Optional[int]
    intermediate_min: Optional[int]
    inheritance: str
    disease: str
    disease_hpo: tuple[str, ...]


def _opt_int(value: Any, field: str) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RepeatError(f"{field} is a non-negative integer or null")
    return value


def load_loci(data: Mapping[str, Any]) -> dict[str, RepeatLocus]:
    """Read a SYNTHETIC catalogue (`synthetic_notice`, `release`, `loci`). Refuses a missing notice, a repeated locus id and bounds that contradict
    each other."""
    if data.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise RepeatError("a catalogue fixture carries the synthetic_notice field")
    out: dict[str, RepeatLocus] = {}
    for item in data.get("loci", []):
        locus_id = item.get("locus_id")
        if not isinstance(locus_id, str) or not locus_id or locus_id in out:
            raise RepeatError("a locus id is a non-empty text and appears once")
        row = RepeatLocus(
            locus_id,
            str(item.get("gene", "")),
            _opt_int(item.get("pathogenic_min"), "pathogenic_min"),
            _opt_int(item.get("benign_max"), "benign_max"),
            _opt_int(item.get("intermediate_min"), "intermediate_min"),
            str(item.get("inheritance", "")),
            str(item.get("disease", "")),
            tuple(sorted(str(t) for t in item.get("disease_hpo", []))),
        )
        bounds = [b for b in (row.benign_max, row.intermediate_min, row.pathogenic_min) if b is not None]
        if bounds != sorted(bounds) or (row.benign_max is not None and row.intermediate_min is not None and row.benign_max >= row.intermediate_min):
            raise RepeatError("bounds run benign_max < intermediate_min <= pathogenic_min")
        out[locus_id] = row
    if not out:
        raise RepeatError("a catalogue with at least one locus is needed")
    return out


def repeat_status(size: int, locus: RepeatLocus) -> str:
    """The status of one allele size against the locus bounds (see the module docstring for the rule)."""
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise RepeatError("an allele size is a non-negative integer")
    if locus.pathogenic_min is None and locus.benign_max is None:
        return "unassessable"
    if locus.pathogenic_min is not None and size >= locus.pathogenic_min:
        return "pathogenic_range"
    if locus.intermediate_min is not None and size >= locus.intermediate_min:
        return "intermediate_range"
    if locus.benign_max is not None and size <= locus.benign_max:
        return "within_normal"
    if locus.intermediate_min is None and locus.benign_max is not None:
        return "intermediate_range"  # no intermediate bound: everything between the benign maximum and the pathogenic minimum is the grey zone
    return "unassessable"


def parse_repeat_calls(data: Mapping[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Read a SYNTHETIC caller file (`synthetic_notice`, `caller`, `calls`: `locus_id` and `alleles` of `size` with an optional `ci` pair).
    Returns the calls and the dropped count.

    A call with no locus id, no allele, more than two alleles or a bad size or interval is dropped and counted. More than `MAX_CALLS` calls is refused.
    """
    if data.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise RepeatError("a caller fixture carries the synthetic_notice field")
    raw = data.get("calls", [])
    if not isinstance(raw, list) or len(raw) > MAX_CALLS:
        raise RepeatError("calls is a list of at most MAX_CALLS entries")
    calls: list[dict[str, Any]] = []
    dropped = 0
    for item in raw:
        try:
            locus_id = item["locus_id"]
            alleles = []
            for allele in item["alleles"]:
                size = allele["size"]
                ci = allele.get("ci")
                if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                    raise RepeatError("size")
                if ci is not None and (len(ci) != 2 or not all(isinstance(v, int) and not isinstance(v, bool) for v in ci) or not ci[0] <= size <= ci[1]):
                    raise RepeatError("ci")
                alleles.append({"size": size, **({"ci": list(ci)} if ci is not None else {})})
            if not isinstance(locus_id, str) or not locus_id or not 1 <= len(alleles) <= 2:
                raise RepeatError("shape")
        except (KeyError, TypeError, RepeatError):
            dropped += 1
            continue
        calls.append({"locus_id": locus_id, "alleles": alleles})
    return calls, dropped


def _matched_terms(locus: RepeatLocus, hpo_terms: Iterable[str], ancestors: Optional[Mapping[str, Iterable[str]]]) -> list[str]:
    """Locus terms that equal a case term or an ancestor of one (`ancestors` maps a term to its ancestors; none given means exact match only)."""
    reach: set[str] = set()
    for term in hpo_terms:
        reach.add(term)
        reach.update((ancestors or {}).get(term, ()))
    return sorted(set(locus.disease_hpo) & reach)


def assess_repeats(
    calls: list[dict[str, Any]],
    loci: Mapping[str, RepeatLocus],
    hpo_terms: Iterable[str],
    *,
    opt_in_all: bool = False,
    ancestors: Optional[Mapping[str, Iterable[str]]] = None,
    route: str = "import_output",
    settings: DecisionSettings = DEFAULT_SETTINGS,
    decisions: Optional[Mapping[str, str]] = None,
) -> dict[str, Any]:
    """Join calls to the catalogue and apply the phenotype gate; the `repeats` list has the S20 §2 keys (locus, gene, alleles, catalogue,
    threshold_status, phenotype_flag, needs_confirmation).

    The tool route is checked first (`expansionhunter`, default `import_output`): a refused route returns the LICENCE_DENIED abstention and no
    rows. A call at a locus with no catalogue
    row is counted under `no_catalogue_row` and never given a status. Loci without a phenotype match are counted under `hidden_count` and not
    listed unless `opt_in_all`.
    """
    verdict = tool_route("expansionhunter", route, settings=settings, decisions=decisions)
    base: dict[str, Any] = {"label": LABEL, "notice": RUO_NOTICE, "default_assumed": settings.stamp("D-S20-4"), "route": verdict.to_dict()}
    if not verdict.allowed:
        return {**base, "repeats": [], "hidden_count": 0, "no_catalogue_row": 0, "abstentions": [verdict.abstention]}
    terms = list(hpo_terms)
    rows: list[dict[str, Any]] = []
    hidden = missing = 0
    for call in sorted(calls, key=lambda c: c["locus_id"]):
        locus = loci.get(call["locus_id"])
        if locus is None:
            missing += 1
            continue
        matched = _matched_terms(locus, terms, ancestors)
        if not matched and not opt_in_all:
            hidden += 1
            continue
        statuses = [repeat_status(a["size"], locus) for a in call["alleles"]]
        assert all(s in REPEAT_STATUSES for s in statuses)
        rows.append(
            {
                "locus": locus.locus_id,
                "gene": locus.gene,
                "alleles": call["alleles"],
                "catalogue": {
                    "source": "synthetic STRchive-style row",
                    "benign_max": locus.benign_max,
                    "intermediate_min": locus.intermediate_min,
                    "pathogenic_min": locus.pathogenic_min,
                    "inheritance": locus.inheritance,
                    "disease": locus.disease,
                },
                "threshold_status": statuses,
                "phenotype_flag": bool(matched),
                "matched_terms": matched,
                "opted_in": bool(opt_in_all and not matched),
                "needs_confirmation": any(s in POSITIVE for s in statuses),
                "message": CONFIRMATION_MESSAGE if any(s in POSITIVE for s in statuses) else None,
            }
        )
    return {**base, "repeats": rows, "hidden_count": hidden, "hidden_note": HIDDEN_NOTE if hidden else None, "no_catalogue_row": missing, "abstentions": []}


def str_distribution(rows: Iterable[Mapping[str, Any]], locus: RepeatLocus) -> dict[str, dict[str, int]]:
    """Per-ancestry view of a SYNTHETIC gnomAD-STR-like table (`locus_id`, `ancestry`, `size`, `n_alleles`): alleles seen, the largest size and
    alleles at or above `pathogenic_min`.

    The real table layout is UNVERIFIED (class C, ODbL as the terms page reads). A count of zero is not a frequency claim: absence from a table is not rarity.
    """
    out: dict[str, dict[str, int]] = {}
    for row in rows:
        if row.get("locus_id") != locus.locus_id:
            continue
        size, n = row["size"], row["n_alleles"]
        if isinstance(size, bool) or isinstance(n, bool) or not isinstance(size, int) or not isinstance(n, int) or size < 0 or n < 0:
            raise RepeatError("size and n_alleles are non-negative integers")
        cell = out.setdefault(str(row["ancestry"]), {"n_alleles": 0, "max_size": 0, "n_at_or_above_pathogenic_min": 0})
        cell["n_alleles"] += n
        cell["max_size"] = max(cell["max_size"], size)
        if locus.pathogenic_min is not None and size >= locus.pathogenic_min:
            cell["n_at_or_above_pathogenic_min"] += n
    return dict(sorted(out.items()))
