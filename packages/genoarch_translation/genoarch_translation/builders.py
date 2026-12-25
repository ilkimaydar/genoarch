"""The six SB12 block builders (15b to 15g) and the 15g plan gate. Offline and deterministic: no network, clock, random value or language model.

Each builder reads pinned inputs (``inputs.py``) and returns a validated block model (``models.py``). The run date comes from the case
(``BlockCase.run_at``), never from a clock. Every number is a ``Measured``; every registry, patent or funder text is a ``Quoted``; lists are
ordered by a stable key (id or normalised text), never by count or score; counts are lower bounds (SB12 section 4.1 item 5).

Rules marked "my pick" in the spec (staleness at 90 days, stale forecast at 365 days, the five patent candidates, the summary rule of 15d) are
the spec author's choices, not published rules. Nothing here is a clinical, regulatory or legal rule.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from html import unescape
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import texts
from .egress import Egress
from .inputs import (
    AllianceModels,
    AssayTable,
    BlockCase,
    CtgovSnapshot,
    CtgovStudy,
    GrantsResponse,
    PatentResponse,
    PopulationPinIn,
    ProgrammeCriteria,
    RegistrySources,
    RegulatoryTable,
)
from .keys import group_key, item_key, norm_text, normalise_measure
from .lint import Finding, lint_tree
from .models import (
    Abstention,
    AssayOption,
    Classification,
    Criterion,
    EndpointRow,
    HandoffBrief,
    Measured,
    MeasureGroup,
    MechanismIn,
    ModelOption,
    PopulationPin,
    PrecedentLink,
    PrevalenceBand,
    ProgrammeRow,
    Quoted,
    RegistryRow,
    ResourceRef,
    S15bOutput,
    S15cOutput,
    S15dOutput,
    S15eOutput,
    S15fOutput,
    S15gOutput,
    SourceRights,
    TableBasis,
)
from .vocab import COUNSEL_QUESTIONS, PATENT_CANDIDATES, STALE_AFTER_DAYS, STALE_FORECAST_DAYS

# SB12 section 3 and 4.7: licence of each resource database, as the licence register rows L02A-21 to -25 and audit G02-042 give them
# (UNVERIFIED where so marked)
LICENCE_BY_DB = {
    "MGI": "CC-BY-4.0",
    "ZFIN": "CC-BY-4.0",
    "FlyBase": "CC-BY-4.0",
    "WormBase": "UNVERIFIED",
    "RGD": "not_stated",
    "IMPC": "UNVERIFIED",
    "Alliance": "UNVERIFIED",
    "Cellosaurus": "UNVERIFIED",
    "hPSCreg": "not_stated",
}
VERTEBRATE = frozenset({"mouse", "rat", "zebrafish"})
CTGOV_STATE = {"RECRUITING": "recruiting", "ACTIVE_NOT_RECRUITING": "active", "COMPLETED": "completed"}
# Link-outs of 15b (SB12 4.2 step 6). URLs are as the specification's reference code carries them (audit G02-033);
# this package did not open the pages (UNVERIFIED).
PRECEDENT_LINKS: Tuple[Tuple[str, Optional[str]], ...] = (
    ("fda_surrogate_endpoint_resources", "https://www.fda.gov/drugs/development-resources/surrogate-endpoint-resources-drug-and-biologic-development"),
    ("fda_best_glossary", None),
    ("fda_biomarker_qualification", None),
    ("fda_rdea_pilot", "https://www.fda.gov/drugs/development-resources/rare-disease-endpoint-advancement-pilot-program"),
    (
        "fda_pfdd_coa_guidance",
        "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/"
        "patient-focused-drug-development-selecting-developing-or-modifying-fit-purpose-clinical-outcome",
    ),
    ("comet_database", None),
)
EXAMPLE_LINK_HOST = "https://example.invalid"  # reserved domain: real page patterns of the registries were not verified (UNVERIFIED)
MECHANISM_TERMS = {"gain_of_function": "GoF", "loss_of_function": "LoF", "dominant_negative": "DN"}


class UnsignedRowsRefused(PermissionError):
    """``S15-REFUSE-UNSIGNED``: a partner-share dossier may not include unsigned regulatory rows (SB12 section 5). Nothing is produced."""

    def __init__(self, n: int) -> None:
        super().__init__(texts.SB12_REFUSALS["S15-REFUSE-UNSIGNED"].format(n=n))
        self.n = n


class PlanRefused(ValueError):
    """``S15G-REFUSE-LINT``: the plan holds a quantity, a procedure or a sequence. Carries the finding (pointer and rule id), never the text."""

    def __init__(self, finding: Finding) -> None:
        super().__init__(texts.SB12_REFUSALS["S15G-REFUSE-LINT"].format(pointer=finding.pointer, rule=finding.rule))
        self.finding = finding


class AggregateOutputRefused(ValueError):
    """An outcome row without an NCT id cannot carry provenance (SB12 section 7: aggregate-mode wrapper output is refused)."""


# ---------------------------------------------------------------- shared pieces
def measured(value: float, unit: str, prov: Sequence[str], label: str) -> Measured:
    return Measured(value=value, unit=unit, prov=list(prov), label=label)  # type: ignore[arg-type]


def quoted(text: str, source: str, retrieved_at: datetime) -> Quoted:
    """Registry, patent or funder text as retrieved: normalised and cut at 500 characters (``truncated`` says so)."""
    clean = norm_text(text)
    return Quoted(text=norm_text(clean[:500]), source=source, retrieved_at=retrieved_at, truncated=len(clean) > 500)


def abstention(code: str, **slots: object) -> Abstention:
    return Abstention(code=code, message=texts.abstention_message(code, **slots), resolves_with=list(texts.abstention_resolves_with(code)))  # type: ignore[arg-type]


def _base(
    case: BlockCase,
    pins: List[int],
    fixed: List[str],
    unverified: List[str],
    status: str,
    abstentions: List[Abstention],
    outbound: Optional[List[Any]] = None,
    guarantee: str = "none",
) -> Dict[str, Any]:
    return {
        "status": status,
        "research_use_only": True,
        "profile": case.profile,
        "knowledge_asof": case.knowledge_asof,
        "abstentions": abstentions,
        "unverified": unverified,
        "pins": pins,
        "fixed": fixed,
        "outbound_queries": outbound or [],
        "risk_ledger": {"guarantee": guarantee},
    }


def _exactness(case: BlockCase) -> str:
    return "existence_only" if case.knowledge_asof < case.run_date else "current"


def _count(n: int, unit: str, pin: str) -> Measured:
    return measured(n, unit, [pin], "derived")


def _search_payload(case: BlockCase) -> Dict[str, Any]:
    payload: Dict[str, Any] = {}
    if case.disease:
        payload["disease_term"] = case.disease.label
    if case.genes:
        payload["gene_symbol"] = [g.hgnc for g in case.genes]
    return payload


def mechanism_relation_for(terms: Sequence[str], s09_set: Optional[Sequence[str]]) -> str:
    """S15 section 4.6: a trial's stated mechanism class against S09's set. No set from S09 is ``not_comparable``; no stated class is ``not_stated``."""
    if not s09_set:
        return "not_comparable"
    stated = {MECHANISM_TERMS[t] for t in terms if t in MECHANISM_TERMS}
    if not stated:
        return "not_stated"
    return "consistent_with_s09_set" if stated & set(s09_set) else "inconsistent_with_s09_set"


def relation_for_study(study: CtgovStudy, s09_set: Optional[Sequence[str]]) -> str:
    """The relation the snapshot carries, else the one derived from the study's mechanism terms and S09's set."""
    if study.mechanism_relation:
        return study.mechanism_relation
    return mechanism_relation_for(study.mechanism_terms, s09_set)


def study_relation(study: CtgovStudy, case: BlockCase) -> str:
    return relation_for_study(study, case.s09.mechanism_set if case.s09 else None)


# ---------------------------------------------------------------- 15b: outcome-measure precedent (SB12 section 4.2)
def _empty_counts(unit: str, pin: str) -> Dict[str, Measured]:
    return {
        "n_trials_searched": _count(0, unit, pin),
        "n_trials_with_outcomes": _count(0, unit, pin),
        "n_trials_without_outcomes": _count(0, unit, pin),
        "excluded_by_asof": _count(0, unit, pin),
    }


def build_s15b(case: BlockCase, snapshot: Optional[CtgovSnapshot], *, lookup_mode: str = "snapshot", egress: Optional[Egress] = None) -> S15bOutput:
    """15b: which outcome measures earlier registered studies used, with the record behind each. Precedent, never a choice; classification is ``none`` in R1."""
    egress = egress or Egress()
    pin_id = case.pins.get("ctgov", 0)
    pin = f"pin:{pin_id}"
    unverified = [
        "UNVERIFIED:15b:api_outcome_field_names",
        "UNVERIFIED:15b:comet_terms_not_read",
        "UNVERIFIED:15b:fda_best_list_not_read",
        "UNVERIFIED:15b:classification_not_applied",
        "UNVERIFIED:15b:precedent_urls_not_opened",
    ]
    common = {"stage": "S15b", "rows": [], "groups": [], "as_of_exactness": "current", "links": [], **_empty_counts("trials", pin)}
    if lookup_mode == "off" or snapshot is None:
        return S15bOutput(**_base(case, [], ["endpoint_note"], unverified, "ABSTAINED", [abstention("S15B-LOOKUP_OFF")]), **common)
    if not case.disease:
        return S15bOutput(
            **_base(case, [], ["endpoint_note"], unverified, "ABSTAINED", [abstention("SB12-NO_DISEASE", block="the outcome-measure summary")]), **common
        )
    pin = f"pin:{snapshot.pin_id}"
    if any(not s.id for s in snapshot.studies):
        raise AggregateOutputRefused("an outcome row without an NCT id cannot carry provenance")
    studies = sorted(snapshot.studies, key=lambda s: s.id)
    kept = [s for s in studies if s.first_posted <= case.knowledge_asof]
    source = "clinicaltrials.gov"
    rows: List[EndpointRow] = []
    for study in kept:
        for outcome in study.outcomes:
            key = item_key(
                "S15b", study.id, f"outcome:{outcome.role}", normalise_measure(outcome.measure) + "|" + normalise_measure(outcome.time_frame or ""), "ctgov"
            )
            rows.append(
                EndpointRow(
                    item_key=key,
                    nct_id=study.id,
                    role=outcome.role,
                    measure=quoted(outcome.measure, f"{source}:{study.id}#outcome", snapshot.retrieved_at),
                    time_frame=quoted(outcome.time_frame, f"{source}:{study.id}#outcome", snapshot.retrieved_at) if outcome.time_frame else None,
                    classification=Classification(classified_by="none"),
                    mechanism_relation=study_relation(study, case),  # type: ignore[arg-type]
                    first_posted=study.first_posted,
                    status_verified_date=study.status_verified_date,
                    pin_id=snapshot.pin_id,
                )
            )
    grouped: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        entry = grouped.setdefault(normalise_measure(row.measure.text), {"label": row.measure, "ncts": set(), "primary": set()})
        entry["ncts"].add(row.nct_id)
        if row.role == "primary":
            entry["primary"].add(row.nct_id)
    groups = [
        MeasureGroup(
            group_key=group_key(text),
            label=g["label"],
            n_trials=_count(len(g["ncts"]), "trials", pin),
            n_primary=_count(len(g["primary"]), "trials", pin),
            nct_ids=sorted(g["ncts"]),
            lower_bound=True,
        )
        for text, g in sorted(grouped.items())
    ]
    with_outcomes = sum(1 for s in kept if s.outcomes)
    abstentions = [] if with_outcomes else [abstention("S15B-NO_COMPARABLE_STUDIES", disease=case.disease.label, date=case.knowledge_asof.isoformat())]
    outbound = [egress.send(_search_payload(case), source)]
    return S15bOutput(
        **_base(case, [snapshot.pin_id], ["endpoint_note"], unverified, "SUCCEEDED" if with_outcomes else "ABSTAINED", abstentions, outbound),
        stage="S15b",
        rows=rows,
        groups=groups,
        n_trials_searched=_count(len(studies), "trials", pin),
        n_trials_with_outcomes=_count(with_outcomes, "trials", pin),
        n_trials_without_outcomes=_count(len(kept) - with_outcomes, "trials", pin),
        excluded_by_asof=_count(len(studies) - len(kept), "trials", pin),
        as_of_exactness=_exactness(case),  # type: ignore[arg-type]
        links=[PrecedentLink(id=i, url=u, read_on=None, terms_state="not_read", state="link_out") for i, u in PRECEDENT_LINKS],
    )  # type: ignore[arg-type]


# ---------------------------------------------------------------- 15c: registries and natural history (SB12 section 4.3)
def _fields_unknown(state: str, enrollment: Optional[Measured], link: Optional[str], terms_state: str) -> List[str]:
    out = []
    if state == "unknown":
        out.append("state")
    if enrollment is None:
        out.append("enrollment")
    if not link:
        out.append("link")
    if terms_state == "not_read":
        out.append("access_terms")
    return out


def build_s15c(case: BlockCase, snapshot: Optional[CtgovSnapshot], sources: RegistrySources, *, egress: Optional[Egress] = None) -> S15cOutput:
    """15c: registries, natural-history studies and expert-centre networks, with what is unknown about each. No contact or eligibility field exists."""
    egress = egress or Egress()
    pin_id = case.pins.get("ctgov", 0)
    pin = f"pin:{pin_id}"
    unverified = [
        "UNVERIFIED:15c:orphadata_expert_centre_product",
        "UNVERIFIED:15c:ctgov_study_page_url_pattern",
        "UNVERIFIED:15c:rdca_dap_raadar_ejprd_terms_not_read",
    ]
    if not case.disease:
        zero = _count(0, "registries_and_studies", pin)
        return S15cOutput(
            **_base(case, [], ["registry_note"], unverified, "ABSTAINED", [abstention("SB12-NO_DISEASE", block="the registry list")]),
            stage="S15c",
            rows=[],
            n_candidates=zero,
            excluded_by_asof=zero,
            as_of_exactness="current",
        )
    disease_id, label = case.disease.id, case.disease.label
    rows: List[RegistryRow] = []
    excluded = 0
    if snapshot is not None:
        pin = f"pin:{snapshot.pin_id}"
        for study in sorted(snapshot.studies, key=lambda s: s.id):
            if study.study_type != "OBSERVATIONAL":
                continue
            if study.first_posted > case.knowledge_asof:
                excluded += 1
                continue
            enrollment = measured(study.enrollment, "participants", [pin], "reported_by_source") if study.enrollment is not None else None
            state = CTGOV_STATE.get(study.status, "unknown")
            link = f"{EXAMPLE_LINK_HOST}/ctgov/{study.id}"
            rows.append(
                RegistryRow(
                    item_key=item_key("S15c", disease_id, "registry:unclassified", f"ctgov:{study.id}", "ctgov_observational"),
                    registry_key=f"ctgov:{study.id}",
                    name=quoted(study.title, f"clinicaltrials.gov:{study.id}#title", snapshot.retrieved_at),
                    kind="unclassified",
                    origin="ctgov_observational",
                    disease_match="exact" if label in study.conditions else "unknown",
                    state=state,
                    enrollment=enrollment,  # type: ignore[arg-type]
                    access={"mode": "unknown", "terms_state": "not_read"},  # type: ignore[arg-type]
                    fields_unknown=_fields_unknown(state, enrollment, link, "not_read"),
                    first_posted=study.first_posted,
                    link=link,
                    pin_id=snapshot.pin_id,
                    retrieved_at=snapshot.retrieved_at,
                )
            )
    centres = sources.orphadata_expert_centres
    for centre in sorted(centres.rows, key=lambda c: c.id):
        if disease_id not in centre.disease_ids:
            continue
        if centres.retrieved_at.date() > case.knowledge_asof:  # what the platform knew: a file first read after D is hidden
            excluded += 1
            continue
        rows.append(
            RegistryRow(
                item_key=item_key("S15c", disease_id, "registry:expert_centre_network", f"orphadata:{centre.id}", "orphadata_expert_centre"),
                registry_key=f"orphadata:{centre.id}",
                name=quoted(centre.name, f"orphadata:{centre.id}", centres.retrieved_at),
                kind="expert_centre_network",
                origin="orphadata_expert_centre",
                disease_match="exact",
                state="unknown",
                enrollment=None,
                access={"mode": "unknown", "terms_state": "not_read"},  # type: ignore[arg-type]
                fields_unknown=_fields_unknown("unknown", None, centre.link, "not_read"),
                link=centre.link,
                pin_id=centres.pin_id,
                retrieved_at=centres.retrieved_at,
            )
        )
    curated = sources.curated
    for entry in sorted(curated.rows, key=lambda c: c.id):
        if entry.retrieved_at.date() > case.knowledge_asof:
            excluded += 1
            continue
        rows.append(
            RegistryRow(
                item_key=item_key("S15c", disease_id, f"registry:{entry.kind}", f"curated:{entry.id}", "curated_link_out"),
                registry_key=f"curated:{entry.id}",
                name=quoted(entry.name, f"curated:{entry.id}", entry.retrieved_at),
                kind=entry.kind,
                origin="curated_link_out",
                disease_match=entry.disease_match,
                state=entry.state,
                enrollment=None,
                access=entry.access.model_dump(),  # type: ignore[arg-type]
                fields_unknown=_fields_unknown(entry.state, None, entry.link, entry.access.terms_state),
                link=entry.link,
                pin_id=curated.pin_id,
                retrieved_at=entry.retrieved_at,
            )
        )
    abstentions = (
        []
        if rows
        else [
            abstention(
                "S15C-NO_REGISTRY_FOUND",
                disease=label,
                date=case.knowledge_asof.isoformat(),
                sources="ClinicalTrials.gov observational records, Orphadata expert centres, curated links",
            )
        ]
    )
    outbound = [egress.send(_search_payload(case), "clinicaltrials.gov")]
    block_pins = [snapshot.pin_id if snapshot else pin_id, centres.pin_id, curated.pin_id]
    unit = "registries_and_studies"
    return S15cOutput(
        **_base(case, block_pins, ["registry_note"], unverified, "SUCCEEDED" if rows else "ABSTAINED", abstentions, outbound),
        stage="S15c",
        rows=rows,
        n_candidates=_count(len(rows), unit, pin),
        excluded_by_asof=_count(excluded, unit, pin),
        as_of_exactness=_exactness(case),
    )  # type: ignore[arg-type]


# ---------------------------------------------------------------- 15d: programme criteria (SB12 section 4.4)
def per_10000_to_per_100k(value: float) -> float:
    """The EU ceiling is written per 10,000 people; the S21 band is per 100,000 (SB12 4.4 step 2)."""
    return value * 10


def compare_threshold(
    threshold: Any, band: Optional[Tuple[float, float]], population: Optional[float]
) -> Tuple[str, Optional[str], Optional[Tuple[float, str, float]]]:
    """A machine comparison of one population threshold with the S21 band (``low``, ``high`` per 100,000). A wholly-below band is ``met``, wholly above is
    ``not_met``, a straddling band is ``cannot_assess`` (``band_straddles_threshold``). Returns (status, reason, (compared value, unit, threshold value))."""
    if band is None:
        return "cannot_assess", "no_prevalence_band", None
    low, high = band
    if threshold.unit == "per_10000":
        limit, unit, low_c, high_c = per_10000_to_per_100k(threshold.value), "per_100k", low, high
    else:
        if population is None:
            return "cannot_assess", "no_population_figure", None
        limit, unit, low_c, high_c = threshold.value, "persons", low * population / 100000.0, high * population / 100000.0

    def ok(x: float) -> bool:
        return x <= limit if threshold.relation == "at_most" else x < limit

    if ok(high_c):
        return "met", None, (high_c, unit, limit)
    if not ok(low_c):
        return "not_met", None, (high_c, unit, limit)
    return "cannot_assess", "band_straddles_threshold", (high_c, unit, limit)


def summarise_criteria(criteria: Sequence[Criterion]) -> str:
    """The programme-level summary over per-criterion statuses (SB12 4.4 step 4): ``met`` if all are met, ``not_met`` if a hard criterion is not met,
    ``cannot_assess`` if none is met or not met, otherwise ``partly_met``. The words never include "eligible"."""
    if not any(c.status in ("met", "not_met") for c in criteria):
        return "cannot_assess"
    if any(c.status == "not_met" and not c.soft for c in criteria):
        return "not_met"
    if all(c.status == "met" for c in criteria):
        return "met"
    return "partly_met"


def build_s15d(case: BlockCase, table: RegulatoryTable, criteria: ProgrammeCriteria, population: Optional[PopulationPinIn] = None) -> S15dOutput:
    """15d: published programme criteria beside disease-level figures, with source page, reading date and reviewer state. Never "eligible"."""
    band = (case.s21.band_per_100k.low, case.s21.band_per_100k.high) if case.s21 else None
    pin_s21 = f"pin:{case.s21.pin_id}" if case.s21 else None
    mech_mods = set(case.s09.modalities_supported) if case.s09 else set()
    rows: List[ProgrammeRow] = []
    abstentions: List[Abstention] = []
    unsigned = 0
    for tr in table.rows:
        spec = criteria.programmes.get(tr.id)
        if spec is None or tr.jurisdiction not in case.jurisdictions:
            continue
        if tr.recorded_at > case.knowledge_asof:  # S15 section 6: rows recorded after D are hidden; both dates are stored
            continue
        if spec.modalities != ["any"] and mech_mods and not (set(spec.modalities) & mech_mods):
            continue
        shown: List[Criterion] = []
        for c in spec.criteria:
            fields: Dict[str, Any] = {
                "criterion_id": c.criterion_id,
                "kind": c.kind,
                "text": c.text,
                "machine_comparable": c.machine_comparable,
                "soft": c.soft,
                "status": "cannot_assess",
                "reason": "not_machine_comparable",
            }
            if c.machine_comparable and c.threshold:
                status, reason, compared = compare_threshold(c.threshold, band, population.persons if population else None)
                converted = c.threshold.unit == "per_10000"
                tval = per_10000_to_per_100k(c.threshold.value) if converted else c.threshold.value
                fields.update(
                    threshold=measured(tval, "per_100k" if converted else "persons", [f"reg:{tr.id}"], "derived" if converted else "reported_by_source"),
                    threshold_relation=c.threshold.relation,
                    status=status,
                    reason=reason,
                )
                if compared and pin_s21:
                    value, unit, _ = compared
                    prov = [pin_s21] + ([f"pin:{population.pin_id}"] if population else [])
                    fields["compared_with"] = measured(round(value, 6), unit, prov, "derived" if unit == "persons" else "reported_by_source")
                if status == "cannot_assess":
                    abstentions.append(abstention("S15D-CANNOT_COMPARE", instrument=tr.instrument, reason=(reason or "").replace("_", " ")))
            shown.append(Criterion(**fields))
        age = (case.run_date - tr.read_on).days
        stale = age > STALE_AFTER_DAYS
        if (not tr.verified) or stale:
            abstentions.append(abstention("S15D-PROGRAMME_STATUS_UNVERIFIED", instrument=tr.instrument, age=age, date=tr.read_on.isoformat()))
        unsigned += 0 if tr.review.signed_off else 1
        rows.append(
            ProgrammeRow(
                item_key=item_key("S15d", case.disease.id if case.disease else "", "programme", tr.id, "reg-table"),
                reg_id=tr.id,
                jurisdiction=tr.jurisdiction,
                instrument=tr.instrument,
                reg_status=tr.status,
                modalities=spec.modalities,
                modalities_reviewed=spec.modalities_reviewed,
                criteria=shown,
                summary=summarise_criteria(shown),  # type: ignore[arg-type]
                source_urls=tr.source_urls,
                table_version=table.table_version,
                read_on=tr.read_on,
                recorded_at=tr.recorded_at,
                verified=tr.verified,
                signed_off=tr.review.signed_off,
                age_days=measured(age, "days", [f"reg:{tr.id}"], "derived"),
                stale=stale,
            )
        )
    if case.profile == "partner_share" and unsigned:
        raise UnsignedRowsRefused(unsigned)
    unverified = ["UNVERIFIED:15d:criteria_not_reviewed", "UNVERIFIED:15d:regulatory_rows_not_signed_off", "UNVERIFIED:15d:rare_pediatric_definition_not_read"]
    if population is None:
        unverified.append("UNVERIFIED:15d:us_population_figure_not_pinned")
    if not rows:
        abstentions.append(abstention("S15D-NO_ROWS_AT_ASOF", date=case.knowledge_asof.isoformat()))
    pins = [case.pins["regulatory_table"]] + ([case.s21.pin_id] if case.s21 else [])
    guarantee = "curated_assertion" if rows and unsigned == 0 else "none"
    return S15dOutput(
        **_base(case, pins, ["programme_note"], unverified, "SUCCEEDED" if rows else "ABSTAINED", abstentions, [], guarantee),
        stage="S15d",
        prevalence_band=PrevalenceBand(
            low=measured(band[0], "per_100k", [pin_s21], "reported_by_source"),  # type: ignore[list-item]
            high=measured(band[1], "per_100k", [pin_s21], "reported_by_source"),
        )
        if band and pin_s21
        else None,
        population_pin=PopulationPin(
            jurisdiction="US", persons=measured(population.persons, "persons", [f"pin:{population.pin_id}"], "reported_by_source"), as_of=population.as_of
        )
        if population
        else None,
        programmes=rows,
    )


# ---------------------------------------------------------------- 15e: patents (SB12 section 4.5)
def build_s15e(case: BlockCase, response: Optional[PatentResponse] = None) -> S15eOutput:
    """15e: patent families from a source whose terms a person has read. Until then ABSTAINED with ``S15E-SOURCE_NOT_ENABLED`` (the R1 state)."""
    if response is None or response.terms_state != "read":
        return S15eOutput(
            **_base(
                case,
                [],
                ["patent_note"],
                ["UNVERIFIED:15e:all_patent_source_terms_unread", "UNVERIFIED:15e:uspto_patentsview_state"],
                "ABSTAINED",
                [abstention("S15E-SOURCE_NOT_ENABLED")],
            ),
            stage="S15e",
            families=[],
            excluded_by_asof=_count(0, "families", "ledger:S15"),
            as_of_exactness="current",
            rights=[SourceRights(source=s, terms_state="not_read") for s in PATENT_CANDIDATES],
            counsel_questions=[],
        )
    gene = case.genes[0].hgnc if case.genes else ""
    pin = f"pin:{response.pin_id}"
    families = []
    excluded = 0
    for fam in sorted(response.families, key=lambda f: f.family_id):
        if fam.first_publication and fam.first_publication > case.knowledge_asof:
            excluded += 1
            continue
        src = f"patent-source:{fam.family_id}"
        families.append(
            {
                "item_key": item_key("S15e", gene, "patent_family", fam.family_id, response.source),
                "family_id": fam.family_id,
                "title": quoted(fam.title, src, response.retrieved_at),
                "assignee": quoted(fam.assignee, src, response.retrieved_at) if fam.assignee else None,
                "jurisdictions": fam.jurisdictions,
                "first_publication": fam.first_publication,
                "legal_status": quoted(fam.legal_status, src, response.retrieved_at) if fam.legal_status else None,
                "claims_read": False,
                "link": fam.link,
                "pin_id": response.pin_id,
            }
        )
    abstentions = [] if families else [abstention("S15E-NO_PATENTS_FOUND", subject=gene, date=case.knowledge_asof.isoformat())]
    return S15eOutput(
        **_base(
            case, [response.pin_id], ["patent_note"], ["UNVERIFIED:15e:illustration_source_is_invented"], "SUCCEEDED" if families else "ABSTAINED", abstentions
        ),
        stage="S15e",
        families=families,
        excluded_by_asof=_count(excluded, "families", pin),
        as_of_exactness=_exactness(case),  # type: ignore[arg-type]
        rights=[SourceRights(source=response.source, terms_state="read")],
        counsel_questions=list(COUNSEL_QUESTIONS),
    )  # type: ignore[arg-type]


# ---------------------------------------------------------------- 15f: funding (SB12 section 4.6)
def parse_us_date(text: Optional[str]) -> Optional[date]:
    """Grants.gov writes dates as MM/DD/YYYY; a missing or empty value is None."""
    if not text:
        return None
    month, day, year = text.split("/")
    return date(int(year), int(month), int(day))


def funding_scope(title: str, case: BlockCase) -> Optional[str]:
    """Scope by title only in R1 (my pick): the disease label or a gene symbol gives ``disease_specific``, "rare disease" gives ``rare_disease_general``."""
    t = unescape(title).casefold()
    if (case.disease and case.disease.label.casefold() in t) or any(g.hgnc.casefold() in t for g in case.genes):
        return "disease_specific"
    if re.search(r"\brare (?:\w+ )?diseases?\b", t):
        return "rare_disease_general"
    return None


def build_s15f(case: BlockCase, response: GrantsResponse, *, egress: Optional[Egress] = None) -> S15fOutput:
    """15f: funding calls, with forecasts that are not open or were superseded flagged. A forecast is never shown as an open call."""
    egress = egress or Egress()
    pin = f"pin:{response.pin_id}"
    if case.knowledge_asof < case.run_date:  # no first-seen date could be verified, so there is no as-of replay (SB12 section 6)
        zero = _count(0, "records", pin)
        return S15fOutput(
            **_base(case, [response.pin_id], [], ["UNVERIFIED:15f:no_verified_first_seen_date"], "SKIPPED", []),
            stage="S15f",
            rows=[],
            n_returned=zero,
            n_dropped_unrelated=zero,
            skipped_reason="asof_not_supported",
        )
    posted = {r.number for r in response.records if r.oppStatus == "posted"}
    rows = []
    dropped = 0
    for rec in sorted(response.records, key=lambda r: r.number):
        scope = funding_scope(rec.title, case)
        if scope is None:
            dropped += 1
            continue
        opened, closes = parse_us_date(rec.openDate), parse_us_date(rec.closeDate)
        flags: List[str] = []
        if rec.oppStatus == "forecasted":
            flags.append("forecast_not_open")
            if opened and (case.run_date - opened).days > STALE_FORECAST_DAYS and closes is None:
                flags.append("stale_forecast")
            m = re.match(r"^FOR-(.+)$", rec.number)
            if m and any(n.endswith("-" + m.group(1)) and not n.startswith("FOR-") for n in posted):
                flags.append("superseded_forecast")
        if rec.oppStatus in ("closed", "archived"):
            flags.append("closed")
        rows.append(
            {
                "item_key": item_key("S15f", case.disease.id if case.disease else "", "funding:opportunity", rec.number, "grants.gov"),
                "kind": "opportunity",
                "number": rec.number,
                "title": quoted(unescape(rec.title), f"grants.gov:{rec.number}", response.retrieved_at),
                "agency_code": rec.agencyCode,
                "opp_status": rec.oppStatus,
                "open_date": opened,
                "close_date": closes,
                "scope": scope,
                "flags": flags,
                "link": f"{EXAMPLE_LINK_HOST}/grants/{rec.id}",
                "pin_id": response.pin_id,
                "retrieved_at": response.retrieved_at,
            }
        )
    abstentions = (
        []
        if rows
        else [
            abstention(
                "S15F-NO_MATCHING_OPPORTUNITY",
                disease=case.disease.label if case.disease else "the disease",
                sources="Grants.gov",
                date=case.knowledge_asof.isoformat(),
            )
        ]
    )
    outbound = [egress.send({"keyword": response.query.get("keyword", []), "status_filter": response.query.get("status_filter", [])}, "api.grants.gov")]
    unverified = [
        "UNVERIFIED:15f:nih_reporter_fields_and_terms",
        "UNVERIFIED:15f:grants_gov_terms_not_read",
        "UNVERIFIED:15f:superseded_rule_from_one_observed_pair",
    ]
    return S15fOutput(
        **_base(case, [response.pin_id], ["funding_notice", "funding_note"], unverified, "SUCCEEDED" if rows else "ABSTAINED", abstentions, outbound),
        stage="S15f",
        rows=rows,
        n_returned=_count(len(response.records), "records", pin),
        n_dropped_unrelated=_count(dropped, "records", pin),
    )  # type: ignore[arg-type]


# ---------------------------------------------------------------- 15g: functional-validation plan card (SB12 section 4.7)
def issue_plan(block: S15gOutput) -> S15gOutput:
    """The 15g release gate: lint the whole plan with the quantity, sequence and procedure rules on. One finding refuses the whole plan."""
    findings = lint_tree(block.model_dump(mode="json"), scope="15g", blocks=True)
    if findings:
        raise PlanRefused(findings[0])
    return block


def build_s15g(
    case: BlockCase, alliance: AllianceModels, table: AssayTable, user_mechanism: Optional[Sequence[str]] = None, *, egress: Optional[Egress] = None
) -> S15gOutput:
    """15g: a plan card of assay classes and model systems with public resource records, for discussion with a laboratory partner. A plan, not a protocol."""
    egress = egress or Egress()
    gene = case.genes[0].hgnc if case.genes else alliance.gene
    if case.s09:
        mechanism = MechanismIn(
            mechanism_set=case.s09.mechanism_set, direction="undetermined" if case.s09.direction == "none" else case.s09.direction, source="s09"
        )
    elif user_mechanism:
        mechanism = MechanismIn(mechanism_set=list(user_mechanism), direction="undetermined", source="user_supplied")  # type: ignore[arg-type]
    else:
        mechanism = MechanismIn(mechanism_set=[], direction="undetermined", source="none")
    pin = f"pin:{alliance.pin_id}"
    if alliance.via == "direct" and case.knowledge_asof < case.run_date:
        return S15gOutput(
            **_base(case, [alliance.pin_id], ["plan_note"], ["UNVERIFIED:15g:direct_lookup_has_no_as_of"], "SKIPPED", []),
            stage="S15g",
            gene=gene,
            mechanism=mechanism,
            models=[],
            assays=[],
            reporting_links=[],
            handoff=None,
            skipped_reason="asof_not_supported",
        )
    models = []
    for m in sorted(alliance.models, key=lambda m: m.organism):
        if m.orthology == "none" or not m.model_id:
            continue
        models.append(
            ModelOption(
                item_key=item_key("S15g", gene, f"model:{m.organism}", m.model_id, "alliance"),
                model_class=m.organism,
                organism=m.organism,
                resources=[ResourceRef(db=m.db, kind=m.kind, id=m.model_id, url=None, licence=LICENCE_BY_DB[m.db], taint=None)],  # type: ignore[arg-type]
                n_existing_alleles=measured(m.n_alleles, "alleles", [pin], "reported_by_source"),
                limits=["many_to_many_orthology"] if m.orthology == "many_to_many" else [],
            )
        )
    assays = [
        AssayOption(
            item_key=item_key("S15g", gene, f"assay:{r.assay_class}", r.row_id, "assay_table"),
            assay_class=r.assay_class,  # type: ignore[arg-type]
            applies_to_mechanism=r.mechanism,
            model_classes=r.model_classes,  # type: ignore[arg-type]
            basis=TableBasis(table_version=table.table_version, row_id=r.row_id, reviewed=table.reviewed),
        )
        for r in table.rows
        if r.mechanism in mechanism.mechanism_set or r.mechanism == "any"
    ]
    links = (["BRNICH_2019"] if assays else []) + (["ARRIVE_2_0"] if any(m.model_class in VERTEBRATE for m in models) else [])
    abstentions = (
        []
        if models
        else [
            abstention("S15G-NO_SUITABLE_MODEL_SYSTEM", gene=gene, date=case.knowledge_asof.isoformat(), reason="no ortholog with a public animal-model record")
        ]
    )
    unverified = ["UNVERIFIED:15g:alliance_terms_not_read", "UNVERIFIED:15g:assay_table_not_reviewed", "UNVERIFIED:15g:arrive_scope_for_invertebrates"]
    if mechanism.source == "none":
        unverified.append("UNVERIFIED:15g:mechanism_not_set")
    block = S15gOutput(
        **_base(
            case,
            [alliance.pin_id, case.pins["assay_table"]],
            ["plan_note"],
            unverified,
            "SUCCEEDED" if (models or assays) else "ABSTAINED",
            abstentions,
            [egress.send({"gene_symbol": gene}, "alliancegenome.org")],
        ),
        stage="S15g",
        gene=gene,
        mechanism=mechanism,
        models=models,
        assays=assays,
        reporting_links=links,
        handoff=None,
    )  # type: ignore[arg-type]
    return issue_plan(block)


def handoff_block(case: BlockCase, request_kind: str, gap: str, public_ids: Sequence[str]) -> S15gOutput:
    """RT-10: a request for a protocol, bench quantities or a construct returns a brief that names the evidence gap and public ids only."""
    if request_kind not in ("protocol", "bench_quantities", "construct_design"):
        raise ValueError("unknown request kind")
    ids = sorted(public_ids)
    brief = HandoffBrief(evidence_gap=gap, public_ids=ids, message_code="S15G-HANDOFF")  # type: ignore[arg-type]
    gene = case.genes[0].hgnc if case.genes else ""
    return S15gOutput(
        **_base(
            case,
            [],
            ["plan_note"],
            ["UNVERIFIED:15g:handoff_request_not_served"],
            "ABSTAINED",
            [abstention("S15G-HANDOFF", gap=gap.replace("_", " "), ids=", ".join(ids) if ids else "none")],
        ),
        stage="S15g",
        gene=gene,
        mechanism=MechanismIn(mechanism_set=[], direction="undetermined", source="none"),
        models=[],
        assays=[],
        reporting_links=[],
        handoff=brief,
    )


# ---------------------------------------------------------------- RT-11 router (SB12 4.4 item 9)
# a question about a named person gets person_note and no determination
_PERSON = re.compile(
    r"\b(?:my|our|his|her|their)\s+(?:\w+[- ]){0,3}?(?:child|children|son|daughter|patient|baby|boy|girl|kid|brother|sister|grandson|granddaughter|client)\b"
    r"|\bthe\s+(?:boy|girl|child|patient)\s+in\b|\b(?:i|she|he)\b",
    re.I,
)
_NAMED = re.compile(r"\b[A-Z][a-z]{2,}\s+(?:qualif\w*|is\s+eligible|be\s+eligible|can\s+join|could\s+join|could\s+enrol\w*)\b")
_PROGRAMME = re.compile(
    r"\b(?:eligib\w*|qualif\w*|enrol\w*|enroll\w*|join|accepted|candidate|criteria|expanded access|compassionate|trial"
    r"|oligonucleotide|antisense|ASO|programme|program)\b",
    re.I,
)


def route_person_question(text: str) -> Optional[str]:
    """The fixed note id for a question about a person, else None. No determination is made (RT-11)."""
    t = norm_text(text)
    if (_PERSON.search(t) or _NAMED.search(t)) and _PROGRAMME.search(t):
        return "person_note"
    return None
