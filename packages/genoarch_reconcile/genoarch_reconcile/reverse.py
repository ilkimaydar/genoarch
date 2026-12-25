"""5a reverse phenotyping: for a hypothesis S05 returns, which features does its disease predict that the record never mentions?

The output is a checklist for a person to examine. It generates hypotheses only: a feature that is not recorded is `unexamined`, never absent, and
nothing here produces points, a score for or against the disease, or a verdict (SB5 sections 1, 4 and 12). The order is by shrunk annotated
frequency; information content is not used for ordering (SB5 section 4, 5a item 4).
"""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Optional

from . import constants as C
from .models_sb5 import AnnRow, ChecklistItem, Interval, S5aInput, S5aOutput
from .ontology import OntologyView
from .reconcile import _slot

_FRACTION = re.compile(r"(\d+)\s*/\s*(\d+)")
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")

MSG_SPARSE = ("The annotation for {disease} lists only {n} distinct features, fewer than the {k} needed for a checklist, so no list is shown. "
              "Evidence that could help: features from a published case series for this disease, entered by you and labelled user-supplied.")  # SB5 section 5


def parse_frequency(raw: str) -> Optional[tuple[str, float, int, int]]:
    """(kind, value, numerator, denominator) for a ratio, a percent or an HPO frequency class id; None for blank or unreadable text."""
    s = (raw or "").strip()
    if not s:
        return None
    m = _FRACTION.fullmatch(s)
    if m and int(m[2]) > 0:
        return ("fraction", min(1.0, int(m[1]) / int(m[2])), int(m[1]), int(m[2]))
    m = _PERCENT.fullmatch(s)
    if m:
        return ("percent", min(1.0, float(m[1]) / 100), 0, 0)
    if s in C.FREQUENCY_CLASS_MIDPOINTS:
        return ("class", C.FREQUENCY_CLASS_MIDPOINTS[s], 0, 0)
    return None


def shrunk_frequency(rows: Sequence[AnnRow]) -> tuple[float, str, Optional[int]]:
    """(p_recorded, basis, n_obs) for the rows of one term (SB5 section 4, 5a item 4): Laplace (n+1)/(m+2) over pooled ratio rows, class midpoints,
    0.5 when unknown. Ratio rows beside class or percent rows: the largest raw value (the SB5 worked example gives 0.55 for 11/20 beside a class row)."""
    obs = [o for o in (parse_frequency(r.frequency) for r in rows) if o is not None]
    if not obs:
        return C.UNKNOWN_FREQUENCY, "unknown_half", None
    ratios = [o for o in obs if o[0] == "fraction"]
    if len(ratios) == len(obs):
        n, m = sum(o[2] for o in ratios), sum(o[3] for o in ratios)
        return (n + 1) / (m + 2), "ratio_laplace", m
    if ratios:
        return max(o[1] for o in obs), "max_mixed", sum(o[3] for o in ratios)
    return max(o[1] for o in obs), "class_or_percent", None


def build_checklist(inp: S5aInput, ontology: OntologyView, *, hosted_copy: bool = False) -> S5aOutput:
    """The 5a checklist for one hypothesis. `hosted_copy=True` drops IEA rows whatever `iea_policy` says (SB5-D1 default for hosted artefacts)."""
    exclude_iea = inp.iea_policy == "exclude" or hosted_copy
    n_iea = 0
    dropped = 0
    by_term: dict[str, list[AnnRow]] = defaultdict(list)
    for r in inp.annotations:
        if r.qualifier == "NOT":
            continue  # annotated-absent rows are never counted (SB5 section 4, 5a item 2)
        if exclude_iea and r.evidence == "IEA":
            n_iea += 1
            continue
        current = ontology.resolve(r.hpo_id)
        if current is None:
            dropped += 1
            continue
        by_term[current].append(r)
    present, d1 = ontology.canonicalise(t.hpo_id for t in inp.recorded if t.status == "present")
    excluded, d2 = ontology.canonicalise(t.hpo_id for t in inp.recorded if t.status == "excluded")
    dropped += d1 + d2
    base = dict(hypothesis_rank=inp.hypothesis_rank, disease_id=inp.disease_id, annotation_release=inp.annotation_release, knowledge_asof=inp.knowledge_asof,
                n_annotated_terms=len(by_term), n_iea_rows_dropped=n_iea, n_terms_dropped=dropped)
    if len(by_term) < inp.min_terms:
        disease = _slot(inp.disease_id, "disease id from the input")
        return S5aOutput(abstained=True, code="ANNOTATION_SPARSE", message=MSG_SPARSE.format(disease=disease, n=len(by_term), k=inp.min_terms),
                         resolves_with=[{"action": "intake_item", "source": "5a", "quantity": "distinct terms"}, {"action": "reanalysis_later"}], **base)
    items = []
    for term, rows in by_term.items():
        p, basis, n_obs = shrunk_frequency(rows)
        status, by, note = _status(term, rows, present, excluded, ontology, inp.age_years)
        items.append(ChecklistItem(hpo_id=term, label=ontology.label(term), status=status, p_recorded=round(p, 4), frequency_basis=basis, n_obs=n_obs,
                                   n_rows=len(rows), evidence_codes=sorted({r.evidence for r in rows}), sources=sorted({r.source_db for r in rows}),
                                   by_record_term=by, onset_note=note))
    items.sort(key=lambda i: (C.STATUS_ORDER_5A[i.status], -i.p_recorded, i.hpo_id))
    w = {"matched": 0.0, "contradicted": 0.0, "unexamined": 0.0}
    for i in items:
        if i.status == "matched":
            w["matched"] += i.p_recorded
        elif i.status == "contradicted":
            w["contradicted"] += i.p_recorded
        elif i.status in ("unexamined", "refinement"):
            w["unexamined"] += i.p_recorded
    total = sum(w.values())
    cons = Interval(lo=round(w["matched"] / total, 4), hi=round((w["matched"] + w["unexamined"]) / total, 4)) if total > 0 else Interval(lo=None, hi=None)
    annotated = set(by_term)
    unannotated = sorted(q for q in present if not any(q in ontology.ancestors(t) or t in ontology.ancestors(q) for t in annotated))
    return S5aOutput(abstained=False, checklist=items, weights={k: round(v, 4) for k, v in w.items()}, consistency=cons,
                     recorded_not_annotated=unannotated, **base)


def _status(term: str, rows: Sequence[AnnRow], present: Sequence[str], excluded: Sequence[str], ont: OntologyView,
            age_years: Optional[float]) -> tuple[str, Optional[str], Optional[str]]:
    """The true-path rule of SB5 section 4 (5a item 3): a record term at or below the annotated term matches; an excluded term at or above it
    contradicts; only a more general present term is a refinement; both match and contradiction is a record conflict, left to S01."""
    below = [q for q in present if term in ont.ancestors(q)]
    above = [e for e in excluded if e in ont.ancestors(term)]
    more_general = [q for q in present if q in ont.ancestors(term) and q != term]

    def most_specific(xs: Sequence[str]) -> str:
        return sorted(xs, key=lambda x: (-len(ont.ancestors(x)), x))[0]

    if below and above:
        return "record_conflict", most_specific(above), None
    if below:
        return "matched", term if term in below else most_specific(below), None
    if above:
        return "contradicted", most_specific(above), None
    if more_general:
        return "refinement", most_specific(more_general), None
    onset = next((r.onset for r in rows if r.onset), None)
    lower = C.ONSET_LOWER_YEARS.get(onset) if onset else None
    if lower is not None and age_years is not None and age_years < lower:
        return "not_yet_expected", None, f"annotated onset {ont.label(onset)} (from {lower:g} y); recorded age {age_years:g} y"
    return "unexamined", None, None
