"""SB1 sub-step 2c for the current run only: a callable mask from gVCF reference blocks and variant sites, exon states and gene states (tasks SB1-12,
SB1-13, SB1-14).

What is built: the lens of kind GVCF_BLOCKS (test id `RUN`), checked against the SYNTHETIC expected report copied from the SB1 examples. What is not
built: the lenses of
prior tests (sub-step 2b: BED, region thresholds, per-gene tables, coded statements), the limitation text of `not_assessed` genes, `next_evidence`,
calibration and the
`PARALOG_RISK` and `DARK_REGION` flags (SB1 section 2c: reserved until assets are licensed).

Rules, as SB1 section 8 states them (the cut-offs are the spec's own picks, SB1-D3):

* assessed bases are the coding bases of an exon plus `flank_bp` bases on each intron-facing coding edge, clamped at the neighbouring exons; UTR-only
  exons are skipped and flagged
  `NONCODING_EXONS_SKIPPED`;
* a base is callable when depth and GQ both reach 20 (`QcThresholds.callable_dp`, `callable_gq`); missing depth or GQ is unknown; on a contig the
  file covers, a base with no record
  is not callable; on a contig with no record at all it is unknown (`CONTIG_NOT_OBSERVED`);
* combination is conservative: not callable beats unknown beats callable where records overlap;
* exon `FULL` when the callable fraction reaches `min_fraction`, `NONE` when nothing is callable and nothing is unknown, `UNKNOWN` when nothing is
  callable and something is unknown,
  else `PARTIAL`; gene `assessed_adequately` only if every exon is FULL, `not_assessed` if every exon is NONE, `coverage_unknown` if nothing is
  positively callable and something is
  unknown, else `assessed_with_gaps`.

Coordinates stay on the device: `CoverageRunResult.device_only` holds them and is never part of the report dictionary (SB1 section 2c `DeviceOnly`).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Optional

from .abstain import make_abstention
from .intervals import Interval, intersect, length, normalise, subtract
from .models import QcThresholds
from .vcf import ParsedVcf

LIMITATION_TEMPLATES = {
    "LIM_WITH_GAPS": (
        "{gene} ({transcript}): {gaps} of {n} assessed coding exons did not fully meet the depth rule in {test}; a variant in those exons may have been missed."
    ),
    "LIM_ADEQUATE": "{gene} ({transcript}): every assessed coding exon met the depth rule in {test}; variant types outside this analysis were not assessed.",
    "LIM_UNKNOWN": "{gene}: coverage in {test} is unknown, so it cannot be said whether a variant was not seen or not covered.",
}  # the three texts of the SYNTHETIC expected report (SB1 section 2c); the template names come from there too


@dataclass(frozen=True)
class Exon:
    transcript: str
    gene: str
    strand: str
    rank: int
    contig: str
    start: int
    end: int
    cds_start: int
    cds_end: int


class ExonTable:
    """Rows of `transcript gene strand exon_rank contig start end cds_start cds_end` (0-based, end-exclusive), after a SYNTHETIC header line."""

    def __init__(self, exons: list[Exon]) -> None:
        self.exons = exons
        self._by_gene: dict[str, list[Exon]] = {}
        for exon in exons:
            self._by_gene.setdefault(exon.gene, []).append(exon)

    @classmethod
    def from_text(cls, text: str) -> "ExonTable":
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines or "SYNTHETIC" not in lines[0].upper():
            raise ValueError("this release reads synthetic exon tables only: the first line must say SYNTHETIC")
        exons = []
        for line in lines[1:]:
            if line.startswith("#") or line.startswith("transcript\t"):
                continue
            f = line.split("\t")
            exons.append(Exon(f[0], f[1], f[2], int(f[3]), f[4], int(f[5]), int(f[6]), int(f[7]), int(f[8])))
        return cls(exons)

    def genes(self) -> list[str]:
        return list(self._by_gene)

    def exons_of(self, gene: str) -> list[Exon]:
        """Exons of the first transcript listed for the gene, in rank order (one transcript per gene in this release)."""
        rows = self._by_gene.get(gene, [])
        if not rows:
            return []
        first = rows[0].transcript
        return sorted((e for e in rows if e.transcript == first), key=lambda e: e.rank)


def assessed_region(exon: Exon, siblings: Iterable[Exon], flank_bp: int) -> list[Interval]:
    """Coding bases of the exon plus the flank on each intron-facing coding edge, clamped at the other exons of the transcript. Empty for a UTR-only exon."""
    coding = intersect([(exon.start, exon.end)], [(exon.cds_start, exon.cds_end)])
    if not coding:
        return []
    start, end = coding[0]
    parts: list[Interval] = [(start, end)]
    if exon.cds_start < exon.start:  # the exon's own start is a coding edge facing the intron
        parts.append((start - flank_bp, start))
    if exon.cds_end > exon.end:
        parts.append((end, end + flank_bp))
    others = [(e.start, e.end) for e in siblings if e is not exon]
    return subtract(normalise(parts), others)


@dataclass
class CallableMask:
    """Per contig: callable, unknown and the contigs the file observed. Not callable is everything else on an observed contig."""

    callable: dict[str, list[Interval]] = field(default_factory=dict)
    unknown: dict[str, list[Interval]] = field(default_factory=dict)
    observed: set[str] = field(default_factory=set)
    depth_not_min: dict[str, list[Interval]] = field(default_factory=dict)  # blocks whose depth came from DP because the record has no MIN_DP


def mask_from_vcf(parsed: ParsedVcf, th: QcThresholds) -> CallableMask:
    """Build the mask from reference blocks (END or LEN) and variant sites. The first sample column is read (a single-sample file; SB1 section 2c)."""
    good: dict[str, list[Interval]] = {}
    bad: dict[str, list[Interval]] = {}
    unknown: dict[str, list[Interval]] = {}
    mask = CallableMask()
    for record in parsed.records:
        if record.malformed or not record.calls:
            continue
        call = record.calls[0]
        start = record.pos - 1
        if record.is_ref_block:
            end = record.end if record.end is not None else (start + call.block_len if call.block_len else start + 1)
        else:
            end = start + len(record.ref)
        if end <= start:
            continue
        mask.observed.add(record.chrom)
        use_dp = call.min_dp if (record.is_ref_block and call.min_dp is not None) else call.dp
        if record.is_ref_block and not call.min_dp_key:
            mask.depth_not_min.setdefault(record.chrom, []).append((start, end))
        if use_dp is None or call.gq is None:
            unknown.setdefault(record.chrom, []).append((start, end))
        elif use_dp >= th.callable_dp and call.gq >= th.callable_gq:
            good.setdefault(record.chrom, []).append((start, end))
        else:
            bad.setdefault(record.chrom, []).append((start, end))
    for contig in mask.observed:
        unknown_here = subtract(unknown.get(contig, []), bad.get(contig, []))
        mask.unknown[contig] = unknown_here
        mask.callable[contig] = subtract(subtract(good.get(contig, []), bad.get(contig, [])), unknown_here)
    mask.depth_not_min = {contig: normalise(items) for contig, items in mask.depth_not_min.items()}
    return mask


@dataclass
class CoverageRunResult:
    """The lenses for test `RUN` and what goes with them. `device_only` holds coordinates and is never serialised into a report."""

    verdict: str
    lenses: list[dict[str, Any]]
    limitations: list[dict[str, Any]]
    abstentions: list[dict[str, Any]]
    device_only: dict[str, Any]
    params: dict[str, Any]


def _fraction(part: int, whole: int) -> float:
    return round(part / whole, 4)


def _exon_state(callable_len: int, unknown_len: int, total: int, min_fraction: float) -> str:
    if total and callable_len / total >= min_fraction:
        return "FULL"
    if callable_len == 0:
        return "UNKNOWN" if unknown_len else "NONE"
    return "PARTIAL"


def gene_state(states: list[str], callable_total: int, unknown_total: int) -> str:
    if states and all(s == "FULL" for s in states):
        return "assessed_adequately"
    if states and all(s == "NONE" for s in states):
        return "not_assessed"
    if callable_total == 0 and unknown_total > 0:
        return "coverage_unknown"
    return "assessed_with_gaps"


_gene_state = gene_state  # the old private name, kept for one release


def coverage_for_run(parsed: ParsedVcf, table: ExonTable, genes: list[str], *, th: Optional[QcThresholds] = None, test_id: str = "RUN") -> CoverageRunResult:
    """The coverage lens of the current run for each candidate gene (names as written in the exon table). Unknown gene names are counted, not guessed."""
    th = th or QcThresholds()
    params = {"d_neg": th.callable_dp, "q_neg": th.callable_gq, "flank_bp": th.flank_bp, "min_fraction": th.min_fraction}
    if not parsed.has_ref_blocks:
        record = make_abstention("GVCF_NO_REFERENCE_BLOCKS", test=test_id)
        return CoverageRunResult("abstained", [], [], [record.model_dump(mode="json")], {"regions": []}, params)
    mask = mask_from_vcf(parsed, th)
    resolved = [g for g in genes if table.exons_of(g)]
    unresolved = [g for g in genes if not table.exons_of(g)]
    lenses: list[dict[str, Any]] = []
    limitations: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    for gene in resolved:
        exons = table.exons_of(gene)
        flags: set[str] = set()
        rows: list[dict[str, Any]] = []
        totals = {"assessed": 0, "callable": 0, "unknown": 0}
        for exon in exons:
            region = assessed_region(exon, exons, th.flank_bp)
            if not region:
                flags.add("NONCODING_EXONS_SKIPPED")
                continue
            total = length(region)
            if exon.contig in mask.observed:
                callable_part = intersect(region, mask.callable.get(exon.contig, []))
                unknown_part = intersect(region, mask.unknown.get(exon.contig, []))
                if intersect(region, mask.depth_not_min.get(exon.contig, [])):
                    flags.add("DEPTH_NOT_MIN")
            else:
                callable_part, unknown_part = [], list(region)
                flags.add("CONTIG_NOT_OBSERVED")
            c_len, u_len = length(callable_part), length(unknown_part)
            state = _exon_state(c_len, u_len, total, th.min_fraction)
            totals["assessed"] += total
            totals["callable"] += c_len
            totals["unknown"] += u_len
            rows.append({"rank": exon.rank, "state": state, "callable_fraction": _fraction(c_len, total), "unknown_fraction": _fraction(u_len, total)})
            if state != "FULL":
                start, end = region[0][0], region[-1][1]
                not_callable = subtract(region, callable_part)
                regions.append(
                    {
                        "test_id": test_id,
                        "gene": gene,
                        "exon_rank": exon.rank,
                        "contig": exon.contig,
                        "start": start,
                        "end": end,
                        "state": state,
                        "positions_known": True,
                        "not_callable": [list(item) for item in not_callable],
                    }
                )
        if not rows:
            continue
        state = gene_state([r["state"] for r in rows], totals["callable"], totals["unknown"])
        unknown_gene = state == "coverage_unknown"
        lens = {
            "test_id": test_id,
            "gene": gene,
            "transcript": exons[0].transcript,
            "state": state,
            "assurance": "none" if unknown_gene else "measured_here",
            "callable_fraction": None if unknown_gene else _fraction(totals["callable"], totals["assessed"]),
            "unknown_fraction": _fraction(totals["unknown"], totals["assessed"]),
            "exons": rows,
            "flags": sorted(flags),
            "source_kinds": ["GVCF_BLOCKS"],
        }
        lenses.append(lens)
        gap_ranks = [r["rank"] for r in rows if r["state"] != "FULL"]
        template = (
            "LIM_UNKNOWN" if unknown_gene else "LIM_ADEQUATE" if state == "assessed_adequately" else "LIM_WITH_GAPS" if state == "assessed_with_gaps" else None
        )
        if template:
            payload = {"assurance": lens["assurance"], "d_neg": th.callable_dp, "gap_exon_ranks": gap_ranks, "n_exons": len(rows), "q_neg": th.callable_gq}
            text = LIMITATION_TEMPLATES[template].format(gene=gene, transcript=lens["transcript"], gaps=len(gap_ranks), n=len(rows), test=test_id)
            limitations.append({"gene": gene, "payload": payload, "template": template, "test_id": test_id, "text": text})
    abstentions = []
    if unresolved:
        abstentions.append(make_abstention("GENE_NOT_RESOLVED", quantity=float(len(unresolved)), k=len(unresolved)).model_dump(mode="json"))
    unknown_count = sum(1 for lens in lenses if lens["state"] == "coverage_unknown")
    if unknown_count:
        abstentions.append(make_abstention("COVERAGE_UNKNOWN", quantity=float(unknown_count), k=unknown_count, test=test_id).model_dump(mode="json"))
    verdict = "abstained" if not lenses else "partial" if (unresolved or unknown_count) else "complete"
    return CoverageRunResult(verdict, lenses, limitations, abstentions, {"regions": regions}, params)


__all__ = ["CallableMask", "CoverageRunResult", "Exon", "ExonTable", "assessed_region", "coverage_for_run", "mask_from_vcf"]
