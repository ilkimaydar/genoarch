"""SB1-01, the S02 amendments (SB1 section 10 and conflict SB1-C5), as wrappers over the IMP22 run, because this package never edits another package.

The four amendments of the task and where each stands:

1. `declared.pipeline`: built in IMP22 (`run_s02(..., pipeline_declared=...)`); nothing to add.
2. `permits.denovo = "limited"`: built in IMP22 (`permits_for`, type `Permit` includes "limited"); `denovo_mapping` below writes the three-to-three table that
   IFC01-X_SB1 found missing (SB1 `ok | limited | not_assessed` against S02 `true | false | "n/a"`; the table is this package's reading, UNVERIFIED).
3. `S02Report.upstream`: IMP22 stores the closed fingerprint as `S02Report.pipeline`; `amend_report` returns the report dictionary with that block under the
   spec's name `upstream` (the original report object is untouched).
4. `VariantSet.callable`: `CallableHandle` keeps the callable mask beside a `VariantSet`, memory only, refusing pickling and JSON like the set itself.

Decision D167 (SB1-D2, default `scoped_cap`): a missing or weak pipeline record never blocks; it caps the tier at B and limits de novo. Label on every
output: `DEFAULT_ASSUMED:D167`. Another value (`settings.missing_pipeline`) changes the output: `block` abstains instead (the option the spec names and rejects
as the default), `ignore` leaves the report as IMP22 made it.

The exon-table pin becomes a `resources` row (SB1-C5, SB1-C13): `exon_pin_resource_row`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_variants import QcThresholds, S02Report, VariantSet, make_abstention
from genoarch_variants.coverage import CallableMask, mask_from_vcf
from genoarch_variants.intervals import intersect, length
from genoarch_variants.vcf import ParsedVcf

from .assumptions import DEFAULTS, Assumptions, label
from .exon_pin import PinnedExonTable

AMEND_LABEL = label("D167")
# IFC01-X_SB1: SB1 `denovo_permit` against S02 `permits.denovo`. Neither spec writes the table; this one is a reading (UNVERIFIED): a fingerprint can lower a
# permit, never raise it, and an unassessed read support leaves the permit as S02 made it but adds an unassessable QC row (SB1 section 2a).
DENOVO_MAPPING: dict[str, str] = {
    "ok": "S02's own value stands",
    "limited": "limited, only where S02's own value is true",
    "not_assessed": "S02's own value stands; an unassessable QC row is added and the tier is capped at B",
}
READ_SUPPORT_ROW = "denovo_read_support"  # the metric name is this package's (UNVERIFIED); SB1 section 2a says only "an `unassessable` QC row"


def denovo_mapping() -> dict[str, str]:
    """The three-to-three table, as text, for the README and the report."""
    return dict(DENOVO_MAPPING)


def apply_denovo(s02_value: Any, fingerprint_permit: str) -> Any:
    """The value of `permits.denovo` after the fingerprint's permit (`ok`, `limited` or `not_assessed`) is weighed in. It never raises a permit."""
    if fingerprint_permit == "limited" and s02_value is True:
        return "limited"
    return s02_value


def amend_report(report: S02Report, *, settings: Assumptions = DEFAULTS) -> dict[str, Any]:
    """The report dictionary with the SB1-01 amendments applied. A report that abstained is returned as it is (renamed block only).

    `settings.missing_pipeline`: `scoped_cap` (default, D167) caps the tier at B when the fingerprint is `absent` (IMP22 already does) and when the de novo
    read support cannot be assessed while de novo is permitted; `block` turns an absent fingerprint into an abstention; `ignore` applies no cap of its own.
    """
    data: dict[str, Any] = report.model_dump(mode="json")
    upstream = data.pop("pipeline", None)
    data["upstream"] = upstream
    data["amendments"] = {"label": AMEND_LABEL, "denovo_mapping": denovo_mapping(), "missing_pipeline": settings.missing_pipeline}
    if report.verdict != "pass" or upstream is None:
        return data
    consequences = upstream.get("consequences", {})
    fingerprint_permit = consequences.get("denovo_permit", "not_assessed")
    permits = dict(data.get("permits", {}))
    if "denovo" in permits:
        permits["denovo"] = apply_denovo(permits["denovo"], fingerprint_permit)
    data["permits"] = permits
    if settings.missing_pipeline == "block" and upstream.get("state") == "absent":
        data["verdict"], data["qc_tier"], data["permits"] = "abstained", None, {}
        data["abstentions"] = [*data["abstentions"], make_abstention("PIPELINE_UNDECLARED").model_dump(mode="json")]
        return data
    if settings.missing_pipeline == "scoped_cap":
        needs_row = fingerprint_permit == "not_assessed" and report.permits.get("denovo") is True
        if needs_row:
            row = {
                "gated": True,
                "metric": READ_SUPPORT_ROW,
                "n_ref": None,
                "p": None,
                "sample": None,
                "state": "unassessable",
                "stratum": None,
                "value": None,
                "why": "fewer reference calls than the minimum, so read support is unknown",
            }
            data["qc"] = [*data["qc"], row]
        if (needs_row or upstream.get("state") == "absent") and data.get("qc_tier") == "A":
            data["qc_tier"] = "B"
    return data


def exon_pin_resource_row(pinned: PinnedExonTable, at: str) -> dict[str, Any]:
    """The exon-table pin as a `resources` row of the report (SB1-C5): name, version, released (unknown for a fixture), sha256 and the run time."""
    return {"name": pinned.resource, "released": None, "retrieved_utc": at, "sha256": pinned.sha256, "version": pinned.release}


@dataclass
class CallableHandle:
    """A `VariantSet` with the callable mask of the same file beside it (SB1-01 `VariantSet.callable`). Memory only: it cannot be pickled or serialised."""

    variant_set: Optional[VariantSet]
    mask: Optional[CallableMask]
    has_reference_blocks: bool

    def __repr__(self) -> str:
        return f"CallableHandle(variants={len(self.variant_set.variants) if self.variant_set else 0}, mask={'yes' if self.mask else 'no'})"

    def __reduce__(self) -> Any:
        raise TypeError("a CallableHandle stays in memory and cannot be pickled (S02 section 2)")

    def __getstate__(self) -> Any:
        raise TypeError("a CallableHandle stays in memory and cannot be serialised (S02 section 2)")

    def to_json(self) -> str:
        raise TypeError("a CallableHandle is never serialised (S02 section 2)")

    def query(self, contig: str, start: int, end: int) -> Mapping[str, int]:
        """Bases of `[start, end)` that are callable and bases that are unknown. With no reference blocks both are zero and `known` is False."""
        if self.mask is None or contig not in self.mask.observed:
            return {"callable": 0, "known": 0, "total": max(end - start, 0), "unknown": max(end - start, 0)}
        region = [(start, end)]
        return {
            "callable": length(intersect(region, self.mask.callable.get(contig, []))),
            "known": 1,
            "total": max(end - start, 0),
            "unknown": length(intersect(region, self.mask.unknown.get(contig, []))),
        }


def attach_callable(variant_set: Optional[VariantSet], parsed: ParsedVcf, *, thresholds: Optional[QcThresholds] = None) -> CallableHandle:
    """Build the callable mask of the file (IMP22's mask) and keep it beside the set. A plain VCF has no reference blocks and gets no mask."""
    th = thresholds or QcThresholds()
    if not parsed.has_ref_blocks:
        return CallableHandle(variant_set, None, False)
    return CallableHandle(variant_set, mask_from_vcf(parsed, th), True)


__all__ = [
    "AMEND_LABEL",
    "DENOVO_MAPPING",
    "READ_SUPPORT_ROW",
    "CallableHandle",
    "amend_report",
    "apply_denovo",
    "attach_callable",
    "denovo_mapping",
    "exon_pin_resource_row",
]
