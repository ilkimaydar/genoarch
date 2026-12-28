"""The precedent ladder (S18 M5): counts per rung for one gene, from records that a source already returned.

Rungs: PR1 literature, PR2 individual-patient reports, PR3 registered studies (interventional and observational apart), PR4 therapy on record (S21's
triage, echoed elsewhere). Counts are kept per rung and never summed. The retrieval itself (S18-06 PubMed client, S18-07 shared registry snapshot) is not
built here: a `PrecedentSource` hands over `PrecedentFixture` objects, and the only implementation shipped is a replay source over synthetic fixtures.

INTEGRATION SHIM: `PubmedRecord`, `RegistryRecord`, `SourceResult` and `PrecedentFixture` are this package's names for what the PubMed client and the
shared registry snapshot will hand over; S18 section 2 does not define them. Field names follow S18 M5 and section 6 (`entry_date`, `first_posted`,
`references`, enrollment, Case Reports type). Record text (title, summary) is read for classification only and is never copied into a note.

The classifier is a rule over the draft technology vocabulary (reviewer-owned, unsigned). Its known errors are listed in S18 section 7, item 3, and the
synthetic gold set in tests/test_classify.py reproduces two false positives and two misses. A person's label overrides the rule.
Research use only; synthetic data only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from functools import lru_cache
from typing import Any, Literal, Optional, Protocol

from pydantic import BaseModel, ConfigDict

from .lint import normalize
from .models import Count, Ident, IsoDate, PersonLabel, Target
from .vocab import MODALITY_ROWS, N_OF_1_TERMS, OLIGONUCLEOTIDE_SUBTAGS, TECHNOLOGY_TERMS, TECHNOLOGY_TO_ROW

SourceStatus = Literal["ok", "error", "off", "not_run"]


class _R(BaseModel):
    """Record models: immutable, unknown fields refused."""

    model_config = ConfigDict(hide_input_in_errors=True, frozen=True, extra="forbid")


class PubmedRecord(_R):
    """One literature record. `retrieved_by` says which key found it (gene symbol, disease heading, or both)."""

    id: Ident
    entry_date: Optional[IsoDate] = None
    title: str
    pub_types: list[str] = []
    retrieved_by: list[Literal["gene", "disease"]]


class RegistryRecord(_R):
    """One registered study from the shared snapshot. `first_posted` is the only date used (S18 section 6: existence only)."""

    id: Ident
    first_posted: Optional[IsoDate] = None
    study_type: Literal["interventional", "observational"]
    enrollment: Optional[Count] = None
    title: str
    summary: str = ""
    references: list[Ident] = []


class PubmedResult(_R):
    """The PubMed lookup as returned: a status, the records, and the pin and version it was read under (both optional)."""

    status: SourceStatus
    records: list[PubmedRecord] = []
    pin: Optional[int] = None
    version: Optional[str] = None


class RegistryResult(_R):
    """The shared registry snapshot lookup as returned."""

    status: SourceStatus
    records: list[RegistryRecord] = []
    pin: Optional[int] = None
    version: Optional[str] = None


class PrecedentFixture(_R):
    """What a `PrecedentSource` returns for one target."""

    pubmed: PubmedResult
    registry: RegistryResult


class SourceError(Exception):
    """Raised by a source when a lookup fails as a whole. The engine records a typed gap, never a zero."""


class PrecedentSource(Protocol):
    """A source of precedent records, injected by the caller (the default network-free choice is `ReplayPrecedentSource`)."""

    def fetch(self, target: Target, keys: tuple[str, ...], asof: str) -> PrecedentFixture:
        """Return the records for `target` under the retrieval keys allowed by the egress ceiling (`gene`, `disease`), as of `asof`."""
        ...


class ReplayPrecedentSource:
    """Replays stored `PrecedentFixture` objects by target id, and records every call so a test can prove that none was made."""

    def __init__(self, fixtures: Mapping[str, PrecedentFixture]) -> None:
        self._fixtures = dict(fixtures)
        self.calls: list[tuple[str, tuple[str, ...], str]] = []

    def fetch(self, target: Target, keys: tuple[str, ...], asof: str) -> PrecedentFixture:
        self.calls.append((target.target_id, tuple(keys), asof))
        if target.target_id not in self._fixtures:
            raise SourceError("no stored fixture for this target")
        return self._fixtures[target.target_id]


# ----------------------------------------------------------------------------------------------------------------------------------------
# Classification
# ----------------------------------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def _term_pattern(term: str) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])")


def _has_term(text: str, term: str) -> bool:
    return _term_pattern(term).search(text) is not None


def technology_classes(text: str) -> set[str]:
    """Technology families named in normalised text, by whole-term match on the closed vocabulary."""
    return {family for family, terms in TECHNOLOGY_TERMS.items() if any(_has_term(text, term) for term in terms)}


def oligonucleotide_rows(text: str) -> set[str]:
    """Rows reached through an oligonucleotide sub-tag (splice, allele-specific, gapmer or knockdown)."""
    return {row for row, terms in OLIGONUCLEOTIDE_SUBTAGS.items() if any(_has_term(text, term) for term in terms)}


def classify(record: PubmedRecord | RegistryRecord, labels: Mapping[str, PersonLabel]) -> dict[str, Any]:
    """Place one record: technology classes, the rows it reaches, whether it is family level only, whether it is an individual-patient report, and who decided.

    An oligonucleotide record reaches a row only through a sub-tag; without one it stays at family level and is never copied to a row (S18 M5).
    Registry intervention type is not read; only title and summary are (S18 M5, NCT code-name example).
    """
    pubmed = isinstance(record, PubmedRecord)
    text = normalize(record.title if pubmed else f"{record.title} {record.summary}")
    classes = technology_classes(text)
    rows: set[str] = set()
    family_only = False
    for family in sorted(classes):
        if family in TECHNOLOGY_TO_ROW:
            rows.add(TECHNOLOGY_TO_ROW[family])
        elif family == "oligonucleotide":
            subtag = oligonucleotide_rows(text)
            rows |= subtag
            family_only = family_only or not subtag
    n_of_1 = any(_has_term(text, term) for term in N_OF_1_TERMS)
    if pubmed:
        individual = bool(classes) and ("case reports" in [kind.lower() for kind in record.pub_types] or n_of_1)
    else:
        individual = bool(classes) and (record.enrollment == 1 or n_of_1)
    by = "rule"
    label = labels.get(record.id)
    if label is not None:
        classes = set() if label.technology == "none" else {label.technology}
        rows = set(label.rows)
        family_only = bool(classes) and not label.rows
        individual = bool(label.individual) if label.individual is not None else individual
        by = "person"
    return {"classes": classes, "rows": rows, "family_only": family_only, "individual": individual, "by": by}


# ----------------------------------------------------------------------------------------------------------------------------------------
# The ladder
# ----------------------------------------------------------------------------------------------------------------------------------------
def build_ladder(fixture: PrecedentFixture, asof: str, labels: Mapping[str, PersonLabel], keys: tuple[str, ...]) -> dict[str, Any]:
    """Counts per rung and per row, with the as-of filter (a record dated after `asof` is excluded and counted) and the paper-and-registry link rule.

    `keys` are the retrieval keys the egress ceiling allowed; with none, the literature source is off and nothing is read from it.
    A registry record whose `references` cites a literature record in the set counts once with it (linked pair).
    """
    pubmed_status = fixture.pubmed.status if keys else "off"
    registry_status = fixture.registry.status
    per_row = {row: {"literature": 0, "units": set(), "registered": {"interventional": 0, "observational": 0}} for row in MODALITY_ROWS}
    record_ids: dict[str, set[str]] = {row: set() for row in MODALITY_ROWS}
    unattributed = {"family_only_literature": 0, "technology_unverified_registered": 0, "no_technology_term_registered": 0}
    excluded = {"after_asof": 0, "undated": 0}
    literature_ids: set[str] = set()
    linked_pairs = 0
    classified: list[dict[str, Any]] = []
    if pubmed_status == "ok":
        for record in fixture.pubmed.records:
            if not set(record.retrieved_by) & set(keys):
                continue  # found only by a key that this egress ceiling did not allow
            if record.entry_date is None:
                excluded["undated"] += 1
                continue
            if record.entry_date > asof:
                excluded["after_asof"] += 1
                continue
            placed = classify(record, labels)
            if not placed["classes"]:
                continue
            literature_ids.add(record.id)
            classified.append({"id": record.id, "rung": "PR2" if placed["individual"] else "PR1", "by": placed["by"], "found_by": sorted(record.retrieved_by)})
            unattributed["family_only_literature"] += 1 if placed["family_only"] else 0
            for row in sorted(placed["rows"]):
                per_row[row]["literature"] += 1
                record_ids[row].add(record.id)
                if placed["individual"]:
                    per_row[row]["units"].add(record.id)
    if registry_status == "ok":
        for record in fixture.registry.records:
            if record.first_posted is None:
                excluded["undated"] += 1
                continue
            if record.first_posted > asof:
                excluded["after_asof"] += 1
                continue
            placed = classify(record, labels)
            if not placed["classes"]:
                interventional = record.study_type == "interventional"
                unattributed["technology_unverified_registered" if interventional else "no_technology_term_registered"] += 1
                classified.append({"id": record.id, "rung": "PR3", "by": placed["by"], "found_by": ["registry"], "technology_unverified": interventional})
                continue
            cited = next((ref for ref in record.references if ref in literature_ids), None)
            linked_pairs += 1 if cited else 0
            entry: dict[str, Any] = {"id": record.id, "rung": "PR3", "by": placed["by"], "found_by": ["registry"]}
            if cited:
                entry["linked_to"] = cited
            classified.append(entry)
            for row in sorted(placed["rows"]):
                per_row[row]["registered"][record.study_type] += 1
                record_ids[row].add(record.id)
                if placed["individual"]:
                    per_row[row]["units"].add(cited or record.id)
    rows = {
        row: {"literature": data["literature"], "individual_patient": len(data["units"]), "registered": dict(data["registered"])}
        for row, data in per_row.items()
    }
    return {
        "sources": {"pubmed": pubmed_status, "registry": registry_status},
        "rows": rows,
        "record_ids": {row: sorted(ids) for row, ids in record_ids.items()},
        "unattributed": unattributed,
        "excluded": excluded,
        "linked_pairs": linked_pairs,
        "classified": sorted(classified, key=lambda item: item["id"]),
    }


def row_precedent(entry: Mapping[str, Any], sources: Mapping[str, str]) -> dict[str, Any]:
    """The `Precedent` of one candidate row. A source that is not ok gives null counts and a typed gap, never a zero (rule R6).

    Status: both sources failed or off is NOT_ASSESSED_ERROR; one is partial; all ok with any non-zero count is ok; all ok and all zero is none_retrieved,
    which carries the fixed caveat that it is not evidence of absence.
    """
    precedent: dict[str, Any] = {
        "literature": entry["literature"],
        "individual_patient": entry["individual_patient"],
        "registered": dict(entry["registered"]),
        "gaps": [],
    }
    if sources["pubmed"] != "ok":
        precedent["literature"], precedent["individual_patient"] = None, None
        precedent["gaps"].append("pubmed_" + sources["pubmed"])
    if sources["registry"] != "ok":
        precedent["registered"] = None
        precedent["gaps"].append("registry_" + sources["registry"])
    numbers = [precedent["literature"], precedent["individual_patient"]] + list((precedent["registered"] or {}).values())
    off_only = bool(precedent["gaps"]) and all(gap.endswith("_off") for gap in precedent["gaps"])
    text_id = "off_by_ceiling" if off_only else "error_not_assessed"
    if len(precedent["gaps"]) == 2:
        precedent["status"], precedent["text_id"] = "NOT_ASSESSED_ERROR", text_id
    elif precedent["gaps"]:
        precedent["status"], precedent["text_id"] = "partial", text_id
    elif any(number for number in numbers if number):
        precedent["status"], precedent["text_id"] = "ok", None
    else:
        precedent["status"], precedent["text_id"] = "none_retrieved", "none_retrieved"
    return precedent


def precision_recall(pairs: list[tuple[bool, bool]]) -> tuple[int, int, int, Optional[float], Optional[float]]:
    """(true positives, false positives, false negatives, precision, recall) from (truth, predicted) pairs; a ratio with no denominator is None."""
    tp = sum(1 for truth, predicted in pairs if truth and predicted)
    fp = sum(1 for truth, predicted in pairs if not truth and predicted)
    fn = sum(1 for truth, predicted in pairs if truth and not predicted)
    return tp, fp, fn, (tp / (tp + fp) if tp + fp else None), (tp / (tp + fn) if tp + fn else None)


__all__ = [
    "PrecedentFixture",
    "PrecedentSource",
    "PubmedRecord",
    "PubmedResult",
    "RegistryRecord",
    "RegistryResult",
    "ReplayPrecedentSource",
    "SourceError",
    "build_ladder",
    "classify",
    "oligonucleotide_rows",
    "precision_recall",
    "row_precedent",
    "technology_classes",
]
