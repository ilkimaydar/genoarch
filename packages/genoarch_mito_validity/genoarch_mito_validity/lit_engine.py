"""Sub-step 4d: literature retrieval and triage as a reading list with candidate labels, never points (SB3 sections 2, 4d, 5, 6, 7; backlog SB3-11 to SB3-14).

The case phenotype never enters a request: queries hold a gene and at most one variant name. Records are fetched, checked against the as-of date
(index date first), given a status from their notices, and ordered lexicographically with no weights: status, match route, design, open access, local overlap,
first index date. Candidate labels and counts are `unconfirmed` pointers; acceptance happens in step 4g. Text inside a record is data: it is matched, never run.
"""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .common import RUO_NOTICE, Abstention, digest_of, dump, make_abstention, parse_date
from .lit_match import build_groups, candidate_codes, extract_counts, find_forms, infer_design, local_overlap, variant_forms
from .lit_models import (
    CandidateOut,
    CountOut,
    LiteratureRecord,
    LiteratureSource,
    MatchOut,
    QueryOut,
    ReadingItem,
    RecordOut,
    S4dInput,
    S4dOutput,
    SourceQuery,
    SourceResult,
    Target,
    UpdateNotice,
)

STATUS_RANK = {"clear": 0, "corrected": 1, "unchecked": 2, "retracted": 3}
MATCH_RANK = {"fulltext_results": 0, "abstract": 1, "gene_only": 2}
DESIGN_RANK = {"case_report": 0, "cohort": 0, "functional": 0, "review": 1}
CORRECTION_TYPES = ("correction", "erratum", "addendum")
LEVEL_ORDER = {"E0": 0, "E1": 1, "E2": 2, "E3": 3}
DEFAULT_STATUS_BUDGET = 200  # SB3 section 9: up to 200 Crossref lookups
StatusLookup = Callable[[str], Optional[Sequence[UpdateNotice]]]


class RateLimited(Exception):
    """Raised by a source that was told to slow down (HTTP 429 in a live client); `RetryingSource` backs off and retries."""


# ----------------------------------------------------------------------------- sources
class FunctionSource:
    """A source made from a function `fn(query) -> records`; the synthetic stand-in used by the tests and the worked example."""

    def __init__(self, name: str, fn: Callable[[SourceQuery], Sequence[LiteratureRecord]]) -> None:
        self.name = name
        self._fn = fn

    def search(self, query: SourceQuery) -> SourceResult:
        """Return the function's records for the query."""
        records = tuple(self._fn(query))
        return SourceResult(ok=True, records=records, total=len(records))


class RetryingSource:
    """Wraps a source: on `RateLimited` waits 2, 4, 8, 16 and 16 seconds (the common brief's back-off, at most 5 retries) through an injected `sleep`."""

    def __init__(self, inner: LiteratureSource, sleep: Callable[[float], None], max_retries: int = 5) -> None:
        self.name = inner.name
        self._inner = inner
        self._sleep = sleep
        self._max = max_retries

    def search(self, query: SourceQuery) -> SourceResult:
        """Search with back-off; a source that stays rate limited answers `ok=False`."""
        for attempt in range(self._max + 1):
            try:
                return self._inner.search(query)
            except RateLimited:
                if attempt == self._max:
                    break
                self._sleep(float(min(2 * 2**attempt, 16)))
        return SourceResult(ok=False)


class CachedSource:
    """Wraps a source with an in-memory cache keyed by the query text hash. A source that is down gets its last good answer, marked `cached`."""

    def __init__(self, inner: LiteratureSource) -> None:
        self.name = inner.name
        self._inner = inner
        self._store: Dict[str, SourceResult] = {}

    def search(self, query: SourceQuery) -> SourceResult:
        """Return a fresh answer when the source is up, else the stored one (partial), else the failure."""
        key = query_digest(query.text)
        result = self._inner.search(query)
        if result.ok:
            self._store[key] = result
            return result
        if key in self._store:
            return SourceResult(ok=True, records=self._store[key].records, total=self._store[key].total, cached=True)
        return result


# ----------------------------------------------------------------------------- rules (same rules as the SB3 example checks)
def query_text(target: Target, with_variant: bool) -> str:
    """The request text: gene and, when allowed, one variant name. The case phenotype is never part of it (SB3 section 4d)."""
    variant = target.variant.text if (with_variant and target.variant) else ""
    return f"gene={target.gene};variant={variant}"


def query_digest(text: str) -> str:
    """SHA-256 of the query text, the value the egress ledger keeps."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def asof_eligible(first_pub: str, first_index: str, as_of: Optional[date]) -> str:
    """`eligible` when both dates are on or before the as-of date, index date first (SB3 section 4d); with no as-of date every record is eligible."""
    if as_of is None:
        return "eligible"
    if parse_date(first_index) > as_of:
        return "excluded:FUTURE_INDEX"
    if parse_date(first_pub) > as_of:
        return "excluded:FUTURE_PUBLICATION"
    return "eligible"


def record_status(updated_by: Sequence[UpdateNotice], pubtypes: Sequence[str], as_of: Optional[date] = None, lookup_ok: bool = True) -> str:
    """clear, corrected, retracted or unchecked. A failed lookup is `unchecked`, never `clear`. In a replay a notice dated after the as-of date is not applied,
    and the undated `Retracted Publication` type is applied only when there is no as-of date (it cannot be placed in time)."""
    if not lookup_ok:
        return "unchecked"
    for notice in updated_by:
        if notice.type == "retraction" and (as_of is None or parse_date(notice.date) <= as_of):
            return "retracted"
    if as_of is None and "Retracted Publication" in pubtypes:
        return "retracted"
    if any(n.type in CORRECTION_TYPES for n in updated_by):
        return "corrected"
    return "clear"


def triage_key(status: str, basis: str, design: str, oa: bool, overlap: float, first_index: str, record_id: str) -> Tuple[Any, ...]:
    """Lexicographic order, no weights: status, match basis, design (case report, cohort, functional first), open access, overlap, index date; id last."""
    return (STATUS_RANK[status], MATCH_RANK[basis], DESIGN_RANK.get(design, 2), 0 if oa else 1, -overlap, first_index, record_id)


def _decide_egress(target: Target, inp: S4dInput) -> Tuple[Optional[str], Optional[str]]:
    """(allowed level, refusal code). E2 needs params.egress E2, a consent with a ledger id and a ceiling of E2 or above; E1 needs a ceiling of at least E1."""
    ceiling = LEVEL_ORDER[inp.cgr_ceiling] if inp.cgr_ceiling else None
    if ceiling is not None and ceiling < 1:
        return None, "LIT_EGRESS_CEILING"
    if target.variant is None:
        return "E1", None
    if inp.params.egress == "E2" and inp.egress_consent is not None and ceiling is not None and ceiling >= 2:
        return "E2", None
    return "E1", "LIT_EGRESS_DECLINED"


# ----------------------------------------------------------------------------- the stage
def run_4d(
    inp: S4dInput,
    source: LiteratureSource,
    *,
    status_lookup: Optional[StatusLookup] = None,
    status_budget: int = DEFAULT_STATUS_BUDGET,
) -> S4dOutput:
    """Retrieve, check and order records for the targets. Pure apart from the injected source and lookup. Unknown shows as unchecked, never as clear."""
    as_of = parse_date(inp.as_of, "as_of") if inp.as_of else None
    abstentions: List[Abstention] = []
    queries: List[QueryOut] = []
    merged: Dict[str, LiteratureRecord] = {}
    forms_by_record: Dict[str, Set[str]] = {}
    target_forms: List[Tuple[Target, List[str]]] = []
    down = False
    for target in inp.targets:
        level, refusal = _decide_egress(target, inp)
        if level is None:
            abstentions.append(
                make_abstention(
                    "LIT_EGRESS_CEILING", "The case governance ceiling allows no literature query, so none was sent.", "raise_ceiling", subject=target.gene
                )
            )
            continue
        if refusal == "LIT_EGRESS_DECLINED":
            abstentions.append(
                make_abstention(
                    "LIT_EGRESS_DECLINED", "Variant-level searching was not consented to; gene-level results are shown.", "give_consent", subject=target.gene
                )
            )
        with_variant = level == "E2"
        text = query_text(target, with_variant)
        query = SourceQuery(gene=target.gene, variant=target.variant.text if with_variant and target.variant else None, text=text, egress=level)
        queries.append(
            QueryOut(
                egress=level,
                source=source.name,
                text_sha256=query_digest(text),
                ledger_id=inp.egress_consent.ledger_id if with_variant and inp.egress_consent else None,
            )
        )
        result = source.search(query)
        if not result.ok:
            down = True
            continue
        forms = variant_forms(target.variant.text) if (with_variant and target.variant) else []
        target_forms.append((target, forms))
        for record in result.records:
            merged.setdefault(record.id, record)
            hits = find_forms(record.text, forms)
            forms_by_record.setdefault(record.id, set()).update(hits)
    if down:
        abstentions.append(make_abstention("LIT_SOURCE_DOWN", "A literature source did not answer; results are partial.", "retry_later"))
    all_ids = list(merged)
    truncation: Optional[Dict[str, int]] = None
    if len(all_ids) > inp.params.max_records:
        truncation = {"max_records": inp.params.max_records, "hits": len(all_ids), "kept": inp.params.max_records}
        all_ids = all_ids[: inp.params.max_records]

    eligible: List[LiteratureRecord] = []
    excluded: Dict[str, str] = {}
    for rid in all_ids:
        record = merged[rid]
        verdict = asof_eligible(record.first_pub, record.first_index, as_of)
        if verdict == "eligible":
            eligible.append(record)
        else:
            excluded[rid] = verdict
    groups = build_groups({r.id: (r.group, r.version_of) for r in eligible})
    overlaps = {r.id: (local_overlap(inp.local_hpo, r.hpo_ids) if inp.local_hpo else 0.0) for r in eligible}
    designs = {r.id: (r.design or infer_design(r.pubtypes, r.text)) for r in eligible}
    bases = {r.id: (r.match_basis or ("abstract" if forms_by_record.get(r.id) else "gene_only")) for r in eligible}
    notices: Dict[str, Sequence[UpdateNotice]] = {r.id: r.updated_by for r in eligible}
    ok_flags: Dict[str, bool] = {r.id: r.lookup_ok for r in eligible}
    if status_lookup is not None:
        pre_order = sorted(eligible, key=lambda r: triage_key("clear", bases[r.id], designs[r.id], r.oa, overlaps[r.id], r.first_index, r.id))
        for position, record in enumerate(pre_order):
            if position >= status_budget or record.doi is None:
                ok_flags[record.id] = False
                continue
            looked = status_lookup(record.doi)
            if looked is None:
                ok_flags[record.id] = False
            else:
                notices[record.id], ok_flags[record.id] = tuple(looked), True
    statuses = {r.id: record_status(notices[r.id], r.pubtypes, as_of, ok_flags[r.id]) for r in eligible}

    out_records: List[RecordOut] = []
    group_members: Dict[str, List[str]] = {}
    group_best: Dict[str, int] = {}
    for rid in all_ids:
        if rid in excluded:
            out_records.append(RecordOut(id=rid, asof=excluded[rid]))
            continue
        record = merged[rid]
        found = sorted(forms_by_record.get(rid, set()))
        counts = extract_counts(record.text) if statuses[rid] != "retracted" else []
        codes = candidate_codes(designs[rid], found, counts, record.text) if statuses[rid] != "retracted" else []
        label = groups.get(rid)
        if label is not None:
            group_members.setdefault(label, []).append(rid)
            if counts:
                group_best[label] = max(group_best.get(label, 0), max(int(c["n"]) for c in counts))
        out_records.append(
            RecordOut(
                id=rid,
                doi=record.doi,
                first_index=record.first_index,
                first_pub=record.first_pub,
                asof="eligible",
                oa=record.oa,
                status=statuses[rid],
                match=MatchOut(basis=bases[rid], forms=tuple(found)),
                design=designs[rid],
                candidates=tuple(CandidateOut(code=c) for c in codes),
                counts=tuple(CountOut(**c) for c in counts),
                group=label,
                overlap=overlaps[rid] if inp.local_hpo else None,
            )
        )
    ranked = sorted(eligible, key=lambda r: triage_key(statuses[r.id], bases[r.id], designs[r.id], r.oa, overlaps[r.id], r.first_index, r.id))
    reading = tuple(
        ReadingItem(
            id=r.id,
            rank=index,
            reasons=(
                f"status:{statuses[r.id]}",
                f"match:{bases[r.id]}",
                f"design:{designs[r.id]}",
                "open_access" if r.oa else "not_open_access",
                f"overlap:{overlaps[r.id]:.2f}" if inp.local_hpo else "overlap:not_computed",
                f"first_index:{r.first_index}",
            ),
        )
        for index, r in enumerate(ranked, start=1)
    )
    for target, forms in target_forms:
        if target.variant is not None and forms and not any(forms_by_record.get(r.id) for r in eligible):
            when = inp.as_of or "the date of this run"
            abstentions.append(
                make_abstention(
                    "LIT_NO_MATCH",
                    f"No indexed publication matched {target.variant.text} by {when}. "
                    "Unindexed or non-standard names can hide reports; this is not evidence of absence.",
                    "supply_pmid_or_doi",
                    "try_other_nomenclature",
                    subject=target.gene,
                )
            )
    group_rows = tuple({"group": g, "members": sorted(m), "count": group_best.get(g)} for g, m in sorted(group_members.items()))
    candidates = [{"id": o.id, "codes": [c.code for c in o.candidates], "counts_status": "unconfirmed"} for o in out_records if o.candidates]
    handoffs = {"to_4g": {"candidates": candidates}, "to_S08": {"accepted": [], "note": "candidates enter S08 only after a person accepts them in 4g"}}
    verdict = "abstained" if (not queries) else ("partial" if abstentions or truncation else "complete")
    fields: Dict[str, Any] = {
        "verdict": verdict,
        "abstentions": tuple(abstentions),
        "resources": {"source": source.name, "retrieval": "injected", "status_checks": "lookup" if status_lookup is not None else "record"},
        "queries": tuple(queries),
        "records": tuple(out_records),
        "reading_list": reading,
        "groups": group_rows,
        "handoffs": handoffs,
        "truncation": truncation,
        "notice": RUO_NOTICE,
    }
    body = dump(S4dOutput(output_digest="0" * 64, **fields))
    del body["output_digest"]
    return S4dOutput(output_digest=digest_of(body), **fields)


def egress_log(output: S4dOutput) -> List[Mapping[str, Any]]:
    """The ledger rows of a run as plain dictionaries (level, source, query hash, ledger id), for the A8 check that no request held E3 content."""
    return [dump(q) for q in output.queries]
