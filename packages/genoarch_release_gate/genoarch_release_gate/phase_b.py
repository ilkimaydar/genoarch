"""Phase B target registry and end-to-end event corpus (SL10 task 13; SL10 section 5 table and hazards).

The registry holds the seven rows of the SL10 section 5 table, with the words and numbers of the spec and the literal UNSET wherever the spec gives
none ("UNSET: no number exists yet; a first baseline supplies it"). Row ids (`PB-...`) are this package's own. The corpus builder checks the one rule
the section states for labels: outputs are frozen at an as-of date D and a label counts only when its evidence timestamp is after D (cuts use evidence
timestamps, not approval year).

LICENCE flag: label sources are read from a fixture and stay UNVERIFIED (`LabelSource.status` can only be UNVERIFIED), so `claims_allowed` is never
true here; the spec's own licence statements (SL10 section 3: Open Targets CC0 with a per-source table, ChEMBL CC BY-SA 3.0, class C, others
UNVERIFIED) are quoted by the fixture, not checked. No label file is read or downloaded and no model runs. A readiness table says what a first
baseline still lacks; it is not a result. Research use only.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Optional

from genoarch_resources import LicenceClass
from pydantic import field_validator, model_validator

from ._base import Ident, IsoDate, ShortText, StrictModel

UNSET = "UNSET"
Basis = Literal["events", "units", "positives", "negatives"]
_TARGET_BASIS = {"events": 1, "positives": 2, "negatives": 3}  # position of the count in `RowCorpus.by_target` entries


class Minimum(StrictModel):
    """One minimum count of a row: the number (None while UNSET), what is counted, whether it applies per stratum, and the spec's word for a count below it."""

    count: Optional[int] = None
    unit_label: ShortText
    basis: Basis = "events"
    per_stratum: bool = False
    per_target: bool = False  # VER20-15: the minimum holds for each target group (SL10 section 5, S12 target gate), on top of the corpus totals
    status_if_below: ShortText = UNSET

    @model_validator(mode="after")
    def _target_basis(self) -> "Minimum":
        if self.per_target and self.basis not in _TARGET_BASIS:
            raise ValueError("a per-target minimum counts events, positives or negatives")
        return self


class PhaseBRow(StrictModel):
    """One Phase B calibration target: event, label source and date field, split rule and unit, strata, minimum counts and coverage (SL10 section 5)."""

    row_id: Ident
    stage: ShortText
    event: ShortText
    label_source: ShortText
    date_field: ShortText = UNSET
    split_rule: ShortText
    split_unit: ShortText = UNSET
    strata: ShortText
    minimums: tuple[Minimum, ...]
    coverage: str = UNSET
    other_rules: tuple[ShortText, ...] = ()
    spec_section: ShortText = "5"


def _rows() -> tuple[PhaseBRow, ...]:
    gt = Minimum
    return (
        PhaseBRow(
            row_id="PB-S09",
            stage="S09",
            event="mechanism class",
            label_source="G2P snapshots, ClinGen HI 3 vs 30 and 40, Badonyi and Marsh",
            split_rule="family-disjoint plus snapshot time split",
            split_unit="family (definition UNVERIFIED)",
            strata="mechanism classes",
            minimums=(gt(count=50, unit_label="held-out genes per class", basis="units", per_stratum=True),),
        ),
        PhaseBRow(
            row_id="PB-S10-C1",
            stage="S10 C1",
            event="local lDDT of AlphaFold DB residues",
            label_source="PDB chains after 2018-04-30 (loose) or after model_created_date (strict)",
            date_field="model_created_date (strict); 2018-04-30 (loose)",
            split_rule="chains after the date",
            split_unit="PDB chain",
            strata="strata",
            minimums=(gt(count=100, unit_label="per stratum", basis="events", per_stratum=True),),
        ),
        PhaseBRow(
            row_id="PB-S10-C2",
            stage="S10 C2",
            event="detector site is a ligand site",
            label_source="contacts after the detector cutoff, LIGYSIS",
            split_rule="contacts after the detector cutoff; C1-passing cases only",
            strata="strata",
            minimums=(gt(count=100, unit_label="per stratum", basis="events", per_stratum=True),),
        ),
        PhaseBRow(
            row_id="PB-S11",
            stage="S11",
            event="p_repro: a later independent document reports pChEMBL 6.0 or higher",
            label_source="ChEMBL archives",
            split_rule="target-disjoint; fit to 2018, test 2019",
            split_unit="target",
            strata="replicated pairs",
            minimums=(
                gt(count=1000, unit_label="replicated pairs", basis="events"),
                gt(count=100, unit_label="targets", basis="units", status_if_below="guarantee: none"),
            ),
        ),
        PhaseBRow(
            row_id="PB-S12",
            stage="S12",
            event="pChEMBL interval coverage",
            label_source="per-target ChEMBL groups",
            split_rule="group-disjoint plus later-year audit",
            split_unit="per-target group",
            strata="S12 target gate",
            minimums=(
                gt(count=300, unit_label="compounds", basis="events", per_target=True),
                gt(count=50, unit_label="actives", basis="positives", per_target=True),
                gt(count=50, unit_label="inactives", basis="negatives", per_target=True),
            ),
        ),
        PhaseBRow(
            row_id="PB-S13",
            stage="S13",
            event="prediction fails to beat best baseline",
            label_source="screens absent from engine training inventories",
            split_rule="split by unit",
            split_unit="unit (study, context, target)",
            strata="units",
            minimums=(gt(count=100, unit_label="units", basis="units", status_if_below="not_calibrated"),),
            other_rules=("unknown training inventory: leakage_unknown",),
        ),
        PhaseBRow(
            row_id="PB-E2E",
            stage="End to end",
            event="later approval of a target-indication pair; phase progression",
            label_source="ct-validation, Minikel 2024, Open Targets timestamps, repoDB",
            date_field="evidence timestamp",
            split_rule="outputs frozen at as-of D, labels after D",
            split_unit="target-indication pair",
            strata="knowledge maturity",
            minimums=(gt(count=None, unit_label=UNSET),),
        ),
    )


PHASE_B_ROWS: tuple[PhaseBRow, ...] = _rows()


class LabelSource(StrictModel):
    """A label source and the licence class a fixture gives it. The status is always UNVERIFIED: no terms are read here (LICENCE flag)."""

    source_id: Ident
    name: ShortText
    licence_class: str
    status: Literal["UNVERIFIED"] = "UNVERIFIED"

    @field_validator("licence_class")
    @classmethod
    def _known_class(cls, value: str) -> str:
        try:
            LicenceClass(value)
        except ValueError:
            raise ValueError("licence_class is a value of genoarch_resources.LicenceClass") from None
        return value


class EventRecord(StrictModel):
    """One frozen output and what became of it: an observed label with its evidence timestamp, or None when the event cannot be observed."""

    event_id: Ident
    row_id: Ident
    unit_id: Ident
    output_frozen_asof: IsoDate
    label_observed: Optional[bool] = None
    label_evidence_date: Optional[IsoDate] = None
    label_source: Ident
    knowledge_maturity: Optional[ShortText] = None
    approval_year: Optional[int] = None
    target_id: Optional[Ident] = None  # the target group of the event, for the per-target minimums of PB-S12


@dataclass(frozen=True)
class Rejection:
    """A record left out of the corpus and why."""

    event_id: str
    code: str


@dataclass(frozen=True)
class RowCorpus:
    """What the corpus holds for one Phase B row: counts, strata, and the coverage (share of outputs whose event is observable)."""

    row_id: str
    outputs: int
    observable: int
    positives: int
    negatives: int
    units: int
    by_stratum: tuple[tuple[str, int, int], ...]  # (stratum, observable events, units)
    by_target: tuple[tuple[str, int, int, int], ...] = ()  # (target, observable events, positives, negatives); events with no target sit in one UNSET group

    @property
    def coverage(self) -> Optional[float]:
        """Observable events over outputs, or None when there are no outputs."""
        return self.observable / self.outputs if self.outputs else None


@dataclass(frozen=True)
class Corpus:
    """The corpus: one block per row that has records, and the rejected records."""

    rows: tuple[RowCorpus, ...]
    rejected: tuple[Rejection, ...]


def build_corpus(records: Sequence[EventRecord], rows: Sequence[PhaseBRow] = PHASE_B_ROWS) -> Corpus:
    """Group records by row. A label needs an evidence timestamp strictly after the as-of date (an approval year alone is refused), a record for an
    unknown row or a repeated event id is refused, and a record whose event cannot be observed counts as an output with no label."""
    known = {r.row_id for r in rows}
    rejected: list[Rejection] = []
    kept: dict[str, list[EventRecord]] = {}
    seen: set[str] = set()
    for rec in sorted(records, key=lambda r: r.event_id):
        if rec.event_id in seen:
            rejected.append(Rejection(rec.event_id, "DUPLICATE_EVENT_ID"))
        elif rec.row_id not in known:
            rejected.append(Rejection(rec.event_id, "UNKNOWN_ROW"))
        elif rec.label_observed is not None and rec.label_evidence_date is None:
            rejected.append(Rejection(rec.event_id, "NO_EVIDENCE_TIMESTAMP"))
        elif rec.label_evidence_date is not None and rec.label_evidence_date <= rec.output_frozen_asof:
            rejected.append(Rejection(rec.event_id, "LABEL_NOT_AFTER_ASOF"))
        else:
            kept.setdefault(rec.row_id, []).append(rec)
        seen.add(rec.event_id)
    blocks: list[RowCorpus] = []
    for row_id in sorted(kept):
        recs = kept[row_id]
        seen_labels = [r for r in recs if r.label_observed is not None]
        strata: dict[str, list[EventRecord]] = {}
        for r in seen_labels:
            strata.setdefault(r.knowledge_maturity or UNSET, []).append(r)
        targets: dict[str, list[EventRecord]] = {}
        for r in seen_labels:
            targets.setdefault(r.target_id or UNSET, []).append(r)
        by_target = tuple(
            (name, len(rs), sum(1 for r in rs if r.label_observed), sum(1 for r in rs if not r.label_observed)) for name, rs in sorted(targets.items())
        )
        blocks.append(
            RowCorpus(
                row_id,
                len(recs),
                len(seen_labels),
                sum(1 for r in seen_labels if r.label_observed),
                sum(1 for r in seen_labels if not r.label_observed),
                len({r.unit_id for r in seen_labels}),
                tuple((name, len(rs), len({r.unit_id for r in rs})) for name, rs in sorted(strata.items())),
                by_target,
            )
        )
    return Corpus(tuple(blocks), tuple(rejected))


@dataclass(frozen=True)
class Readiness:
    """Where one row stands against its minimums and its label licences. `claims_allowed` is false while any label licence is UNVERIFIED (always, here)."""

    row_id: str
    count_status: str
    licence_status: str
    claims_allowed: bool
    notes: tuple[str, ...]


def _count(block: RowCorpus, basis: str) -> int:
    return {"events": block.observable, "units": block.units, "positives": block.positives, "negatives": block.negatives}[basis]


def _target_gate(row: PhaseBRow, block: RowCorpus, notes: list[str]) -> Optional[str]:
    """VER20-15: the per-target minimums of a row (PB-S12's 300 compounds, 50 actives and 50 inactives) hold for every target group at once, not for the
    corpus totals. An event with no target belongs to a group nobody can see, so one such event, or none recorded at all, cannot be assessed (STRATA_UNSET);
    a group under any minimum gives STRATA_BELOW_MINIMUM, as a stratum does. The note counts the groups and never repeats a target id. None when the row has no
    per-target minimum or every group meets it."""
    gates = [m for m in row.minimums if m.per_target and m.count is not None]
    if not gates:
        return None
    named = [t for t in block.by_target if t[0] != UNSET]
    if len(named) < len(block.by_target) or not named:
        what = "some events record no target" if named else "no target is recorded on the events"
        notes.append(f"{what}, so the per-target gate cannot be assessed")
        return "STRATA_UNSET"
    short = [t for t in named if any(t[_TARGET_BASIS[m.basis]] < (m.count or 0) for m in gates)]
    if not short:
        return None
    wording = ", ".join(f"{m.count} {m.unit_label}" for m in gates)
    notes.append(f"{len(short)} of {len(named)} target group(s) are under the per-target gate: {wording}")
    return "STRATA_BELOW_MINIMUM"


def readiness(
    row: PhaseBRow, block: Optional[RowCorpus], licences: Mapping[str, LabelSource], label_source_ids: Sequence[str], inventory_known: Optional[bool] = None
) -> Readiness:
    """Compare a row's corpus with its minimums. A minimum that is UNSET gives MINIMUM_UNSET; a count under a minimum gives the spec's word for it, or
    BELOW_MINIMUM when the spec gives none; S13's unknown inventory gives leakage_unknown. The licence status is UNVERIFIED unless every source is
    absent (then NO_LABEL_SOURCE)."""
    notes: list[str] = []
    if row.row_id == "PB-S13" and inventory_known is not True:
        count_status = "leakage_unknown"
        notes.append("the training inventory of the engines is not known" if inventory_known is None else "the training inventory is declared unknown")
    elif block is None:
        count_status = "NO_CORPUS"
    elif any(m.count is None for m in row.minimums):
        count_status = "MINIMUM_UNSET"
        notes.append("no number exists yet; a first baseline supplies it")
    else:
        count_status = "MEETS_MINIMUM"
        unmet_words: list[str] = []
        strata_unset = False
        for m in row.minimums:
            assert m.count is not None
            if m.per_stratum:
                # VER20-59-3: strata come from `knowledge_maturity` alone. With no stratum recorded the per-stratum minimum cannot be assessed; one pooled
                # "UNSET" stratum over the minimum used to read as MEETS_MINIMUM (a row with 60 units and no class at all, or no labelled event at all).
                if not block.by_stratum or [name for name, _, _ in block.by_stratum] == [UNSET]:
                    strata_unset = True
                    notes.append("no stratum is recorded on the events, so the per-stratum minimum cannot be assessed")
                    continue
                below = [name for name, events, units in block.by_stratum if (events if m.basis == "events" else units) < m.count]
                if below:
                    count_status = "STRATA_BELOW_MINIMUM"
                    notes.append(f"strata under {m.count} {m.unit_label}: " + ", ".join(below))
            elif _count(block, m.basis) < m.count:
                unmet_words.append(m.status_if_below)
                notes.append(f"{_count(block, m.basis)} {m.unit_label} against a minimum of {m.count}")
        if unmet_words:  # the spec's word for the first unmet minimum that has one, else a plain BELOW_MINIMUM
            count_status = next((w for w in unmet_words if w != UNSET), "BELOW_MINIMUM")
        if strata_unset and count_status == "MEETS_MINIMUM":
            count_status = "STRATA_UNSET"
        if count_status == "MEETS_MINIMUM":  # the totals are a necessary condition only; a per-target minimum must also hold for each target group
            count_status = _target_gate(row, block, notes) or count_status
    if not label_source_ids:
        licence_status = "NO_LABEL_SOURCE"
    else:
        missing = [s for s in label_source_ids if s not in licences]
        classes = [LicenceClass(licences[s].licence_class).platform_class for s in label_source_ids if s in licences]
        licence_status = "LICENCE_ROW_MISSING" if missing else ("UNRESOLVED_CLASS" if "U" in classes else "UNVERIFIED")
    return Readiness(row.row_id, count_status, licence_status, False, tuple(notes))


def readiness_table(
    corpus: Corpus,
    licences: Mapping[str, LabelSource],
    sources_by_row: Mapping[str, Sequence[str]],
    rows: Sequence[PhaseBRow] = PHASE_B_ROWS,
    inventory_known: Optional[bool] = None,
) -> list[Readiness]:
    """One readiness entry per row, in row order."""
    blocks = {b.row_id: b for b in corpus.rows}
    return [readiness(r, blocks.get(r.row_id), licences, sources_by_row.get(r.row_id, ()), inventory_known) for r in rows]


def rejection_counts(corpus: Corpus) -> dict[str, int]:
    """How many records were refused, by code."""
    return dict(sorted(Counter(r.code for r in corpus.rejected).items()))
