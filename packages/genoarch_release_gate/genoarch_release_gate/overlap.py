"""The own-source overlap library of SL10 section 8.2 (task 8): overlap flags, shares, strata, the within-disease contrast, per-stratum ECE and the
record.

Definitions follow the E0 audit of the Step 1 evaluation as read in this session (its text and the formulas of its metrics script); equality with E0's
numbers on the real data was NOT checked, because no real data is used here (UNVERIFIED):

* a case overlaps when its source paper is among the citations of index rows of its own disease (the "primary" flag of E0); a case with no source id is
  `unknown`, left out of every stratum and counted, so the share is a lower bound as in E0;
* the within-disease contrast is the Mantel-Haenszel common risk difference over diseases that have both an overlapping and a non-overlapping case: weight
  n1 * n0 / (n1 + n0), difference of the two hit rates, weighted mean;
* ECE uses 15 equal-width bins, the first closed on both sides and the others open on the left (the E0 audit reports ECE with 15 bins).

`build_leakage_record` fills `genoarch_qa.LeakageRecord` (SL10 section 8.2 items 1 to 4; item 5 comes from the caller). Whatever cannot be computed is
left out of the record, so the guard of `genoarch_qa` answers LEAKAGE_UNSTRATIFIED instead of a number being invented. D-SL10-4 and D-SL10-2 are
DEFAULT_ASSUMED (`constants.GateSettings`). Research use only; every case here is synthetic.
"""

from __future__ import annotations

import math
import re
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, Optional

from genoarch_qa import LeakageRecord
from genoarch_qa.models import Declared, GuardResult, Intervention, OwnSourceOverlap, ShiftCheck, StratifiedMetric

from ._base import Ident, ShortText, StrictModel
from .constants import DEFAULT_ASSUMED, DEFAULT_SETTINGS, ECE_BINS, GateSettings

RULE_TEXT = {
    "earliest": "earliest of four PubMed date fields",
    "print_date": "print date",
    "first_release": "first release holding the case",
}
OVERLAP_DEFINITION = "the case's source publication is cited in index rows of its own disease"
TOLERATED_SHIFT_UNSET = "UNSET: first baseline needed"  # SL10 section 8.2 item 4: the tolerated shift has no number yet
HEADLINE_METRIC = "disease top-1"  # the metric whose confidence feeds the ECE rows (SL10 section 8.2 items 3 and 4 name it)


class CaseRow(StrictModel):
    """One evaluation case: its disease, its source paper (None when untraceable), the slice it sits in, hits per metric and the top-1 confidence."""

    case_id: Ident
    disease_id: Ident
    source_id: Optional[Ident] = None
    slice: Literal["calibration", "evaluation"]
    hits: dict[ShortText, bool]
    confidence: Optional[float] = None


class IndexRow(StrictModel):
    """One disease of the index and the source ids that its rows cite."""

    disease_id: Ident
    source_ids: tuple[Ident, ...]


def overlap_flags(cases: Sequence[CaseRow], index_rows: Sequence[IndexRow]) -> dict[str, Optional[bool]]:
    """Per case id: True when its source is cited by index rows of its own disease, False when not, None when the case has no source id."""
    cited: dict[str, set[str]] = {}
    for row in index_rows:
        cited.setdefault(row.disease_id, set()).update(row.source_ids)
    flags: dict[str, Optional[bool]] = {}
    for case in cases:
        if case.case_id in flags:
            raise ValueError("case ids must be distinct")
        flags[case.case_id] = None if case.source_id is None else case.source_id in cited.get(case.disease_id, set())
    return flags


def overlap_share(cases: Sequence[CaseRow], flags: Mapping[str, Optional[bool]], slice_name: str) -> tuple[Optional[float], int, int]:
    """(share of overlapping cases among the known ones in the slice or None if none are known, known count, unknown count)."""
    rows = [flags[c.case_id] for c in cases if c.slice == slice_name]
    known = [r for r in rows if r is not None]
    share = sum(1 for r in known if r) / len(known) if known else None
    return share, len(known), len(rows) - len(known)


def stratum_rates(cases: Sequence[CaseRow], flags: Mapping[str, Optional[bool]], metric: str) -> tuple[Optional[float], Optional[float], int, int]:
    """(hit rate of overlapping cases, hit rate of the others, n overlapping, n others) over the evaluation slice; a rate is None for an empty stratum."""
    over = [c.hits[metric] for c in cases if c.slice == "evaluation" and flags[c.case_id] is True and metric in c.hits]
    other = [c.hits[metric] for c in cases if c.slice == "evaluation" and flags[c.case_id] is False and metric in c.hits]
    return (sum(over) / len(over) if over else None, sum(other) / len(other) if other else None, len(over), len(other))


def mantel_haenszel_difference(cases: Sequence[CaseRow], flags: Mapping[str, Optional[bool]], metric: str) -> tuple[Optional[float], int]:
    """(Mantel-Haenszel common risk difference, overlap minus none, and the number of diseases used) over the evaluation slice.

    Only diseases with at least one overlapping and one non-overlapping case count. With none, the difference is None (the contrast does not exist)."""
    per: dict[str, list[int]] = {}
    for c in cases:
        if c.slice != "evaluation" or flags[c.case_id] is None or metric not in c.hits:
            continue
        cell = per.setdefault(c.disease_id, [0, 0, 0, 0])  # hits and total of overlapping, hits and total of others
        offset = 0 if flags[c.case_id] else 2
        cell[offset] += int(c.hits[metric])
        cell[offset + 1] += 1
    weighted = total_weight = 0.0
    used = 0
    for a, n1, b, n0 in per.values():
        if n1 > 0 and n0 > 0:
            weight = n1 * n0 / (n1 + n0)
            weighted += weight * (a / n1 - b / n0)
            total_weight += weight
            used += 1
    return (weighted / total_weight if total_weight > 0 else None), used


def ece(confidences: Sequence[float], correct: Sequence[bool], bins: int = ECE_BINS) -> float:
    """Expected calibration error with `bins` equal-width bins (E0's definition: the first bin includes 0, the others are open on the left)."""
    if len(confidences) != len(correct) or not confidences:
        raise ValueError("ECE needs the same non-zero number of confidences and outcomes")
    if bins < 1:
        raise ValueError("bins must be at least 1")
    step = 1.0 / bins
    edges = [i * step for i in range(bins)] + [1.0]
    cells: list[list[float]] = [[0.0, 0.0, 0.0] for _ in range(bins)]  # count, confidence sum, correct sum
    for conf, hit in zip(confidences, correct):
        if not isinstance(conf, (int, float)) or isinstance(conf, bool) or not math.isfinite(conf) or conf < 0.0 or conf > 1.0:
            raise ValueError("a confidence is a finite number from 0 to 1")
        index = min(max(bisect_left(edges, conf) - 1, 0), bins - 1)
        cells[index][0] += 1
        cells[index][1] += conf
        cells[index][2] += float(bool(hit))
    n = len(confidences)
    return sum(count / n * abs(csum / count - hsum / count) for count, csum, hsum in cells if count)


def stratum_ece(cases: Sequence[CaseRow], flags: Mapping[str, Optional[bool]], bins: int = ECE_BINS) -> tuple[Optional[float], Optional[float]]:
    """(ECE of the overlapping, ECE of the other) evaluation cases for the headline metric; None where a stratum has no case with a confidence."""
    out: list[Optional[float]] = []
    for wanted in (True, False):
        rows = [c for c in cases if c.slice == "evaluation" and flags[c.case_id] is wanted and c.confidence is not None and HEADLINE_METRIC in c.hits]
        out.append(ece([float(c.confidence) for c in rows if c.confidence is not None], [c.hits[HEADLINE_METRIC] for c in rows], bins) if rows else None)
    return out[0], out[1]


def deletion_units(cases: Sequence[CaseRow], flags: Mapping[str, Optional[bool]]) -> list[tuple[str, str]]:
    """The distinct (disease, source) pairs of overlapping evaluation cases: the units an own-source-deletion rerun removes from the index (SL10 8.2 item 5)."""
    return sorted({(c.disease_id, c.source_id) for c in cases if c.slice == "evaluation" and flags[c.case_id] is True and c.source_id is not None})


_ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def _day(value: object) -> str:
    """A calendar date `YYYY-MM-DD`, or a ValueError that does not repeat the value (VER20-59-2: `min` over strings put "" and a bare year first)."""
    if not isinstance(value, str) or _ISO_DAY.match(value) is None:
        raise ValueError("a reference date is a calendar date YYYY-MM-DD")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError("a reference date is a calendar date YYYY-MM-DD") from None
    return value


def reference_date(dates: Mapping[str, str], settings: GateSettings = DEFAULT_SETTINGS) -> str:
    """The reference date of a case under D-SL10-2. `earliest`: the earliest of the dates given (the four PubMed field names are UNVERIFIED, so the
    caller names them); `print_date` and `first_release` read the keys of those names. A missing date raises ValueError, so a case is never given a
    date it does not have."""
    rule = settings.reference_date_rule
    if rule == "earliest":
        if not dates:
            raise ValueError("no date was given")
        return min(_day(v) for v in dates.values())
    if rule not in dates:
        raise ValueError(f"the rule {rule} needs a date named {rule}")
    return _day(dates[rule])


def declared_from(
    pins: Mapping[str, str], split_unit: Optional[str], label_type: Optional[str], date_granularity: Optional[str], settings: GateSettings = DEFAULT_SETTINGS
) -> Declared:
    """SL10 8.2 item 1 as a record, with the reference-date rule of the settings (D-SL10-2, DEFAULT_ASSUMED)."""
    return Declared(
        pins=dict(pins),
        split_unit_made_disjoint=split_unit,
        reference_date_rule=RULE_TEXT[settings.reference_date_rule],
        label_type=label_type,
        date_granularity=date_granularity,
    )  # type: ignore[arg-type]


def _pct(share: float) -> str:
    text = f"{share * 100:.1f}"
    return text[:-2] if text.endswith(".0") else text


def overlap_label(label_type: str, share: float) -> str:
    """The label that must stand beside a headline number while no intervention has reported (D-SL10-4): the label type and the overlap share."""
    return f"{label_type}, {_pct(share)}% own-source overlap"


def build_leakage_record(
    record_id: str,
    declared: Declared,
    cases: Sequence[CaseRow],
    index_rows: Sequence[IndexRow],
    metrics: Sequence[str],
    intervention: Optional[Intervention] = None,
    ece_bins: int = ECE_BINS,
) -> LeakageRecord:
    """The evaluation's leakage record from its cases. Items that cannot be computed are left out so that the guard reports LEAKAGE_UNSTRATIFIED."""
    flags = overlap_flags(cases, index_rows)
    cal, _, _ = overlap_share(cases, flags, "calibration")
    ev, _, _ = overlap_share(cases, flags, "evaluation")
    overlap = (
        OwnSourceOverlap(
            definition=OVERLAP_DEFINITION,
            calibration_share=cal,
            evaluation_share=ev,
            note="lower bound: cases without a traceable source are left out of the share",
        )
        if cal is not None and ev is not None
        else None
    )
    stratified: list[StratifiedMetric] = []
    for metric in metrics:
        rate_over, rate_other, _, _ = stratum_rates(cases, flags, metric)
        if rate_over is None or rate_other is None:
            continue
        difference, _ = mantel_haenszel_difference(cases, flags, metric)
        stratified.append(StratifiedMetric(metric=metric, overlap=rate_over, no_overlap=rate_other, within_disease_difference=difference))
    ece_over, ece_other = stratum_ece(cases, flags, ece_bins)
    ece_reported = ece_over is not None and ece_other is not None
    if ece_over is not None and ece_other is not None:
        stratified.append(StratifiedMetric(metric="ECE", overlap=ece_over, no_overlap=ece_other))
    shift = (
        ShiftCheck(overlap_share_difference=ev - cal, tolerated_shift=TOLERATED_SHIFT_UNSET, per_stratum_ece_reported=ece_reported)
        if cal is not None and ev is not None
        else None
    )
    draft = LeakageRecord.model_construct(
        record_id=record_id,
        declared=declared,
        own_source_overlap=overlap,
        stratified_metrics=stratified,
        shift_check=shift,
        intervention=intervention,
        guard_result=GuardResult(status="PASS", may_publish="x"),
    )
    return LeakageRecord(
        record_id=record_id,
        declared=declared,
        own_source_overlap=overlap,
        stratified_metrics=stratified,
        shift_check=shift,
        intervention=intervention,
        guard_result=draft.computed_guard(),
    )


@dataclass(frozen=True)
class QuoteDecision:
    """Whether an accuracy number may be quoted now and under which label (D-SL10-4, DEFAULT_ASSUMED)."""

    allowed: bool
    label: Optional[str]
    reason: str
    decision_id: str = "D-SL10-4"
    label_status: str = DEFAULT_ASSUMED


def quote_decision(record: LeakageRecord, settings: GateSettings = DEFAULT_SETTINGS) -> QuoteDecision:
    """May a headline number be quoted? Not from an unstratified record. After an intervention reported: yes, with the strata. Before it: only labelled
    (default `allow_labelled`) or not at all (`block`)."""
    status = record.guard_result.status
    if status == "LEAKAGE_UNSTRATIFIED":
        return QuoteDecision(False, None, "the record lacks: " + "; ".join(record.missing_items()))
    if status == "PASS":
        return QuoteDecision(True, None, "an intervention reported; quote with the overlap strata beside the number")
    share = record.own_source_overlap.evaluation_share if record.own_source_overlap else 0.0
    if settings.accuracy_before_e0b == "block":
        return QuoteDecision(False, None, "no intervention has reported and the owner chose to block quoting until it does")
    assert record.declared.label_type is not None  # a PASS_WITH_LABEL record has a label type
    return QuoteDecision(True, overlap_label(record.declared.label_type, share), "no intervention has reported; quote only with the label")
