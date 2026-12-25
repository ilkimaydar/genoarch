"""The `clingen_cnv2020` rubric engine in integer hundredths (S20 §4.3, backlog S20-08), written from the spec's own description and reference script.

What it does: scores Sections 1 and 3, the Section 2 overlap codes the injected dosage rows support, and 4O (common population variation); adds the user's
evidence
inside each code's range; scores the nominal call and the breakpoint-interval corners; and abstains from a class when the class differs between them. What
it does not
do: the Riggs tables were not checked against the paper and the 2021 correction was not read (a human diff is the backlog's precondition, S20-08); 2H is
never awarded
(`2H_unassessable`, S20 §4.3); 2E needs S04's PVS1 tree, which has no package, so an intragenic event is flagged `2E_needs_pvs1` and gets no 2E points;
Sections 4A to 4N and
5A to 5H are the user's; the gain codes 2C to 2E and 2I to 2L are not assigned automatically (flag `gain_codes_partly_assessed`). Aggregation across genes
(the highest code
inside 2A to 2E, one benign code, 2H once) is the spec's own pick. The output is a rubric class, never a probability: `p_calibrated` is always None (S20 §5).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Optional

from .bins import direction
from .constants import (
    BENIGN_CODES,
    COMMON_4O,
    GAIN_S2,
    LOSS_S2,
    RUBRIC_SENTENCE,
    RULESET,
    SECTION1_NO_CODING,
    SECTION3_POINTS,
    SECTION3_THRESHOLDS,
    TABLE_VERSION,
    TIER_CUTS,
    TIER_ORDER,
    USER_RANGE,
)
from .dosage import DosageSnapshot
from .genes import GenePart, GeneTable, gene_part
from .models import Event

SECTION3_CODES = {0: "3A", 45: "3B", 90: "3C"}


def tier(hundredths: int) -> str:
    """Five-tier class from points in hundredths: P at 99 or more, LP 90 to 98, VUS -89 to 89, LB -98 to -90, B at -99 or less (S20 §4.3)."""
    for cut, name in TIER_CUTS:
        if hundredths >= cut:
            return name
    return "B"


def gene_count_points(kind: str, n_genes: int) -> int:
    """Section 3 points: loss 0.45 from 25 genes and 0.90 from 35; gain 0.45 from 35 and 0.90 from 50 (S20 §4.3)."""
    lo, hi = SECTION3_THRESHOLDS[kind]
    return SECTION3_POINTS[1] if n_genes >= hi else SECTION3_POINTS[0] if n_genes >= lo else 0


def clip_user_evidence(items: Sequence[tuple[str, int]]) -> tuple[int, list[str]]:
    """Sum of user points with each code clipped to its allowed range (hundredths); returns (total, codes that were clipped)."""
    total, clipped = 0, []
    for code, points in items:
        lo, hi = USER_RANGE[code]
        value = max(lo, min(hi, points))
        total += value
        if value != points:
            clipped.append(code)
    return total, clipped


def score(
    kind: str, section2_codes: Sequence[str], n_genes: int, contains_coding: bool = True, common_4o: bool = False, user: Sequence[tuple[str, int]] = ()
) -> dict[str, object]:
    """Points of one configuration, in the shape of the spec's reference function (`sections`, `auto`, `user`, `total`, `tier`, `clipped`)."""
    table = LOSS_S2 if kind == "loss" else GAIN_S2
    benign = BENIGN_CODES[kind]
    parts = {"1": 0 if contains_coding else SECTION1_NO_CODING}
    high = [c for c in section2_codes if c not in benign and c != "2H"]
    low = [c for c in section2_codes if c in benign]
    s2 = max((table[c] for c in high), default=0) + min((table[c] for c in low), default=0)
    s2 += table["2H"] if "2H" in section2_codes else 0
    parts["2"] = s2
    parts["3"] = gene_count_points(kind, n_genes)
    parts["4O"] = COMMON_4O if common_4o else 0
    auto = sum(parts.values())
    user_total, clipped = clip_user_evidence(user)
    return {"sections": parts, "auto": auto, "user": user_total, "total": auto + user_total, "tier": tier(auto + user_total), "clipped": clipped}


def points_to(total: int, section4: bool = True) -> dict[str, object]:
    """Points still needed for LP and P, and the single user-evidence codes whose table maximum could supply them (Section 4 codes only when Section 4
    applies)."""
    need = {"LP": max(0, 90 - total), "P": max(0, 99 - total)}
    reach = {k: [c for c, (_, hi) in USER_RANGE.items() if hi >= v > 0 and (section4 or c[0] == "5")] for k, v in need.items()}
    return {"need": need, "reach": reach}


def tier_range(totals: Sequence[int]) -> tuple[int, int, list[str], bool]:
    """(lowest points, highest points, tiers seen in rubric order, stable) over the totals of the evaluated configurations."""
    tiers = sorted({tier(p) for p in totals}, key=TIER_ORDER.index)
    return min(totals), max(totals), tiers, len(tiers) == 1


@dataclass(frozen=True)
class ConfigResult:
    """One evaluated configuration: the nominal call or one breakpoint corner."""

    label: str
    start: int
    end: int
    parts: tuple[GenePart, ...]
    k: int
    codes: tuple[str, ...]
    section2: tuple[str, ...]
    flags: tuple[str, ...]
    scored: dict[str, object]


def _section2_codes(
    kind: str, parts: Sequence[GenePart], genes: GeneTable, snapshot: DosageSnapshot, event: Event, start: int, end: int
) -> tuple[list[str], list[str]]:
    """Automated Section 2 codes and flags for one configuration (see the module docstring for what is not assigned)."""
    codes: list[str] = []
    flags: list[str] = []
    dim = "hi" if kind == "loss" else "ts"
    for part in parts:
        row = snapshot.row(part.symbol)
        score_value = None if row is None else getattr(row, dim)
        if score_value != 3:
            continue
        gene = genes.by_symbol[part.symbol]
        if part.part == "whole":
            codes.append("2A")
        elif kind == "gain":
            flags.append("gain_partial_overlap_unassessed")
        elif part.part == "intragenic":
            flags.append("2E_needs_pvs1")
        elif part.part == "5p":
            codes.append("2C-1" if part.coding_involved else "2C-2")
        else:  # 3p
            if not part.coding_involved:
                utr_only = start > (gene.cds_end or 0) if gene.strand == "+" else end < (gene.cds_start or 0)
                codes.append("2D-1" if utr_only else "2B")
            elif part.exons_hit == 1:
                codes.append("2D-2" if gene.pathogenic_in_last_exon else "2D-3")
            else:
                codes.append("2D-4")
    for region in snapshot.regions_overlapping(event.chrom, start, end):
        contained = start >= region.start and end <= region.end
        region_score = region.hi if kind == "loss" else region.ts
        if region_score == 3:
            codes.append("2A" if start <= region.start and end >= region.end else "2B")
        elif region_score == 40:  # S20 §4.2: score-40 regions count as benign, as in ClassifyCNV
            codes.append("2F" if contained else "2G")
    flags.append("2H_unassessable")  # S20 §4.3: until two independent open predictors exist
    if kind == "gain":
        flags.append("gain_codes_partly_assessed")
    return codes, flags


def evaluate_config(
    kind: str, event: Event, label: str, start: int, end: int, genes: GeneTable, snapshot: DosageSnapshot, common: bool, user: Sequence[tuple[str, int]]
) -> ConfigResult:
    """Score one interval of one event: gene parts, Section 1, Section 2 from the dosage rows, Section 3, 4O and the user's evidence."""
    overlapped = genes.overlapping(event.chrom, start, end)
    parts = tuple(gene_part(g, start, end, event.svtype) for g in overlapped)
    k = sum(1 for p in parts if p.protein_coding)
    section2, flags = _section2_codes(kind, parts, genes, snapshot, event, start, end)
    if k == 0:
        flags.append("section1_elements_unassessed")
    if "2A" in section2:
        flags.append("section4_skipped_established_HI" if kind == "loss" else "section4_skipped_established_TS")
    scored = score(kind, section2, k, contains_coding=k > 0, common_4o=common, user=user)
    table = LOSS_S2 if kind == "loss" else GAIN_S2
    shown2 = sorted((c for c in section2 if c in table and c != "2H"), key=lambda c: (-abs(table[c]), c))
    codes = ["1A" if k > 0 else "1B", *shown2, SECTION3_CODES[gene_count_points(kind, k)], *(["4O"] if common else [])]
    return ConfigResult(label, start, end, parts, k, tuple(codes), tuple(section2), tuple(sorted(set(flags))), scored)


def score_event(
    event: Event, genes: GeneTable, snapshot: DosageSnapshot, *, common: bool = False, user: Sequence[tuple[str, int]] = ()
) -> Optional[dict[str, object]]:
    """The `cnv` block of an event of type DEL or DUP, scored at the nominal call and every breakpoint corner; None for any other type.

    `tier_rubric` is the class only when it is the same at every corner; otherwise it is None, `tier_range` lists the classes seen and `call.status` is
    `withheld`.
    """
    kind = direction(event.svtype)
    if kind is None:
        return None
    results = [evaluate_config(kind, event, label, s, e, genes, snapshot, common, user) for label, s, e in event.corners()]
    nominal = results[0]
    lo, hi, tiers, stable = tier_range([int(r.scored["total"]) for r in results])  # type: ignore[call-overload]
    flags = sorted({f for r in results for f in r.flags})
    skipped4 = any(f.startswith("section4_skipped") for f in nominal.flags)
    return {
        "ruleset": RULESET,
        "table_version": TABLE_VERSION,
        "reconciled_with_2021_correction": False,
        "codes": list(nominal.codes),
        "codes_by_corner": {r.label: [c for c in r.section2 if c != "2H"] for r in results},
        "flags": flags,
        "sections": nominal.scored["sections"],
        "points": {"auto": nominal.scored["auto"], "user": nominal.scored["user"], "total": nominal.scored["total"], "range": [lo, hi]},
        "clipped_user_codes": nominal.scored["clipped"],
        "tier_rubric": tiers[0] if stable else None,
        "tier_range": tiers,
        "tier_stable": stable,
        "tier_nominal": nominal.scored["tier"],
        "call": {"status": "rubric_only", "p_calibrated": None, "statement": RUBRIC_SENTENCE}
        if stable
        else {"status": "withheld", "p_calibrated": None},  # S20 §5: every shown class carries the sentence
        "points_to": points_to(int(nominal.scored["total"]), section4=not skipped4),  # type: ignore[call-overload]
        "corners_evaluated": [r.label for r in results],
        "gene_count": nominal.k,
    }


def corner_whole_genes(event: Event, genes: GeneTable) -> list[str]:
    """Symbols of genes that are wholly inside the event at the nominal call and at every corner (the genes whose copy change does not depend on the
    breakpoints)."""
    sets = []
    for _label, s, e in event.corners():
        sets.append({g.symbol for g in genes.overlapping(event.chrom, s, e) if gene_part(g, s, e, event.svtype).part == "whole"})
    common = set.intersection(*sets) if sets else set()
    return sorted(common)
