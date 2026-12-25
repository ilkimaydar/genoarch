"""The validation feed of the 17e method cards: SL10 gate rows and leakage records to card inputs (task SX1-23; OWNER OD-063).

DEFAULT_ASSUMED OD-063: a headline figure prints only beside its strict sibling, each with its overlap label (D-130, provisional). The option letters of OD-063
were not read (UNVERIFIED). ``genoarch_report.cards`` (IMP30) builds the cards and holds that rule and the withholding sentences; its ``FigureRow`` is a local
shape because SL10's gate row carries no metric name, kind or set. ``genoarch_qa.GateRow`` has a criterion id, a class, a status, a reason code and one
scalar ``measured`` value. This module reads those rows and the ``genoarch_qa.LeakageRecord`` objects and fills the card inputs; it never edits either package.

Three rules keep it honest. (1) What a gate row does not say is the caller's annotation (stage, metric, kind, set, label type, leakage record id): a row without
an annotation is listed in ``unannotated`` and no figure is made of it, never a guess. (2) A measured value that is not a number is not a figure: the row is
listed in ``non_numeric`` and carries no value. (3) A row with status ``NOT_RUN`` or ``BLOCKED`` keeps its reason code and no value, so the card reads "not
measured on this release". The strict pairing, the withholding and the overlap labels are the card builder's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_qa import GateRow, LeakageRecord
from genoarch_report.cards import CardInputs, FigureRow, LeakageSummary, leakage_summary_from_qa

from .decisions import label

KINDS = ("headline", "strict", "asof", "count")


@dataclass(frozen=True)
class Annotation:
    """What the card needs of one criterion beyond the gate row (the caller's statement, written once per criterion)."""

    stage: str
    metric: str
    kind: str
    label_type: str  # latest_release | as_of
    set_id: Optional[str] = None
    set_date: Optional[str] = None
    leakage_record_id: Optional[str] = None


@dataclass(frozen=True)
class Feed:
    """The figure rows made, the criterion ids that had no annotation, the ones whose measured value was not a number, and the label."""

    rows: Tuple[FigureRow, ...]
    unannotated: Tuple[str, ...]
    non_numeric: Tuple[str, ...]
    labels: Tuple[str, ...]


def figure_rows_from_gate(rows: Sequence[GateRow], annotations: Mapping[str, Annotation]) -> Feed:
    """One ``FigureRow`` per annotated gate row, in the order given. A kind outside ``KINDS`` raises ValueError."""
    made: List[FigureRow] = []
    missing: List[str] = []
    text_only: List[str] = []
    for row in rows:
        note = annotations.get(row.criterion_id)
        if note is None:
            missing.append(row.criterion_id)
            continue
        if note.kind not in KINDS:
            raise ValueError("kind must be one of %s" % (KINDS,))
        value = row.measured
        if isinstance(value, str):
            text_only.append(row.criterion_id)
            value = None
        made.append(
            FigureRow(
                criterion_id=row.criterion_id,
                stage=note.stage,
                status=row.status,
                metric=note.metric,
                kind=note.kind,  # type: ignore[arg-type]
                value=value,
                set_id=note.set_id,
                set_date=note.set_date,
                label_type=note.label_type,  # type: ignore[arg-type]
                leakage_record_id=note.leakage_record_id,
                reason_code=row.reason_code,
            )
        )
    return Feed(tuple(made), tuple(missing), tuple(text_only), (label("OD-063"),))


def leakage_summaries(records: Mapping[str, LeakageRecord], units: Mapping[str, str]) -> Dict[str, LeakageSummary]:
    """A summary per leakage record id, through ``leakage_summary_from_qa``. A record with no unit named raises KeyError (a unit is never assumed)."""
    return {rid: leakage_summary_from_qa(record, units[rid]) for rid, record in records.items()}


def card_inputs_from_qa(
    base: CardInputs, rows: Sequence[GateRow], annotations: Mapping[str, Annotation], records: Mapping[str, LeakageRecord], units: Mapping[str, str]
) -> Tuple[CardInputs, Feed]:
    """``base`` (registry rows, texts, release id) with its gate rows and leakage records replaced by the feed. Returns the new inputs and the feed report."""
    feed = figure_rows_from_gate(rows, annotations)
    inputs = base.model_copy(update={"gate_rows": list(feed.rows), "leakage_records": leakage_summaries(records, units)})
    return inputs, feed
