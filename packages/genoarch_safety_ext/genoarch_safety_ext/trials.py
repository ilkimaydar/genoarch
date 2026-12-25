"""ClinicalTrials.gov leftovers (task B10; the terms are unread, so fixtures only): a stop-reason ledger and a deterministic review sample.

S14 4 says a stop reason is classed by keyword rules (safety, efficacy, business, other) "with a reviewed sample". `genoarch_safety` has the rules, and its
keyword table is its own pick (UNVERIFIED). Two things were missing, and both are about not hiding anything:

* A stopped trial whose reason falls in class `other`, or that gives no reason, makes no flag. That is correct (a flag is a statement about a record), but
  it must not read as a trial that was checked and found fine. `stop_reason_ledger` counts every stopped trial by class and lists the ids of the ones
  that no rule placed, so the could-not-class set is visible beside the flags.
* The reviewed sample does not exist. `review_sample` picks, without randomness, the reasons that a person should read (a hash of a salt and the id decides
  the order), and `summarise_review` reports how many were read and how they were judged. With no verdict recorded, it says UNREVIEWED; it never turns an
  unread sample into an accuracy figure. No threshold is invented.

Results groups give raw counts and are never compared across trials (S14 4); nothing here divides one count by another.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence

from genoarch_safety.modules import STOPPED_STATUSES, classify_stop_reason
from genoarch_safety.sources import SourceReading

from .wording import safe_term_ext

CLASSES = ("safety", "efficacy", "business", "other")
VERDICTS = ("agree", "disagree", "unsure")
KEYWORD_TABLE_STATUS = "UNVERIFIED: the keyword table is the one of genoarch_safety (its own pick) and no reviewed sample exists"


@dataclass(frozen=True)
class StopLedger:
    """Counts by class for every stopped trial in one answer, and the ids that no rule placed or that gave no reason."""

    n_studies: int
    n_stopped: int
    by_class: Mapping[str, int]
    unclassified_ids: tuple[str, ...]  # class other: a stopped trial with a reason that no keyword rule matched
    no_reason_ids: tuple[str, ...]  # a stopped trial with no stated reason
    n_groups_with_events: int  # result groups with at least one participant with a serious event (raw counts only)
    status: str = KEYWORD_TABLE_STATUS

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_studies": self.n_studies,
            "n_stopped": self.n_stopped,
            "by_class": dict(self.by_class),
            "unclassified_ids": list(self.unclassified_ids),
            "no_reason_ids": list(self.no_reason_ids),
            "n_groups_with_events": self.n_groups_with_events,
            "status": self.status,
            "note": "A stopped trial that makes no flag was not found fine; it is listed here so that nobody has to assume it was.",
        }


def stop_reason_ledger(reading: SourceReading) -> StopLedger:
    studies = reading.blocks.get("studies", [])
    by_class = {name: 0 for name in CLASSES}
    other: list[str] = []
    silent: list[str] = []
    stopped = groups = 0
    for row in studies:
        if not isinstance(row, dict):
            continue
        for group in row.get("resultsGroups", []) or []:
            if isinstance(group, dict) and isinstance(group.get("affected"), int) and group["affected"] > 0:
                groups += 1
        if row.get("overallStatus") not in STOPPED_STATUSES:
            continue
        stopped += 1
        why = str(row.get("whyStopped") or "").strip()
        nct = safe_term_ext(str(row.get("nctId", "")))
        if not why:
            silent.append(nct)
            continue
        klass, _ = classify_stop_reason(why)
        by_class[klass] += 1
        if klass == "other":
            other.append(nct)
    return StopLedger(len(studies), stopped, by_class, tuple(sorted(other)), tuple(sorted(silent)), groups)


def review_sample(reading: SourceReading, n: int, *, salt: str) -> list[dict[str, Any]]:
    """Up to `n` stopped trials with a stated reason, in an order fixed by a hash of `salt` and the id (the same input always gives the same sample)."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("n must be a non-negative integer")
    items = []
    for row in reading.blocks.get("studies", []):
        if not isinstance(row, dict) or row.get("overallStatus") not in STOPPED_STATUSES or not str(row.get("whyStopped") or "").strip():
            continue
        nct = str(row.get("nctId", ""))
        why = str(row["whyStopped"]).strip()
        klass, phrase = classify_stop_reason(why)
        order = hashlib.sha256(f"{salt}:{nct}".encode("utf-8")).hexdigest()
        items.append(
            (
                order,
                {
                    "nct": safe_term_ext(nct),
                    "reason_text": safe_term_ext(why, max_len=160),
                    "assigned_class": klass,
                    "matched_phrase": phrase,
                    "review_result": None,
                },
            )
        )
    return [item for _, item in sorted(items, key=lambda pair: pair[0])[:n]]


def summarise_review(sample: Sequence[Mapping[str, Any]], verdicts: Mapping[str, str]) -> dict[str, Any]:
    """How many of the sampled reasons a person has judged, and how. `verdicts` maps an id to agree, disagree or unsure; unknown verdicts are refused."""
    ids = {str(item["nct"]) for item in sample}
    for nct, verdict in verdicts.items():
        if verdict not in VERDICTS:
            raise ValueError("a review result is agree, disagree or unsure")
        if nct not in ids:
            raise ValueError("a review result names an id that is not in the sample")
    counts = {v: sum(1 for x in verdicts.values() if x == v) for v in VERDICTS}
    reviewed = len(verdicts)
    status: Optional[str] = "UNREVIEWED" if reviewed == 0 else f"{reviewed} of {len(sample)} read by a person; not a measure of accuracy"
    return {"n_sampled": len(sample), "n_reviewed": reviewed, **counts, "status": status}
