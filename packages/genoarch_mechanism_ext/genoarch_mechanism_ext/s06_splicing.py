"""S06 backlog task 7: the splicing module of section 4.5, without any model run (research use only).

What this module does, offline and deterministically:

* MANE recomputation of the junction geometry. Section 4.5 asks that a precomputed splice score be recomputed against MANE Select, because annotation or
  liftover errors touch 8.34% of theoretical SNVs in precomputed files (the figure is the specification's, quoting a preprint). A model rerun is a
  separate model
  task and is not built. Here the variant's distance to the nearest junction of the MANE Select transcript is recomputed from its exon table and
  compared with the
  transcript and the distance the precomputed row was made with; a row that differs is `unusable` until a rerun, never silently used.
* A SpliceVault lookup (section 4.5) in a local table: the most common mis-splicing events of a site. The table's shape was not read from the source and its
  licence is UNVERIFIED, so it is a SYNTHETIC fixture and the lookup result is shown, never counted (no calibration source is named for it).
* The licence gate under the register's defaults: OD-001 (operator status) and OD-031 (unread terms are class D, request-scoped). SpliceAI weights are
  CC BY-NC 4.0 and Pangolin and SpliceVault terms are unread (section 3), so every row says which rule let it run or stopped it.
* Score to LLR through an injected table of IMP28 (`CalibrationTables`). The ClinGen recipe thresholds of section 4.5 were not read in this work, so no table
  ships: without one a score is shown, not counted.

SpliceAI, SpliceAI2 and Pangolin are not run and not called. Every score comes from a SYNTHETIC fixture row.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Literal, Optional

from genoarch_mechanism.calibration import CalibrationTables
from genoarch_mechanism.constants import NONCODING_CONSEQUENCES, SPLICE_WINDOW_BP
from genoarch_mechanism.models import ModuleBlock
from genoarch_mechanism.modules import eligible_for_variant_effect
from genoarch_mechanism.reference import SpliceRow
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .defaults import ASSUMED, AssumedDefaults
from .s06_registry import LicenceRead, effective_licence, effective_profile, gate_module

Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
Symbol = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$")]
PREDICTORS = ("spliceai", "pangolin")
VAULT = "splicevault"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ManeTranscript(_Strict):
    """The MANE Select transcript of a gene: exons as 1-based inclusive genomic ranges, ascending and not overlapping. SYNTHETIC in this package."""

    gene: Symbol
    transcript: Token
    chrom: Token
    exons: tuple[tuple[Annotated[int, Field(ge=1)], Annotated[int, Field(ge=1)]], ...]

    @model_validator(mode="after")
    def _ordered(self) -> ManeTranscript:
        if not self.exons or any(s > e for s, e in self.exons) or any(a[1] >= b[0] for a, b in zip(self.exons, self.exons[1:])):
            raise ValueError("exons are ascending, non-overlapping ranges")
        return self


class PrecomputedSplice(_Strict):
    """One precomputed score row as a predictor's file holds it: the delta scores, the transcript it was made against and its stated junction distance."""

    module: Literal["spliceai", "pangolin"]
    ds_ag: Annotated[float, Field(ge=0.0, le=1.0)]
    ds_al: Annotated[float, Field(ge=0.0, le=1.0)]
    ds_dg: Annotated[float, Field(ge=0.0, le=1.0)]
    ds_dl: Annotated[float, Field(ge=0.0, le=1.0)]
    annotation_transcript: Token
    annotation_distance: Optional[Annotated[int, Field(ge=1)]] = None

    def to_row(self, mane_consistent: bool) -> SpliceRow:
        """The IMP28 row, with `mane_select_recomputed` set from the geometry check."""
        return SpliceRow(ds_ag=self.ds_ag, ds_al=self.ds_al, ds_dg=self.ds_dg, ds_dl=self.ds_dl, mane_select_recomputed=mane_consistent)


class VaultEvent(_Strict):
    """One mis-splicing event of a site: its kind, offset from the site in bases (None for exon skipping) and the share of events (SYNTHETIC shape)."""

    kind: Literal["exon_skipping", "cryptic_donor", "cryptic_acceptor"]
    offset_bp: Optional[int] = None
    fraction: Annotated[float, Field(ge=0.0, le=1.0)]


class SpliceVaultTable(_Strict):
    """Local lookup table, variant key to its top events. The real source's shape and terms are UNVERIFIED (S06 section 3)."""

    label: Annotated[str, StringConstraints(min_length=8, max_length=300)]
    sites: dict[Token, tuple[VaultEvent, ...]]


@dataclass(frozen=True)
class Junction:
    """Where a position lies against the exons: `exonic`, `intronic` or `outside`, the distance in bases to the nearest junction (1 is the base next to it),
    and which junction. Only junctions between two exons count; the ends of the transcript are not junctions."""

    kind: str
    distance: Optional[int]
    side: Optional[str]


def junction_distance(position: int, exons: tuple[tuple[int, int], ...]) -> Junction:
    """Distance of a genomic position to the nearest exon-intron junction of a transcript (convention of this module; S03's `splice_dist` is UNVERIFIED)."""
    n = len(exons)
    for i, (start, end) in enumerate(exons):
        if start <= position <= end:
            options = []
            if i > 0:
                options.append((position - start + 1, "acceptor_side"))
            if i < n - 1:
                options.append((end - position + 1, "donor_side"))
            if not options:
                return Junction("exonic", None, None)
            distance, side = min(options)
            return Junction("exonic", distance, side)
    for (_, end), (start, _) in zip(exons, exons[1:]):
        if end < position < start:
            return Junction("intronic", min(position - end, start - position), "donor_side" if position - end <= start - position else "acceptor_side")
    return Junction("outside", None, None)


@dataclass(frozen=True)
class ManeCheck:
    """The outcome of recomputing against MANE Select: `consistent`, `no_mane_record`, `annotation_mismatch`, `distance_mismatch` or `outside_transcript`."""

    status: str
    mane_distance: Optional[int]
    reason: str

    @property
    def usable(self) -> bool:
        """Only a consistent row may be used."""
        return self.status == "consistent"


def mane_check(position: int, gene: str, precomputed: PrecomputedSplice, mane: Mapping[str, ManeTranscript]) -> ManeCheck:
    """Recompute the junction geometry of one variant against MANE Select and compare it with what the precomputed row was made with."""
    transcript = mane.get(gene)
    if transcript is None:
        return ManeCheck("no_mane_record", None, "no MANE Select record for this gene in the table: the score cannot be checked")
    geometry = junction_distance(position, transcript.exons)
    if geometry.distance is None:
        return ManeCheck("outside_transcript", None, "the position lies outside the MANE Select transcript's junctions")
    if precomputed.annotation_transcript != transcript.transcript:
        return ManeCheck(
            "annotation_mismatch", geometry.distance, "the score was made against another transcript than MANE Select; a rerun is a separate model task"
        )
    if precomputed.annotation_distance is not None and precomputed.annotation_distance != geometry.distance:
        return ManeCheck("distance_mismatch", geometry.distance, "the distance the score was made with differs from the MANE Select distance")
    return ManeCheck("consistent", geometry.distance, "junction geometry agrees with MANE Select")


@dataclass(frozen=True)
class SpliceItem:
    """One module's contribution for one variant."""

    module: str
    status: str
    score: Optional[float]
    llr: Optional[float]
    reason: str
    licence_class: str
    class_source: str
    persisted: bool
    detail: Optional[dict[str, object]] = None


@dataclass(frozen=True)
class SplicingResult:
    """The variant-effect splicing evidence for one variant."""

    key: str
    gene: str
    eligible: bool
    why: str
    mane: Optional[ManeCheck]
    items: tuple[SpliceItem, ...]
    blocks: tuple[ModuleBlock, ...]
    family_llr: Optional[float]
    effective_profile: str
    labels: tuple[dict[str, str], ...]


def _position(key: str) -> int:
    return int(key.split("-")[1])


def run_splicing(
    variant_key: str,
    gene: str,
    consequence: str,
    *,
    mane: Mapping[str, ManeTranscript],
    precomputed: Mapping[str, PrecomputedSplice],
    vault: Optional[SpliceVaultTable] = None,
    tables: Optional[CalibrationTables] = None,
    case_profile: str = "commercial",
    splice_dist: Optional[int] = None,
    reads: Mapping[str, LicenceRead] | None = None,
    settings: AssumedDefaults = ASSUMED,
) -> SplicingResult:
    """Splicing evidence for one variant: eligibility, the licence gate, the MANE check, score to LLR and the SpliceVault lookup.

    The variant-effect family LLR is the best counted LLR (one variant; section 4.6's minus ln(k) over several variants belongs to IMP28's engine)."""
    profile = effective_profile(case_profile, settings)
    transcript = mane.get(gene)
    geometry = junction_distance(_position(variant_key), transcript.exons) if transcript else None
    distance = splice_dist if splice_dist is not None else (geometry.distance if geometry else None)
    eligible, why = eligible_for_variant_effect(variant_key, consequence, distance, NONCODING_CONSEQUENCES)
    labels = settings.labels("OD-001", "OD-031", "OD-002")
    if not eligible:
        return SplicingResult(variant_key, gene, False, why, None, (), (), None, profile, tuple(labels))
    items: list[SpliceItem] = []
    blocks: list[ModuleBlock] = []
    checks: list[ManeCheck] = []
    for module in (*PREDICTORS, VAULT):
        licence = effective_licence(module, reads, settings)
        block = gate_module(module, case_profile, reads, settings)
        if block is not None:
            blocks.append(block)
            items.append(SpliceItem(module, "blocked", None, None, block.reason, licence.licence_class, licence.class_source, False))
            continue
        if module == VAULT:
            events = vault.sites.get(variant_key) if vault else None
            if events is None:
                items.append(
                    SpliceItem(module, "no_record", None, None, "the table holds no site for this variant", licence.licence_class, licence.class_source, False)
                )
                continue
            top = max(events, key=lambda e: e.fraction)
            summary = {"top_event": top.kind, "top_fraction": top.fraction, "n_events": len(events)}
            items.append(
                SpliceItem(
                    module,
                    "shown_not_counted",
                    None,
                    None,
                    "no score-to-LLR source is named for this lookup (section 4.5)",
                    licence.licence_class,
                    licence.class_source,
                    False,
                    summary,
                )
            )
            continue
        row = precomputed.get(module)
        if row is None:
            items.append(SpliceItem(module, "no_record", None, None, "no precomputed row for this variant", licence.licence_class, licence.class_source, False))
            continue
        check = mane_check(_position(variant_key), gene, row, mane)
        checks.append(check)
        score = row.to_row(check.usable).max_delta
        if not check.usable:
            items.append(
                SpliceItem(
                    module,
                    "unusable",
                    score,
                    None,
                    f"{check.status}: {check.reason}",
                    licence.licence_class,
                    licence.class_source,
                    False,
                    {"mane": check.status},
                )
            )
            continue
        table = tables.modules.get(module) if tables else None
        if table is None:
            items.append(
                SpliceItem(
                    module,
                    "shown_not_counted",
                    score,
                    None,
                    "no score-to-LLR table for this module (section 4.5 recipe not read)",
                    licence.licence_class,
                    licence.class_source,
                    False,
                )
            )
            continue
        chosen = table.lookup(score)
        items.append(
            SpliceItem(
                module,
                "counted",
                score,
                chosen.llr,
                f"bin {chosen.id} of {table.n_cal} calibration pairs",
                licence.licence_class,
                licence.class_source,
                licence.persist_derived,
                {"bin": chosen.id, "mane": check.status},
            )
        )
    counted = [item.llr for item in items if item.status == "counted" and item.llr is not None]
    family = max(counted) if counted else None
    if family is not None and not math.isfinite(family):
        family = None
    shown = next((c for c in checks if not c.usable), checks[-1] if checks else None)  # the first failed check, else the last one
    return SplicingResult(variant_key, gene, True, why, shown, tuple(items), tuple(blocks), family, profile, tuple(labels))


def window_note() -> str:
    """The eligibility window in words, for reports: the specification's 50 bp is its own pick (section 4.5)."""
    return f"variants within {SPLICE_WINDOW_BP} bp of a junction, or non-coding or synonymous, are eligible (section 4.5, my pick)"
