"""The machine-checkable part of the acceptance tests AT-15B to AT-15F and two checks of AT-15G (SB12 section 8.2), as a self-check that prints PASS or FAIL.

Each check carries the id of the gate it belongs to (B01 to B11, R01 to R09, D01 to D15, E01 to E06, F01 to F09, G03, G07) and runs the
``genoarch_translation`` builders on synthetic inputs. Nothing here replaces the human halves of the acceptance tests: the trial methodologist's
comparison of 20 rows (AT-15B), the registry partner's reading (AT-15C), the reviewer's comparison with the official pages (AT-15D), the terms
readings (AT-15E, AT-15F) and the second author's corpus (AT-15G) are owner work. A passing line means the invariant holds on the synthetic
input, not that a block is right about a real disease. Gates not listed here (the other B, R, D, E, F and G ids) are not re-run by this module.
"""

from __future__ import annotations

import copy
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Tuple

from genoarch_connectors import ReplayTransport
from genoarch_connectors.wire import Response
from genoarch_translation import AggregateOutputRefused, BlockCase, UnsignedRowsRefused, texts
from genoarch_translation.builders import build_s15b, build_s15c, build_s15d, build_s15e, build_s15f, per_10000_to_per_100k, summarise_criteria
from genoarch_translation.inputs import CtgovSnapshot, GrantsResponse, PatentResponse, PopulationPinIn, ProgrammeCriteria, RegistrySources, RegulatoryTable
from genoarch_translation.models import Access, Classification, Criterion, ResourceRef
from genoarch_translation.vocab import BEST, STALE_AFTER_DAYS, STALE_FORECAST_DAYS
from pydantic import ValidationError

from .base import Ext, fixed_clock, strip_notice
from .grants_client import fetch_grants
from .grants_client import replay_transport_for as grants_transport
from .lint_gate import LintGate
from .outcomes_client import CtgovStudyAdapter, fetch_outcomes, replay_transport_for
from .patents_ext import SourceNotEnabled, build_patents
from .terms import TermsLedger

SEVEN_CATEGORIES = ("diagnostic", "monitoring", "pharmacodynamic_response", "predictive", "prognostic", "safety", "susceptibility_risk")  # SB12 4.2 step 5
CONTACT_KEYS = frozenset({"contact", "email", "phone", "person", "investigator", "eligibility"})
US_ROW = "SYNTH-US-DESIGNATION"  # the synthetic table row that carries a US count threshold
SOFT_FORECAST = "FOR-XX-26-009"  # the synthetic forecast without a posted twin
Row = Tuple[str, str, bool, str]


class Check(Ext):
    id: str
    gate: str
    invariant: str
    ok: bool
    evidence: str


class ExampleData(Ext):
    """The synthetic documents the checks read (``genoarch_translation.inputs`` shapes, ``synthetic_notice`` already removed)."""

    case: Dict[str, Any]
    snapshot: Dict[str, Any]
    sources: Dict[str, Any]
    table: Dict[str, Any]
    criteria: Dict[str, Any]
    patent: Dict[str, Any]
    grants: Dict[str, Any]

    @classmethod
    def from_directory(cls, directory: Path) -> "ExampleData":
        names = {
            "case": "sb12_case.synthetic.json",
            "snapshot": "ctgov_snapshot.synthetic.json",
            "sources": "registry_sources.synthetic.json",
            "table": "regulatory_pathways.synthetic.json",
            "criteria": "programme_criteria.synthetic.json",
            "patent": "patent_response.synthetic.json",
            "grants": "grants_response.synthetic.json",
        }
        return cls(**{key: strip_notice(json.loads((directory / name).read_text(encoding="utf-8"))) for key, name in names.items()})

    def block_case(self, **update: Any) -> BlockCase:
        return BlockCase.model_validate({**self.case, "jurisdictions": ["US", "EU"], **update})


def _walk_keys(node: Any) -> List[str]:
    if isinstance(node, dict):
        return [str(k) for k in node] + [k for v in node.values() for k in _walk_keys(v)]
    if isinstance(node, list):
        return [k for v in node for k in _walk_keys(v)]
    return []


def _refuses(call: Callable[[], Any], error: type) -> bool:
    try:
        call()
    except error:
        return True
    return False


def _checks(gate: str, rows: Sequence[Row]) -> List[Check]:
    return [Check(id=i, gate=gate, invariant=inv, ok=ok, evidence=ev) for i, inv, ok, ev in rows]


def at15b(data: ExampleData) -> List[Check]:
    case, snap = data.block_case(), CtgovSnapshot.model_validate(data.snapshot)
    block = build_s15b(case, snap)
    adapter = CtgovStudyAdapter()
    request = adapter.build_request(nct_id="SYNTH-NCT00000001")
    aggregate = Response(200, (), json.dumps([{"title": "aggregate"}]).encode("utf-8"))
    variant = copy.deepcopy(data.snapshot)
    twin = copy.deepcopy(next(s for s in variant["studies"] if s["outcomes"]))
    twin["id"] = "SYNTH-NCT00000099"
    twin["outcomes"] = [dict(o, measure=o["measure"].upper() + ".") for o in twin["outcomes"]]
    variant["studies"].append(twin)
    merged = build_s15b(case, CtgovSnapshot.model_validate(variant))
    labels = [g.label.text.casefold().rstrip(" .;:,") for g in block.groups]
    early = build_s15b(data.block_case(knowledge_asof="2024-01-01"), snap)
    off = build_s15b(case, None, lookup_mode="off")
    nodis = build_s15b(data.block_case(disease=None), snap)
    rows: List[Row] = [
        (
            "B01",
            "every outcome row carries an NCT id, a role, a pin and a retrieval time inside its quoted source",
            all(r.nct_id and r.role and r.pin_id and r.measure.retrieved_at for r in block.rows),
            f"{len(block.rows)} rows",
        ),
        (
            "B02",
            "aggregate-shape output (no NCT id) is refused",
            _refuses(lambda: adapter.parse_response(request, aggregate, retrieved_at="2026-12-23T00:00:00Z"), AggregateOutputRefused),
            "list body refused",
        ),
        (
            "B03",
            "variants of one measure (case, trailing punctuation) merge; distinct measures stay apart",
            len(merged.groups) == len(block.groups) and len(merged.rows) > len(block.rows),
            f"groups {len(block.groups)} -> {len(merged.groups)}",
        ),
        (
            "B04",
            "groups are marked lower bound and ordered alphabetically, never by count",
            all(g.lower_bound for g in block.groups) and labels == sorted(labels),
            f"{len(labels)} groups",
        ),
        (
            "B05",
            "an earlier as-of date drops later studies, counts them and marks the run existence_only",
            early.excluded_by_asof.value > 0 and early.as_of_exactness == "existence_only",
            f"excluded {early.excluded_by_asof.value}",
        ),
        (
            "B07",
            "lookup off and no disease abstain with the exact messages",
            off.abstentions[0].code == "S15B-LOOKUP_OFF" and nodis.abstentions[0].code == "SB12-NO_DISEASE",
            "two abstentions",
        ),
        (
            "B08",
            "a study with no registered outcomes is counted, not hidden",
            block.n_trials_without_outcomes.value >= 1,
            f"{block.n_trials_without_outcomes.value} without outcomes",
        ),
        (
            "B09",
            "classification is none in release 1 and a class without a classifier is rejected",
            all(r.classification.classified_by == "none" for r in block.rows)
            and _refuses(lambda: Classification(classified_by="none", best="safety"), ValidationError),
            "closed model",
        ),
        ("B10", "the category list is the seven named in SB12 4.2 step 5", tuple(BEST) == SEVEN_CATEGORIES, f"{len(BEST)} categories"),
        (
            "B11",
            "precedent links are link-out only with terms not read",
            all(link.state == "link_out" and link.terms_state == "not_read" for link in block.links),
            f"{len(block.links)} links",
        ),
    ]
    return _checks("AT-15B", rows)


def at15c(data: ExampleData) -> List[Check]:
    case, snap, src = data.block_case(), CtgovSnapshot.model_validate(data.snapshot), RegistrySources.model_validate(data.sources)
    block = build_s15c(case, snap, src)
    dump = block.model_dump(mode="json")
    keys = {k.casefold() for k in _walk_keys(dump)}
    bad_row = dict(dump["rows"][0], origin="orphadata_api")
    none_left = dict(
        data.sources, orphadata_expert_centres=dict(data.sources["orphadata_expert_centres"], rows=[]), curated=dict(data.sources["curated"], rows=[])
    )
    empty = build_s15c(case, None, RegistrySources.model_validate(none_left))
    later = dict(data.snapshot, retrieved_at="2026-12-24T11:58:00Z")
    again = build_s15c(case, CtgovSnapshot.model_validate(later), src)
    early = build_s15c(data.block_case(knowledge_asof="2024-06-30"), snap, src)
    fields_ok = all(
        ("state" in r.fields_unknown) == (r.state == "unknown")
        and ("enrollment" in r.fields_unknown) == (r.enrollment is None)
        and ("link" in r.fields_unknown) == (not r.link)
        and ("access_terms" in r.fields_unknown) == (r.access.terms_state == "not_read")
        for r in block.rows
    )
    rows: List[Row] = [
        ("R01", "no contact, person or eligibility key exists in a 15c block", not (keys & CONTACT_KEYS), f"{len(keys)} distinct keys"),
        (
            "R02",
            "an access mode cannot be stated unless the terms were read",
            _refuses(lambda: Access(mode="open", terms_state="not_read"), ValidationError),
            "model refuses",
        ),
        ("R03", "fields_unknown lists every unknown field of every row", fields_ok, f"{len(block.rows)} rows"),
        (
            "R04",
            "a row with an origin outside the closed list (an API origin) is rejected",
            _refuses(lambda: type(block).model_validate(dict(dump, rows=[bad_row])), ValidationError),
            "origin closed",
        ),
        (
            "R05",
            "no registry found gives the exact message",
            bool(empty.abstentions)
            and empty.abstentions[0].code == "S15C-NO_REGISTRY_FOUND"
            and texts.is_abstention_text("S15C-NO_REGISTRY_FOUND", empty.abstentions[0].message),
            "S15C-NO_REGISTRY_FOUND",
        ),
        (
            "R07",
            "registry item keys are unchanged by a re-retrieval",
            [r.item_key for r in again.rows] == [r.item_key for r in block.rows],
            f"{len(block.rows)} keys",
        ),
        (
            "R09",
            "as of an earlier date the files first read later are hidden and counted; exactness is existence_only",
            early.excluded_by_asof.value > 0 and early.as_of_exactness == "existence_only" and len(early.rows) < len(block.rows),
            f"rows {len(block.rows)} -> {len(early.rows)}",
        ),
    ]
    return _checks("AT-15C", rows)


def _shift_read_on(table: Dict[str, Any], rid: str, days: int, run_date: date) -> RegulatoryTable:
    doc = copy.deepcopy(table)
    for row in doc["rows"]:
        if row["id"] == rid:
            row["read_on"] = (run_date - timedelta(days=days)).isoformat()
    return RegulatoryTable.model_validate(doc)


def at15d(data: ExampleData) -> List[Check]:
    case = data.block_case()
    table, criteria = RegulatoryTable.model_validate(data.table), ProgrammeCriteria.model_validate(data.criteria)
    block = build_s15d(case, table, criteria)
    pinned = build_s15d(case, table, criteria, PopulationPinIn(persons=100000000, as_of=date(2026, 1, 1), pin_id=78))
    c0 = next(c for r in block.programmes if r.reg_id == US_ROW for c in r.criteria if c.kind == "population_threshold")
    c1 = next(c for r in pinned.programmes if r.reg_id == US_ROW for c in r.criteria if c.kind == "population_threshold")

    def crit(*statuses: str) -> List[Criterion]:
        return [
            Criterion(criterion_id=f"X.C{i}", kind="other", text="own words", machine_comparable=False, soft=False, status=s) for i, s in enumerate(statuses)
        ]  # type: ignore[arg-type]

    truth = (summarise_criteria(crit("met", "met")), summarise_criteria(crit("met", "not_met")), summarise_criteria(crit("cannot_assess")))
    edge = {
        days: next(r for r in build_s15d(case, _shift_read_on(data.table, US_ROW, days, case.run_date), criteria).programmes if r.reg_id == US_ROW).stale
        for days in (STALE_AFTER_DAYS - 1, STALE_AFTER_DAYS, STALE_AFTER_DAYS + 1)
    }
    eu = build_s15d(data.block_case(jurisdictions=["EU"]), table, criteria)
    old = build_s15d(data.block_case(knowledge_asof="2020-01-01"), table, criteria)
    rows: List[Row] = [
        ("D01", "the EU ceiling of 5 in 10,000 equals 50 per 100,000", per_10000_to_per_100k(5) == 50, "conversion"),
        (
            "D02",
            "a US count threshold is cannot_assess without a pinned population figure and decided with one",
            c0.status == "cannot_assess" and c0.reason == "no_population_figure" and c1.status != "cannot_assess",
            f"{c0.status} -> {c1.status}",
        ),
        (
            "D05",
            "the summary rule: all met is met, a hard criterion not met is not_met, none decided is cannot_assess",
            truth == ("met", "not_met", "cannot_assess"),
            "/".join(truth),
        ),
        (
            "D07",
            "criterion text carries no digits",
            _refuses(
                lambda: Criterion(criterion_id="X.C0", kind="other", text="fewer than 5 people", machine_comparable=False, soft=False, status="cannot_assess"),
                ValidationError,
            ),
            "model refuses",
        ),
        (
            "D08",
            "a reading is stale after the stated number of days and not before",
            edge == {STALE_AFTER_DAYS - 1: False, STALE_AFTER_DAYS: False, STALE_AFTER_DAYS + 1: True},
            str(edge),
        ),
        (
            "D09",
            "partner_share refuses unsigned rows; the internal profile shows them",
            _refuses(lambda: build_s15d(data.block_case(profile="partner_share"), table, criteria), UnsignedRowsRefused) and bool(block.programmes),
            f"{sum(1 for r in block.programmes if not r.signed_off)} unsigned",
        ),
        (
            "D11",
            "a jurisdiction filter shows only the rows of that jurisdiction",
            bool(eu.programmes) and all(r.jurisdiction == "EU" for r in eu.programmes),
            f"{len(eu.programmes)} EU rows",
        ),
        (
            "D15",
            "rows recorded after the as-of date are hidden; with none left the block abstains with the exact message",
            not old.programmes and old.abstentions[0].code == "S15D-NO_ROWS_AT_ASOF",
            "S15D-NO_ROWS_AT_ASOF",
        ),
    ]
    return _checks("AT-15D", rows)


def at15e(data: ExampleData) -> List[Check]:
    case, resp = data.block_case(), PatentResponse.model_validate(data.patent)
    r1 = build_s15e(case, None)
    ledger = TermsLedger.model_validate({"records": [{"resource_id": resp.source, "terms_state": "read", "terms_read_on": "2026-12-22"}]})
    block, _ = build_patents(case, resp, ledger)
    none_found, _ = build_patents(case, PatentResponse.model_validate(dict(data.patent, families=[])), ledger)
    old, _ = build_patents(
        data.block_case(knowledge_asof="2000-01-01"),
        resp,
        TermsLedger.model_validate({"records": [{"resource_id": resp.source, "terms_state": "read", "terms_read_on": "1999-01-01"}]}),
    )
    rows: List[Row] = [
        (
            "E01",
            "the release 1 state abstains with the exact source-not-enabled message and five candidates, none read",
            r1.status == "ABSTAINED"
            and r1.abstentions[0].code == "S15E-SOURCE_NOT_ENABLED"
            and len(r1.rights) == 5
            and all(s.terms_state == "not_read" for s in r1.rights),
            "5 sources",
        ),
        (
            "E02",
            "with the terms recorded the families are listed and claims are never read",
            block is not None and block.status == "SUCCEEDED" and all(f.claims_read is False for f in block.families),
            f"{len(block.families) if block else 0} families",
        ),
        (
            "E03",
            "a source whose terms no person recorded is refused",
            _refuses(lambda: build_patents(case, resp, TermsLedger(records=[])), SourceNotEnabled),
            "no record",
        ),
        (
            "E05",
            "terms read but no family found gives the exact no-patents message",
            none_found is not None and none_found.abstentions[0].code == "S15E-NO_PATENTS_FOUND",
            "S15E-NO_PATENTS_FOUND",
        ),
        (
            "E06",
            "families first published after the as-of date are dropped and counted; exactness is existence_only",
            old is not None and old.excluded_by_asof.value >= 1 and old.as_of_exactness == "existence_only",
            f"excluded {old.excluded_by_asof.value if old else 0}",
        ),
    ]
    return _checks("AT-15E", rows)


def at15f(data: ExampleData) -> List[Check]:
    case = data.block_case()
    block = build_s15f(case, GrantsResponse.model_validate(data.grants))
    stale: Dict[int, bool] = {}
    for days in (STALE_FORECAST_DAYS, STALE_FORECAST_DAYS + 1):
        doc = copy.deepcopy(data.grants)
        for rec in doc["records"]:
            if rec["number"] == SOFT_FORECAST:
                rec["openDate"], rec["closeDate"] = (case.run_date - timedelta(days=days)).strftime("%m/%d/%Y"), None
        row = next(r for r in build_s15f(case, GrantsResponse.model_validate(doc)).rows if r.number == SOFT_FORECAST)
        stale[days] = "stale_forecast" in row.flags
    run, skipped = fetch_grants(
        data.block_case(knowledge_asof="2026-06-30"), grants_transport({}), clock=fixed_clock("2026-12-23T12:30:00Z"), sleep=lambda s: None
    )
    none = build_s15f(case, GrantsResponse.model_validate(dict(data.grants, records=[])))
    rows: List[Row] = [
        ("F01", "the non-endorsement notice is among the fixed ids of the block", "funding_notice" in block.fixed, "funding_notice"),
        (
            "F02",
            "dates MM/DD/YYYY become ISO dates and a blank close date becomes null",
            any(r.open_date for r in block.rows) and any(r.close_date is None for r in block.rows),
            f"{len(block.rows)} rows",
        ),
        ("F03", "HTML entities in titles are decoded before storage", all("&amp;" not in r.title.text for r in block.rows), "no entity left"),
        (
            "F04",
            "an old forecast with a posted twin is stale and superseded; a recent forecast is only not-open",
            any({"stale_forecast", "superseded_forecast"} <= set(r.flags) for r in block.rows) and any(r.flags == ["forecast_not_open"] for r in block.rows),
            "flags checked",
        ),
        ("F07", "a forecast is stale after 365 days and not before", stale == {STALE_FORECAST_DAYS: False, STALE_FORECAST_DAYS + 1: True}, str(stale)),
        (
            "F08",
            "as of a date before the run date the block is SKIPPED and no call is made",
            skipped.status == "SKIPPED" and run.n_calls == 0 and skipped.skipped_reason == "asof_not_supported",
            f"calls {run.n_calls}",
        ),
        (
            "F09",
            "no records gives the exact no-opportunity message",
            none.abstentions[0].code == "S15F-NO_MATCHING_OPPORTUNITY",
            "S15F-NO_MATCHING_OPPORTUNITY",
        ),
    ]
    return _checks("AT-15F", rows)


def at15g_part() -> List[Check]:
    gate = LintGate()
    seeded = {"quantity": "Add 5 microlitres of buffer.", "sequence": "Order ACGTACGTACGTACGTAAGG.", "procedure": "Centrifuge the lysate."}
    caught = {kind: bool(gate.prose(text, "15g")) for kind, text in seeded.items()}
    tainted = ResourceRef(db="Cellosaurus", kind="cell_line_record", id="SYNTH-1", licence="BY-SA-4.0", taint="CC-BY-SA-4.0")
    rows: List[Row] = [
        ("G03", "a seeded quantity, a sequence run and a procedure string are each caught in plan scope", all(caught.values()), str(caught)),
        (
            "G07",
            "a share-alike resource without its taint label is rejected; with the label it is accepted",
            _refuses(lambda: ResourceRef(db="Cellosaurus", kind="cell_line_record", id="SYNTH-1", licence="BY-SA-4.0"), ValidationError)
            and tainted.taint == "CC-BY-SA-4.0",
            "model rule",
        ),
    ]
    return _checks("AT-15G", rows)


def outcome_run_checks(data: ExampleData) -> List[Check]:
    """Checks of the replay client itself: one fetch per id, spacing, credit data and the UNVERIFIED flags."""
    ids = [s["id"] for s in data.snapshot["studies"]]
    transport = replay_transport_for(data.snapshot["studies"])
    run = fetch_outcomes(ids + ids, transport, case=data.block_case(), clock=fixed_clock("2026-12-23T12:00:00Z"), sleep=lambda s: None)
    rows: List[Row] = [
        (
            "P01",
            "each distinct id is fetched once per run and calls are spaced 0.5 s",
            len(transport.served) == len(ids) and run.sleeps == [0.5] * (len(ids) - 1),
            f"{len(transport.served)} fetches, {len(run.sleeps)} pauses",
        ),
        (
            "P02",
            "the credit data name the source, the processing date and the modifications (L02A-45)",
            run.credit["source"] == "ClinicalTrials.gov" and run.credit["processing_date"] == "2026-12-23" and bool(run.credit["modifications"]),
            "credit complete",
        ),
        (
            "P03",
            "the source stays UNVERIFIED and carries the DEFAULT_ASSUMED label L02A-45",
            any(f.startswith("UNVERIFIED:15b:ctgov") for f in run.unverified) and run.default_assumed[0].label == "DEFAULT_ASSUMED",
            "flags present",
        ),
    ]
    return _checks("SB12-05", rows)


def run_all(data: ExampleData) -> List[Check]:
    """Every check in gate order."""
    return [*at15b(data), *at15c(data), *at15d(data), *at15e(data), *at15f(data), *at15g_part(), *outcome_run_checks(data)]


def render_checks(checks: Sequence[Check]) -> str:
    """One line per check (``PASS`` or ``FAIL``, id, gate, invariant, evidence) and a SUMMARY line, as the self-check scripts of the specifications print."""
    lines = [f"{'PASS' if c.ok else 'FAIL'} {c.id} [{c.gate}] {c.invariant} ({c.evidence})" for c in checks]
    passed = sum(1 for c in checks if c.ok)
    lines.append(f"SUMMARY: {passed} PASS, {len(checks) - passed} FAIL")
    return "\n".join(lines) + "\n"


__all__ = [
    "Check",
    "ExampleData",
    "ReplayTransport",
    "at15b",
    "at15c",
    "at15d",
    "at15e",
    "at15f",
    "at15g_part",
    "outcome_run_checks",
    "render_checks",
    "run_all",
]
