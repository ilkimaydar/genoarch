"""SB2-03: the pinned MANE sequence and exon asset, with a size report and a shift-window test (LICENCE-flagged; DEFAULT_ASSUMED, class U fails closed).

Built from SB2 sections 3, 4 (3b step 5), 7 and 10. The terms of the MANE set and of RefSeq sequences are UNVERIFIED (SB2 section 3), so under the default
no real asset is
read: the loader accepts a SYNTHETIC asset only, and a non-synthetic one is refused until a person records a terms decision. Even then the R12 `Reference`
reads
complete SYNTHETIC contigs only; a real, windowed asset needs the proposed change in docs/impl/IMP61/PATCH_NOTES.md.

Two checks the spec asks for (SB2 section 7, task SB2-03):

* size: how many bases and transcripts the asset holds, and whether that fits a budget. The spec gives no budget (real size UNVERIFIED), so `fits` is None
unless the
  caller names one.
* shift window: the asset must hold each pinned transcript's whole genomic span, or the shift of an indel is wrong (the synthetic contigs cannot show this;
the
  helper `shift_changes_with_window` does, on a sequence cut short). A contig entry may carry `window_start` (default 1): the sequence then covers
  window_start to
  window_start + length - 1 of a longer contig whose full `length` is declared.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_annotate.hgvs3b import Reference, normalise

from .decisions import AssetTermsPolicy

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
PROBLEMS = (
    "ASSET_CONTIG_MISSING",
    "ASSET_PINNED_TRANSCRIPT_MISSING",
    "ASSET_SPAN_NOT_COVERED",
    "ASSET_WINDOW_INVALID",
)  # names are this package's own (UNVERIFIED)


class AssetRefused(Exception):
    """The asset was not loaded. `code` is one of ASSET_TERMS_NOT_RECORDED, ASSET_REAL_NOT_SUPPORTED, ASSET_NOT_COMPLETE or a problem code."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code + (": " + detail if detail else ""))
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class SpanRow:
    transcript: str
    contig: str
    span: Tuple[int, int]
    held: Tuple[int, int]
    covered: bool
    slack_left: int
    slack_right: int


@dataclass(frozen=True)
class AssetReport:
    ok: bool
    problems: Tuple[Tuple[str, str], ...]
    rows: Tuple[SpanRow, ...]
    bases_held: int
    transcripts: int
    exons: int
    budget_bases: Optional[int]
    fits: Optional[bool]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "problems": [{"code": code, "detail": detail} for code, detail in self.problems],
            "spans": [
                {
                    "transcript": r.transcript,
                    "contig": r.contig,
                    "span": list(r.span),
                    "held": list(r.held),
                    "covered": r.covered,
                    "slack_left": r.slack_left,
                    "slack_right": r.slack_right,
                }
                for r in self.rows
            ],
            "size": {"bases_held": self.bases_held, "transcripts": self.transcripts, "exons": self.exons, "budget_bases": self.budget_bases, "fits": self.fits},
        }


def _held(contig: Mapping[str, Any]) -> Tuple[int, int]:
    start = int(contig.get("window_start", 1))
    return start, start + len(str(contig["sequence"])) - 1


def check_asset(data: Mapping[str, Any], *, margin: int = 0, budget_bases: Optional[int] = None) -> AssetReport:
    """Size and shift-window report for an asset in the R12 reference shape. `margin` is the number of bases beyond the span that must also be held
    (default 0:
    the transcript's whole genomic span, SB2 section 7)."""
    if isinstance(margin, bool) or not isinstance(margin, int) or margin < 0:
        raise ValueError("margin must be a non-negative integer")
    problems: List[Tuple[str, str]] = []
    contigs = {c["accession"]: c for c in data.get("contigs", [])}
    windows: Dict[str, Tuple[int, int]] = {}
    for accession, contig in contigs.items():
        window = _held(contig)
        if window[0] < 1 or window[1] > int(contig["length"]):
            problems.append(("ASSET_WINDOW_INVALID", accession))
        windows[accession] = window
    transcripts = {t["accession"]: t for t in data.get("transcripts", [])}
    for accession in sorted(data.get("pinned_set", [])):
        if accession not in transcripts:
            problems.append(("ASSET_PINNED_TRANSCRIPT_MISSING", accession))
    rows: List[SpanRow] = []
    exons = 0
    for accession in sorted(transcripts):
        t = transcripts[accession]
        exons += len(t["exons"])
        if t["contig"] not in contigs:
            problems.append(("ASSET_CONTIG_MISSING", accession))
            continue
        span = (min(a for a, _ in t["exons"]), max(b for _, b in t["exons"]))
        held = windows[t["contig"]]
        covered = held[0] <= span[0] - margin and span[1] + margin <= held[1]
        if not covered and accession in data.get("pinned_set", []):
            problems.append(("ASSET_SPAN_NOT_COVERED", accession))
        rows.append(SpanRow(accession, t["contig"], span, held, covered, span[0] - held[0], held[1] - span[1]))
    bases = sum(len(str(c["sequence"])) for c in contigs.values())
    fits = None if budget_bases is None else bases <= budget_bases
    return AssetReport(not problems, tuple(sorted(problems)), tuple(rows), bases, len(transcripts), exons, budget_bases, fits)


def load_reference(
    data: Mapping[str, Any], *, terms: Optional[AssetTermsPolicy] = None, margin: int = 0, budget_bases: Optional[int] = None
) -> Tuple[Reference, AssetReport]:
    """Check and load an asset. Refusals, in order: terms not recorded (a non-SYNTHETIC asset under class U), a failed check, a real asset that the R12
    reader cannot take."""
    terms = terms or AssetTermsPolicy()
    synthetic = data.get("synthetic") is True
    if not synthetic and not terms.terms_decision_recorded:
        raise AssetRefused("ASSET_TERMS_NOT_RECORDED", "class %s: the terms of MANE and RefSeq are UNVERIFIED and no decision is "
            "recorded" % terms.licence_class)
    report = check_asset(data, margin=margin, budget_bases=budget_bases)
    if not report.ok:
        code, detail = report.problems[0]
        raise AssetRefused(code, detail)
    if report.fits is False:
        raise AssetRefused("ASSET_OVER_BUDGET", "%d bases against a budget of %d" % (report.bases_held, report.budget_bases or 0))
    if not synthetic:
        raise AssetRefused("ASSET_REAL_NOT_SUPPORTED", "the R12 Reference reads SYNTHETIC assets only; see PATCH_NOTES.md")
    if any(len(str(c["sequence"])) != int(c["length"]) for c in data["contigs"]):
        raise AssetRefused("ASSET_NOT_COMPLETE", "the R12 Reference needs complete contigs, not windows")
    return Reference(data), report


def shift_changes_with_window(sequence: str, a: int, b: int, alt: str, hold_start: int, hold_end: int) -> Dict[str, Any]:
    """Show why the span must be held: the left-aligned form of an edit on the whole sequence against the same edit on the part that the asset holds.

    `a`, `b` are 0-based half-open positions of the edit in `sequence`, `alt` the inserted bases. `hold_start` and `hold_end` are 1-based inclusive. The
    windowed result
    is moved back to whole-sequence coordinates. `same` is False when the held part is too short for the shift to finish, which is the wrong-shift case of
    SB2 section 7.
    """
    if not (hold_start - 1 <= a and b <= hold_end):
        raise ValueError("the edit must lie inside the held part")
    full = normalise(sequence, a, b, alt)[0]
    window = sequence[hold_start - 1 : hold_end]
    local = normalise(window, a - (hold_start - 1), b - (hold_start - 1), alt)[0]
    windowed = (local[0] + hold_start - 1, local[1], local[2])
    return {"full": list(full), "windowed": list(windowed), "same": full == windowed}
