"""The registry-landscape block and the information-level regulatory map, as data (S15 sections 4.6 and 4.7).

* ``build_trial_landscape`` turns a ClinicalTrials.gov-shaped snapshot into the landscape block: queries hold gene symbols and condition terms
  only (never case data), rows first posted after the as-of date are dropped and counted, and each row carries ``mechanism_relation`` against S09's
  set. The relation is a landscape signal, never an eligibility statement. Registry text is ``Quoted``; contacts, sites and eligibility text are
  not copied (the models have no such field).
* ``build_regulatory_map`` turns the dated regulatory table into map rows: instrument, own-words summary, URLs, ``read_on``, ``recorded_at``,
  effective dates, ``verified`` and ``signed_off``, with ``age_days``. Rows recorded after the as-of date are hidden, which reproduces what the platform
  knew, not when a rule took effect, so both dates are stored (S15 section 6). Jurisdiction and date are mandatory on every row.
"""

from __future__ import annotations

from datetime import date
from typing import Mapping, Optional, Sequence

from .builders import measured, quoted, relation_for_study
from .dossier import OrphanDesignations, RegRow, RegulatoryMap, SeedId, Study, TrialLandscape
from .inputs import CtgovSnapshot, RegulatoryTable
from .keys import digest


def build_trial_landscape(
    snapshot: Optional[CtgovSnapshot],
    asof: date,
    run_date: date,
    s09_set: Optional[Sequence[str]] = None,
    seed_ids: Sequence[str] = (),
    s09_by_gene: Optional[Mapping[str, Sequence[str]]] = None,
) -> TrialLandscape:
    """The registry landscape for one case. With no snapshot (``trial_lookup`` off) the section says "not queried" and holds no row."""
    if snapshot is None:
        return TrialLandscape(status="not_queried", registry="clinicaltrials.gov", mode="off", query={})
    pin = f"pin:{snapshot.pin_id}"
    prov = [snapshot.prov_event] if snapshot.prov_event else [pin]
    kept = [s for s in sorted(snapshot.studies, key=lambda s: s.id) if s.first_posted <= asof]
    studies = []
    for s in kept:
        source = f"{snapshot.registry}:{s.id}"
        studies.append(
            Study(
                registry=snapshot.registry,
                id=s.id,
                title=quoted(s.title, source + "#title", snapshot.retrieved_at),
                status=s.status,
                phase=s.phase,
                conditions=[quoted(c, source + "#condition", snapshot.retrieved_at) for c in s.conditions],
                interventions=[quoted(i, source + "#intervention", snapshot.retrieved_at) for i in s.interventions],
                study_type=s.study_type,
                enrollment=measured(s.enrollment, "participants", prov, "reported_by_source") if s.enrollment is not None else None,
                enrollment_type=s.enrollment_type,
                status_verified_date=s.status_verified_date,
                first_posted=s.first_posted,
                last_update_posted=s.last_update_posted,
                matched_gene=s.matched_gene,
                mechanism_relation=relation_for_study(s, (s09_by_gene or {}).get(s.matched_gene or "", s09_set)),
            )
        )  # type: ignore[arg-type]
    returned = {s.id for s in snapshot.studies}
    seeds = [SeedId(id=i, in_snapshot=i in returned) for i in sorted(set(seed_ids))]
    total = snapshot.n_total if snapshot.n_total is not None else len(snapshot.studies)
    return TrialLandscape(
        status="queried",
        registry=snapshot.registry,
        mode=snapshot.mode,
        query=snapshot.query,
        query_sha256=digest(snapshot.query),
        retrieved_at=snapshot.retrieved_at,
        pin_id=snapshot.pin_id,
        api_docs_verified=snapshot.api_docs_verified,
        n_total=measured(total, "studies", prov, "reported_by_source"),
        n_returned=measured(len(snapshot.studies), "studies", prov, "reported_by_source"),
        excluded_by_asof=measured(len(snapshot.studies) - len(kept), "studies", prov, "derived"),
        truncated=snapshot.truncated,
        as_of_exactness="existence_only" if asof < run_date else "current",
        studies=studies,
        s11_seed_ids=seeds,
    )


def build_regulatory_map(table: RegulatoryTable, asof: date, run_date: date) -> RegulatoryMap:
    """The dated, information-level regulatory map. Rows recorded after ``asof`` are hidden; ``age_days`` counts from the reading date to the run date."""
    rows = []
    for tr in sorted(table.rows, key=lambda r: r.id):
        if tr.recorded_at > asof:
            continue
        rows.append(
            RegRow(
                id=tr.id,
                jurisdiction=tr.jurisdiction,
                instrument=tr.instrument,
                kind=tr.kind,
                status=tr.status,
                summary=tr.summary,
                source_urls=tr.source_urls,
                source_kind=tr.source_kind,
                retrieved_at=tr.retrieved_at,
                read_on=tr.read_on,
                content_current=tr.content_current,
                effective_from=tr.effective_from,
                effective_to=tr.effective_to,
                recorded_at=tr.recorded_at,
                verified=tr.verified,
                caveats=tr.caveats,
                signed_off=tr.review.signed_off,
                age_days=measured((run_date - tr.read_on).days, "days", [f"reg:{tr.id}"], "derived"),
            )
        )
    return RegulatoryMap(table_version=table.table_version, rows=rows)


def orphan_designations_not_queried() -> OrphanDesignations:
    """v1 does not query the FDA orphan database or EMA registers; their format and terms are unread (S15 section 3, task 10)."""
    return OrphanDesignations(status="not_queried")
