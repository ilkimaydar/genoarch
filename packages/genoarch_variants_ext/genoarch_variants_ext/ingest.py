"""SB1 sub-step 2b, task SB1-09: parsers for the seven kinds of coverage evidence, build tags, drop counters and the shareable summary.

Every source becomes a build-tagged map in 0-based half-open coordinates with an assurance class (SB1 section 4, 2b): `measured_here`, `attested`
(someone else's file) or `design_only`. The summary of a source (`sb1-coverage-ingest/1.0`) holds counts and flags only; the intervals stay in the
`SeenMap`, which is a device-side object and is never serialised. A line that cannot be read is counted and dropped, never repaired.

Defaults built here (label `DEFAULT_ASSUMED` with the decision id; the choice sits in `Assumptions`):

* D172 (SB1-D7), prior-report input: coded entry only. A report given as a PDF or an image is refused with a fixed code.
* D173 (SB1-D8), capture-design BEDs: user supplied. A vendor-registry design file is refused until a licence read.
* D169 (SB1-D4), exon tables: GRCh38 only at R1. A source on another build is used at gene level and raises COVERAGE_BUILD_UNSUPPORTED.

What is not decided by this module: how sources combine into exon or gene states (SB1-13; IMP22 built the current-run part), and the lab-claim judgement
(`lens.py`, SB1-10).
"""

from __future__ import annotations

import re
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Optional

from genoarch_variants import QcThresholds, make_abstention, parse_vcf
from genoarch_variants.coverage import mask_from_vcf
from genoarch_variants.intervals import Interval, intersect, normalise

from ._common import IngestError, norm_contig, normalise_build_label, require_marker
from .assumptions import DEFAULTS, SYNTHETIC_NOTICE, Assumptions

SCHEMA = "sb1-coverage-ingest/1.0"
KINDS = ("TARGET_DESIGN_BED", "REGION_THRESHOLDS", "REGION_MEAN", "PER_BASE", "PER_GENE_TABLE", "REPORT_STATEMENT", "GVCF_BLOCKS")
GENE_LEVEL_KINDS = ("PER_GENE_TABLE", "REPORT_STATEMENT")
ASSURANCE = ("measured_here", "attested", "design_only")
# the closed flag list of SB1_examples/schemas/sb1_coverage_ingest.schema.json
FLAGS = (
    "MEAN_ONLY_INSUFFICIENT",
    "DEPTH_NOT_MIN",
    "LEN_END_DISAGREE",
    "NO_REFERENCE_BLOCKS",
    "SOURCES_DISAGREE",
    "LAB_THRESHOLD_BELOW_RULE",
    "LAB_THRESHOLD_UNSTATED",
    "DESIGN_GAP_EXONS",
    "DESIGN_IGNORED_FOR_GENOME",
    "ATTESTED_ONLY",
    "REGION_COORD_MISMATCH",
    "THRESHOLD_DEPTH_NOT_PRESENT",
    "CONTIG_NOT_OBSERVED",
    "NONCODING_EXONS_SKIPPED",
    "UNLOCALISED_PARTIAL_REGIONS",
    "PARALOG_RISK",
    "DARK_REGION",
)
CLAIM_STATUS = ("adequate", "gaps", "not_covered")  # coded statement words of the SYNTHETIC example (SB1 section 2b)
_DEPTH_COLUMN = re.compile(r"^(\d+)X$")


@dataclass(frozen=True)
class AttestedClaim:
    """What a lab table or a coded statement says about one gene: a covered fraction (or None), the depth it was measured at (or None) and a status."""

    fraction: Optional[float]
    threshold: Optional[int]
    status: str


@dataclass
class SeenMap:
    """Build-tagged evidence about which bases were seen deeply enough. Coordinates stay on the device and are never part of a summary."""

    kind: str
    assurance: str
    test_id: str
    build: str
    d_neg: Optional[int] = None
    yes: dict[str, list[Interval]] = field(default_factory=dict)
    no: dict[str, list[Interval]] = field(default_factory=dict)
    unknown: dict[str, list[Interval]] = field(default_factory=dict)
    design: dict[str, list[Interval]] = field(default_factory=dict)
    observed: set[str] = field(default_factory=set)
    named_counts: dict[str, tuple[str, int, int, int]] = field(default_factory=dict)  # exon id -> (contig, start, end, bases that met the depth)
    gene_attested: dict[str, AttestedClaim] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    kept_lines: int = 0
    dropped_lines: int = 0
    drop_reasons: dict[str, int] = field(default_factory=dict)  # counts by class; the dropped text is not kept
    gap_default: str = "unknown"  # "not_callable" on an observed contig for gVCF blocks, else "unknown"

    def add(self, which: str, contig: str, start: int, end: int) -> None:
        getattr(self, which).setdefault(norm_contig(contig), []).append((start, end))

    def drop(self, reason: str) -> None:
        self.dropped_lines += 1
        self.drop_reasons[reason] = self.drop_reasons.get(reason, 0) + 1

    def freeze(self) -> "SeenMap":
        for which in ("yes", "no", "unknown", "design"):
            store = getattr(self, which)
            for contig in list(store):
                store[contig] = normalise(store[contig])
        return self

    def within(self, which: str, contig: str, lo: int, hi: int) -> list[Interval]:
        """The stored intervals of `which` inside `[lo, hi)` on a contig, clipped to it."""
        items = getattr(self, which).get(norm_contig(contig), [])
        starts = [s for s, _ in items]
        first = max(bisect_left(starts, lo) - 1, 0)
        return intersect(items[first:], [(lo, hi)])

    def summary(self) -> dict[str, Any]:
        """The shareable `CoverageSource` (SB1 section 2b): counts, class words and flags; no coordinate, name or file text."""
        return {
            "assurance": self.assurance,
            "build": self.build,
            "d_neg": self.d_neg,
            "dropped_lines": self.dropped_lines,
            "flags": sorted(self.flags),
            "genes_with_attested_state": len(self.gene_attested) if self.kind in GENE_LEVEL_KINDS else 0,
            "kept_lines": self.kept_lines,
            "kind": self.kind,
            "schema": SCHEMA,
            "synthetic": True,
            "test_id": self.test_id,
        }


def _fields(line: str) -> list[str]:
    return line.rstrip("\r\n").split("\t") if "\t" in line else line.split()


def _int(text: str) -> Optional[int]:
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def _is_note(line: str) -> bool:
    return not line.strip() or line.startswith("#") or line.startswith("SYNTHETIC") or line.startswith(("track", "browser"))


def parse_target_design_bed(text: str, *, test_id: str, build: str, source: str = "user_supplied", settings: Assumptions = DEFAULTS) -> SeenMap:
    """A capture design: where a test could have looked, never proof that it looked well (assurance `design_only`).

    D173 (SB1-D8): `source` must be `user_supplied` under the default; a vendor-registry file needs a licence read first.
    """
    require_marker(text)
    if source != settings.design_bed_source:
        raise IngestError("DESIGN_BED_SOURCE_NOT_ALLOWED", "capture designs are user supplied at R1; a vendor registry only after a licence read")
    seen = SeenMap("TARGET_DESIGN_BED", "design_only", test_id, normalise_build_label(build))
    for line in text.splitlines():
        if _is_note(line):
            continue
        f = _fields(line)
        start, end = (_int(f[1]), _int(f[2])) if len(f) >= 3 else (None, None)
        if start is None or end is None or start < 0 or end <= start:
            seen.drop("BAD_INTERVAL")
            continue
        seen.add("design", f[0], start, end)
        seen.kept_lines += 1
    return seen.freeze()


def parse_region_thresholds(text: str, *, test_id: str, build: str, d_neg: int = 20, assurance: str = "attested") -> SeenMap:
    """A depth-thresholds table (header `#chrom start end region <N>X ...`: bases per region that reach each depth).

    The exact layout of the tool's header is UNVERIFIED (SB1 section 3), so a header row is required and rows before it are dropped. A row named
    `transcript|rank` is one of our pinned exon intervals: its count is kept to cap that exon and its coordinates are checked later, not trusted. An unnamed row
    that is entirely deep or entirely shallow becomes an interval; any other unnamed row cannot be placed and is flagged UNLOCALISED_PARTIAL_REGIONS.
    """
    require_marker(text)
    seen = SeenMap("REGION_THRESHOLDS", assurance, test_id, normalise_build_label(build), d_neg)
    columns: Optional[dict[int, int]] = None
    for line in text.splitlines():
        if not line.strip() or line.startswith("##") or line.startswith("SYNTHETIC"):
            continue
        if line.startswith("#"):
            found = {int(m.group(1)): i for i, cell in enumerate(_fields(line.lstrip("#"))) if (m := _DEPTH_COLUMN.match(cell))}
            if found:
                columns = found
            continue
        f = _fields(line)
        if columns is None or len(f) < 5:
            seen.drop("NO_HEADER_OR_SHORT_ROW")
            continue
        if d_neg not in columns:
            seen.flags.add("THRESHOLD_DEPTH_NOT_PRESENT")
            seen.drop("DEPTH_COLUMN_MISSING")
            continue
        start, end = _int(f[1]), _int(f[2])
        count = _int(f[columns[d_neg]]) if columns[d_neg] < len(f) else None
        if start is None or end is None or end <= start or count is None or not 0 <= count <= end - start:
            seen.drop("BAD_VALUE")
            continue
        seen.kept_lines += 1
        if "|" in f[3]:
            seen.named_counts[f[3]] = (norm_contig(f[0]), start, end, count)
        elif count == end - start:
            seen.add("yes", f[0], start, end)
        elif count == 0:
            seen.add("no", f[0], start, end)
        else:
            seen.flags.add("UNLOCALISED_PARTIAL_REGIONS")
    return seen.freeze()


def parse_region_mean(text: str, *, test_id: str, build: str, assurance: str = "attested") -> SeenMap:
    """Mean depth per region. A mean cannot show that every base was deep enough, so only a mean of zero informs (SB1 section 4, 2b)."""
    require_marker(text)
    seen = SeenMap("REGION_MEAN", assurance, test_id, normalise_build_label(build))
    seen.flags.add("MEAN_ONLY_INSUFFICIENT")
    for line in text.splitlines():
        if _is_note(line):
            continue
        f = _fields(line)
        start, end = (_int(f[1]), _int(f[2])) if len(f) >= 5 else (None, None)
        try:
            mean = float(f[4]) if len(f) >= 5 else None
        except ValueError:
            mean = None
        if start is None or end is None or end <= start or mean is None or mean < 0:
            seen.drop("BAD_VALUE")
            continue
        seen.kept_lines += 1
        seen.add("no" if mean == 0 else "unknown", f[0], start, end)
    return seen.freeze()


def parse_per_base(text: str, *, test_id: str, build: str, d_neg: int = 20, assurance: str = "measured_here") -> SeenMap:
    """Run-length per-base depth, `chrom start end depth`. A position the file does not list stays unknown (the user may have restricted the run)."""
    require_marker(text)
    seen = SeenMap("PER_BASE", assurance, test_id, normalise_build_label(build), d_neg)
    for line in text.splitlines():
        if _is_note(line):
            continue
        f = _fields(line)
        start, end, depth = (_int(f[1]), _int(f[2]), _int(f[3])) if len(f) >= 4 else (None, None, None)
        if start is None or end is None or depth is None or end <= start or depth < 0:
            seen.drop("BAD_VALUE")
            continue
        seen.kept_lines += 1
        seen.add("yes" if depth >= d_neg else "no", f[0], start, end)
    return seen.freeze()


def parse_per_gene_table(text: str, *, test_id: str) -> SeenMap:
    """A lab's gene table with columns `gene`, `fraction` (0 to 1) and `threshold` (a depth, or `.`). Attested, gene level only, build UNKNOWN."""
    require_marker(text)
    seen = SeenMap("PER_GENE_TABLE", "attested", test_id, "UNKNOWN")
    header: Optional[dict[str, int]] = None
    for line in text.splitlines():
        if not line.strip() or line.startswith("##") or line.startswith("SYNTHETIC"):
            continue
        f = _fields(line.lstrip("#"))
        if header is None:
            if {"gene", "fraction", "threshold"} <= set(f):
                header = {name: i for i, name in enumerate(f)}
            continue
        try:
            fraction = float(f[header["fraction"]])
            gene = f[header["gene"]]
        except (ValueError, IndexError):
            seen.drop("BAD_VALUE")
            continue
        threshold = _int(f[header["threshold"]]) if header["threshold"] < len(f) else None
        if not 0.0 <= fraction <= 1.0:
            seen.drop("FRACTION_OUT_OF_RANGE")
            continue
        status = "adequate" if fraction == 1.0 else "not_covered" if fraction == 0.0 else "gaps"
        seen.gene_attested[gene] = AttestedClaim(fraction, threshold, status)
        seen.kept_lines += 1
    return seen.freeze()


def parse_report_statements(payload: Mapping[str, Any], *, test_id: str) -> SeenMap:
    """Coded statements of a prior report: rows of `gene`, `status` and `stated_min_depth` (D172: coded entry only; no PDF or image is read).

    `payload` is `{"synthetic_notice": ..., "rows": [...]}`.
    """
    if payload.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise IngestError("NOT_MARKED_SYNTHETIC", "this release reads coded statements that carry the synthetic notice")
    seen = SeenMap("REPORT_STATEMENT", "attested", test_id, "UNKNOWN")
    for row in payload.get("rows", []):
        depth = row.get("stated_min_depth") if isinstance(row, Mapping) else None
        if (
            not isinstance(row, Mapping)
            or set(row) != {"gene", "status", "stated_min_depth"}
            or row["status"] not in CLAIM_STATUS
            or not isinstance(row["gene"], str)
            or not (depth is None or (isinstance(depth, int) and not isinstance(depth, bool) and depth > 0))
        ):
            seen.drop("BAD_STATEMENT")
            continue
        seen.gene_attested[row["gene"]] = AttestedClaim(None, depth, row["status"])
        seen.kept_lines += 1
    return seen.freeze()


def parse_gvcf_blocks(text: str, *, test_id: str, build: str, thresholds: Optional[QcThresholds] = None) -> tuple[SeenMap, list[dict[str, Any]]]:
    """Reference blocks and variant sites of the current run (assurance `measured_here`). Returns the map and any abstention records.

    A plain VCF is no coverage evidence: the map is empty, flagged NO_REFERENCE_BLOCKS, and GVCF_NO_REFERENCE_BLOCKS is raised (SB1 section 5).
    LEN_END_DISAGREE marks a block whose END and LEN give different ends (SB1 section 3: POS 4370 with LEN 14 ends at 4383).
    """
    require_marker(text)
    th = thresholds or QcThresholds()
    parsed = parse_vcf(text, require_synthetic_marker=False)
    seen = SeenMap("GVCF_BLOCKS", "measured_here", test_id, normalise_build_label(build), th.callable_dp, gap_default="not_callable")
    if not parsed.has_ref_blocks:
        seen.flags.add("NO_REFERENCE_BLOCKS")
        seen.dropped_lines = sum(1 for r in parsed.records)
        return seen.freeze(), [make_abstention("GVCF_NO_REFERENCE_BLOCKS", test=test_id).model_dump(mode="json")]
    mask = mask_from_vcf(parsed, th)
    for record in parsed.records:
        if record.malformed or not record.calls:
            seen.drop("MALFORMED_RECORD")
            continue
        seen.kept_lines += 1
        length = record.calls[0].block_len
        if record.end is not None and length is not None and record.end != record.pos + length - 1:
            seen.flags.add("LEN_END_DISAGREE")
    seen.observed = {norm_contig(c) for c in mask.observed}
    for contig in mask.observed:
        seen.yes[norm_contig(contig)] = list(mask.callable.get(contig, []))
        seen.unknown[norm_contig(contig)] = list(mask.unknown.get(contig, []))
    if any(mask.depth_not_min.values()):
        seen.flags.add("DEPTH_NOT_MIN")
    return seen.freeze(), []


def refuse_prior_report_file(file_kind: str, settings: Assumptions = DEFAULTS) -> dict[str, Any]:
    """D172 (SB1-D7): a prior report arrives as coded rows. A PDF or an image is refused by a fixed code; nothing is parsed or stored."""
    if file_kind not in ("PDF", "IMAGE"):
        raise ValueError("file_kind is PDF or IMAGE")
    code = "CODED_ENTRY_ONLY" if settings.prior_report_input == "coded_entry_only" else "PRIOR_REPORT_PARSER_NOT_BUILT"
    return {"accepted": False, "code": code, "file_kind": file_kind}


def build_gate(sources: Sequence[SeenMap], settings: Assumptions = DEFAULTS) -> list[dict[str, Any]]:
    """D169 (SB1-D4): a positional source on a build with no pinned exon table is used at gene level only; COVERAGE_BUILD_UNSUPPORTED names its test.

    Gene-level kinds carry the build UNKNOWN and are never gated. Evidence is never lifted between builds (SB1 section 4, 2b).
    """
    out: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for src in sources:
        if src.kind in GENE_LEVEL_KINDS or src.build in settings.exon_table_builds or (src.test_id, src.build) in seen_pairs:
            continue
        seen_pairs.add((src.test_id, src.build))
        out.append(make_abstention("COVERAGE_BUILD_UNSUPPORTED", test=src.test_id, build=src.build).model_dump(mode="json"))
    return out


def ingest(kind: str, payload: Any, *, test_id: str, build: str = "UNKNOWN", d_neg: int = 20, **options: Any) -> tuple[SeenMap, list[dict[str, Any]]]:
    """One entry point for the seven kinds. `build` is the ledger's genome build for positional kinds; gene-level kinds ignore it (they have no coordinates).

    Returns the map and any abstention records raised while reading it.
    """
    if kind not in KINDS:
        raise IngestError("UNKNOWN_KIND", "the kind is not one of the seven")
    if kind == "TARGET_DESIGN_BED":
        return parse_target_design_bed(payload, test_id=test_id, build=build, **options), []
    if kind == "REGION_THRESHOLDS":
        return parse_region_thresholds(payload, test_id=test_id, build=build, d_neg=d_neg, **options), []
    if kind == "REGION_MEAN":
        return parse_region_mean(payload, test_id=test_id, build=build, **options), []
    if kind == "PER_BASE":
        return parse_per_base(payload, test_id=test_id, build=build, d_neg=d_neg, **options), []
    if kind == "PER_GENE_TABLE":
        return parse_per_gene_table(payload, test_id=test_id), []
    if kind == "REPORT_STATEMENT":
        return parse_report_statements(payload, test_id=test_id), []
    return parse_gvcf_blocks(payload, test_id=test_id, build=build, **options)


__all__ = [
    "ASSURANCE",
    "CLAIM_STATUS",
    "FLAGS",
    "GENE_LEVEL_KINDS",
    "KINDS",
    "SCHEMA",
    "AttestedClaim",
    "SeenMap",
    "build_gate",
    "ingest",
    "parse_gvcf_blocks",
    "parse_per_base",
    "parse_per_gene_table",
    "parse_region_mean",
    "parse_region_thresholds",
    "parse_report_statements",
    "parse_target_design_bed",
    "refuse_prior_report_file",
]
