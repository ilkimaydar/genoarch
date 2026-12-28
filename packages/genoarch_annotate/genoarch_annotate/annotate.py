"""Annotation records (S03 sections 2, 4.1 and 4.3): every field carries its source, version and as-of date.

A record is a list of `AnnotationField`s for one variant. The contract views `vep`, `freq` and `clinvar` of S03Output are built from the same fields, so the two
cannot disagree. Field names for constraint (`pli`, `loeuf`) are this package's picks (UNVERIFIED: S03 names no constraint field); the other names are S03
section 2.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from .sources import SourceStamp

# S03 section 4.2 pin rule ("Pathogenic or Likely pathogenic")
PIN_CLASSES: Tuple[str, ...] = ("Pathogenic", "Likely pathogenic", "Pathogenic/Likely pathogenic")
PIN_MIN_STARS = 2  # S03 section 4.2: at least 2 stars

# S03 section 4.3: 4 practice guideline, 3 expert panel, 2 multiple submitters without conflict, 1 criteria provided (one submitter or conflicts), 0 otherwise.
# The review-status wording below is from memory of ClinVar's vocabulary, except "criteria provided, single submitter", which the S03 fixture uses: UNVERIFIED.
_STARS_BY_STATUS: Dict[str, int] = {
    "practice guideline": 4,
    "reviewed by expert panel": 3,
    "criteria provided, multiple submitters, no conflicts": 2,
    "criteria provided, single submitter": 1,
    "criteria provided, conflicting classifications": 1,
    "criteria provided, conflicting interpretations": 1,
}


def stars_from_review_status(review_status: str) -> int:
    """ClinVar stars from the review-status text (S03 section 4.3). An unknown wording is 0 stars, never a guess upward."""
    return _STARS_BY_STATUS.get(review_status.strip().lower(), 0)


def is_pinned(clinvar: Optional[Mapping[str, Any]]) -> bool:
    """The pin rule of S03 section 4.2: Pathogenic or Likely pathogenic with at least two stars is never removed on frequency alone."""
    if not clinvar:
        return False
    return str(clinvar.get("class")) in PIN_CLASSES and int(clinvar.get("stars", 0)) >= PIN_MIN_STARS


@dataclass(frozen=True)
class AnnotationField:
    """One value with where it came from. `as_of_status` is exact, approximate or retrieval_date (no as-of date was requested)."""

    name: str
    value: Any
    source: str
    version: str
    as_of: str
    as_of_status: str

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "value": self.value, "source": self.source, "version": self.version, "as_of": self.as_of, "as_of_status": self.as_of_status}


def _field(name: str, value: Any, stamp: SourceStamp) -> AnnotationField:
    return AnnotationField(name, value, stamp.name, stamp.version, stamp.as_of, stamp.as_of_status)


def pick_transcript(record: Mapping[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """The primary consequence block of a VEP record: the MANE Select transcript's (S03 section 4.1), else the first, with a flag.

    Accepts the flat shape of the S03 synthetic fixture (gene_symbol, transcript_id, mane_select, consequence_terms, impact, hgvsc, hgvsp) or the live-
    like shape
    with `transcript_consequences[]`. The most severe consequence is kept too.
    """
    flags: List[str] = []
    if "transcript_consequences" in record:
        rows = list(record["transcript_consequences"])
        chosen = next((row for row in rows if row.get("mane_select")), None)
        if chosen is None and rows:
            chosen = rows[0]
            flags.append("no_mane_select")
        block = dict(chosen or {})
        block.setdefault("most_severe_consequence", record.get("most_severe_consequence"))
    else:
        block = dict(record)
    terms = block.get("consequence_terms") or []
    return {
        "gene": block.get("gene_symbol"),
        "mane_select": block.get("mane_select"),
        "consequence": terms[0] if terms else None,
        "impact": block.get("impact"),
        "hgvsc": block.get("hgvsc"),
        "hgvsp": block.get("hgvsp"),
        "most_severe_consequence": block.get("most_severe_consequence") or (terms[0] if terms else None),
    }, flags


def vep_fields(record: Mapping[str, Any], stamp: SourceStamp) -> Tuple[List[AnnotationField], Dict[str, Any], List[str]]:
    """Fields and the contract `vep` view for one VEP record."""
    view, flags = pick_transcript(record)
    names = ("gene", "mane_select", "consequence", "impact", "hgvsc", "hgvsp", "most_severe_consequence")
    return [_field("vep." + name, view[name], stamp) for name in names], view, flags


def clinvar_view(record: Mapping[str, Any]) -> Dict[str, Any]:
    """The contract `clinvar` block (vcv, class, review_status, stars, last_evaluated, pinned)."""
    stars = int(record["stars"]) if record.get("stars") is not None else stars_from_review_status(str(record.get("review_status", "")))
    view = {
        "vcv": record.get("vcv"),
        "class": record.get("class"),
        "review_status": record.get("review_status"),
        "stars": stars,
        "last_evaluated": record.get("last_evaluated"),
    }
    view["pinned"] = is_pinned(view)
    return view


def clinvar_fields(view: Mapping[str, Any], stamp: SourceStamp) -> List[AnnotationField]:
    return [_field("clinvar." + name, view[name], stamp) for name in ("vcv", "class", "review_status", "stars", "last_evaluated", "pinned")]


def counts_field(counts: Mapping[str, Tuple[int, int]], stamp: SourceStamp) -> AnnotationField:
    return _field("gnomad.counts_ac_an_by_group", {group: [ac, an] for group, (ac, an) in sorted(counts.items())}, stamp)


def constraint_fields(record: Optional[Mapping[str, Any]], stamp: Optional[SourceStamp]) -> List[AnnotationField]:
    """Gene-level constraint (UNVERIFIED field names pli and loeuf). No record or no stamp gives no fields (nothing is invented)."""
    if not record or stamp is None:
        return []
    return [_field("constraint." + name, record.get(name), stamp) for name in ("pli", "loeuf") if name in record]


def derived_field(name: str, value: Any, stamp: SourceStamp) -> AnnotationField:
    """A field this package computes from a source (the frequency state): it carries the stamp of the data it was computed from."""
    return _field(name, value, stamp)


def parse_counts(record: Optional[Mapping[str, Any]]) -> Dict[str, Tuple[int, int]]:
    """gnomAD counts from a fixture record `{group: [ac, an]}`. Malformed rows are skipped (a skipped group counts as AN 0 in the rule)."""
    counts: Dict[str, Tuple[int, int]] = {}
    for group, pair in (record or {}).items():
        if (
            isinstance(pair, (list, tuple))
            and len(pair) == 2
            and all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in pair)
            and pair[0] <= pair[1]
        ):
            counts[str(group)] = (pair[0], pair[1])
    return counts


def fields_to_dicts(fields: Iterable[AnnotationField]) -> List[Dict[str, Any]]:
    return [item.to_dict() for item in fields]
