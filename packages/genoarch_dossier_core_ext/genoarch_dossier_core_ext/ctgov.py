"""ClinicalTrials.gov client behind an injected transport (S15 task 8; flag LICENCE; label DEFAULT_ASSUMED, decision S15-T8).

What the specification says (S15 sections 3, 4.6, 6 and 9) and what this module does with it:

* endpoint ``https://clinicaltrials.gov/api/v2/studies`` with the parameters ``query.cond``, ``query.term``, ``filter.overallStatus``, ``pageSize`` and
  ``pageToken``: all UNVERIFIED (read from a wrapper schema and one secondary post; the official pages are script-rendered). The names sit in one
  table (``PARAM_NAMES``), so a person who reads the live documentation changes one place;
* no key; no stated limit (UNVERIFIED), so calls are spaced by ``ctgov_min_interval_s`` (0.5 s, a pick of the specification) using an injected sleep;
* one to four requests per case (section 9): the budget ``ctgov_max_requests`` is shared by the topic query and the lookup of the ids S11 passes on;
* queries hold gene symbols, condition terms and opaque ids only: every payload goes through the outbound guard of ``genoarch_translation``;
* records keep id, title, status, phase, interventions, enrolment, conditions and dates. Contacts, sites and eligibility text are never copied: the parser
  reads a closed list of field names and reports the names it left out;
* rows first posted after the as-of date are dropped and counted (``apply_first_posted_filter``); status and enrolment stay as retrieved.

Terms of use: the register row L02A-45 gives the verdict ATTRIBUTION (class B) and says the modern terms page was not read. The response shape here is
SYNTHETIC (a flat page); the live nesting is UNVERIFIED and is not guessed. The default transport refuses every request: a live read needs the
environment switch, a person who has read the terms, and a transport that is injected. ``api_docs_verified`` is always ``False``.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_connectors.adapters.base import Adapter, as_int, as_str, require_list, require_mapping
from genoarch_connectors.errors import ConnectorError, FixtureMissingError, NetworkDisabledError, ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.results import ConnectorResult, format_timestamp
from genoarch_connectors.transports import Transport
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_translation.egress import Egress, OutboundRefused, outbound_findings
from genoarch_translation.inputs import CtgovSnapshot, CtgovStudy
from genoarch_translation.models import Outbound
from pydantic import ValidationError

from .assumptions import DEFAULTS, Assumptions
from .flags import format_flag

BASE_URL = "https://clinicaltrials.gov/api/v2/studies"
HOST = "clinicaltrials.gov"
REGISTRY = "clinicaltrials.gov"
FIXTURE_KIND = SYNTHETIC

# Egress key to parameter name. UNVERIFIED (S15 section 3): one wrapper schema and one third-party post.
PARAM_NAMES: Dict[str, str] = {
    "disease_term": "query.cond",
    "gene_symbol": "query.term",
    "keyword": "query.term",
    "nct_id": "query.term",
    "status_filter": "filter.overallStatus",
    "page_size": "pageSize",
    "page_token": "pageToken",
}
# The fields the parser reads from one record of a SYNTHETIC page, and nothing else. Contacts, sites and eligibility text have no entry on purpose.
STUDY_FIELDS: Tuple[str, ...] = (
    "id",
    "title",
    "study_type",
    "status",
    "phase",
    "first_posted",
    "status_verified_date",
    "enrollment",
    "enrollment_type",
    "last_update_posted",
    "mechanism_terms",
    "interventions",
    "outcomes",
    "conditions",
)
_SAFE_FIELD_NAME = re.compile(r"^[a-z][a-z0-9_]{0,40}$")  # a left-out field name is reported only when it has this plain shape

POLICY = AdapterPolicy(
    source="ClinicalTrials.gov API v2",
    host=HOST,
    base_url=BASE_URL,
    min_interval_s=0.5,
    rate_limit_note=(
        "Not stated in the pages read (UNVERIFIED); calls are spaced 0.5 s (S15 section 3, a pick of the specification). "
        "Register row L02A-45 cites about 50 requests per minute per address from a plan file, not verified."
    ),
    terms_note=(
        "Terms: the classic copy and the NLM web policy were read (register L02A-45); the modern terms page is script-rendered and unread (UNVERIFIED). "
        "Credit the source and show the processing date."
    ),
    licence_note=(
        "Register verdict ATTRIBUTION, so class B; the specification lists class A (unverified). "
        "The register wins until the owner decides (interface theme TH09)."
    ),
    licence_class="B",
    egress_level=E1,
    egress_note="Gene symbols, condition terms and opaque registry ids only (S15 section 4.6); never case data.",
    auth_note="No key.",
    plan_sections=("S15 3", "S15 4.6", "S15 9", "L02A-45"),
    unverified=(
        "Endpoint path and the parameter names query.cond, query.term, filter.overallStatus, pageSize and pageToken (S15 section 3)",
        "The syntax that joins several values in one parameter (the module joins with ' OR ')",
        "Every response field name and its nesting: the fixture is a flat SYNTHETIC page",
        "Whether record-history or snapshot access can replay a past date (S15 section 6): only existence by first-posted date is used",
        "The rate limit and the modern terms page",
    ),
)


def _unverified_flags() -> Tuple[str, ...]:
    return (
        format_flag("ctgov_api", "endpoint and parameter names read from secondary sources"),
        format_flag("ctgov_api", "response field names not read from the service"),
        format_flag("ctgov_terms", "modern terms page not read"),
        format_flag("ctgov_asof", "record history not available so existence only"),
    )


@dataclass(frozen=True, kw_only=True)
class CtgovPage(ConnectorResult):
    """One parsed page: the connector envelope plus the kept records, the next page marker and the names of the fields that were left out."""

    studies: Tuple[CtgovStudy, ...] = ()
    next_page: Optional[str] = None
    left_out: Tuple[str, ...] = ()


class CtgovStudiesAdapter(Adapter):
    """Builds the studies request and parses a SYNTHETIC page. Stateless; a transport sends."""

    name = "ctgov.studies"
    policy = POLICY
    fixture_kind = FIXTURE_KIND

    def build_request(  # type: ignore[override]
        self,
        *,
        gene_symbols: Sequence[str] = (),
        disease_terms: Sequence[str] = (),
        nct_ids: Sequence[str] = (),
        statuses: Sequence[str] = (),
        page_size: int = 50,
        page_token: Optional[str] = None,
    ) -> Request:
        payload = _payload(gene_symbols, disease_terms, nct_ids, statuses, page_size, page_token)
        problems = outbound_findings(payload)
        if problems:
            raise OutboundRefused(*problems[0])
        params: List[Tuple[str, str]] = []
        cond = sorted(set(disease_terms))
        term = sorted(set(gene_symbols)) + sorted(set(nct_ids))
        if cond:
            params.append((PARAM_NAMES["disease_term"], " OR ".join(cond)))
        if term:
            params.append((PARAM_NAMES["gene_symbol"], " OR ".join(term)))
        if statuses:
            params.append((PARAM_NAMES["status_filter"], ",".join(sorted(set(statuses)))))
        params.append((PARAM_NAMES["page_size"], str(page_size)))
        if page_token:
            params.append((PARAM_NAMES["page_token"], page_token))
        return make_request("GET", BASE_URL, params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> CtgovPage:  # type: ignore[override]
        body = self._json(response, request)
        top = require_mapping(body, "page")
        records = require_list(top.get("studies"), "studies")
        studies: List[CtgovStudy] = []
        left_out: set = set()
        for index, record in enumerate(records):
            item = require_mapping(record, f"studies[{index}]")
            kept = {k: item[k] for k in STUDY_FIELDS if k in item}
            left_out.update((k if _SAFE_FIELD_NAME.match(str(k)) else "other_field") for k in item if k not in STUDY_FIELDS)
            try:
                studies.append(CtgovStudy.model_validate(kept))
            except ValidationError:
                raise ParseError(f"record {index} does not fit the study shape") from None
        total = as_int(top.get("total"))
        nxt = as_str(top.get("next_page")) or None
        envelope = self._envelope(request, response, retrieved_at, returned_count=len(studies), total_count=total, truncated=nxt is not None)
        return CtgovPage(studies=tuple(studies), next_page=nxt, left_out=tuple(sorted(left_out)), **envelope)


def _payload(
    gene_symbols: Sequence[str], disease_terms: Sequence[str], nct_ids: Sequence[str], statuses: Sequence[str], page_size: int, page_token: Optional[str]
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {}
    if gene_symbols:
        payload["gene_symbol"] = sorted(set(gene_symbols))
    if disease_terms:
        payload["disease_term"] = sorted(set(disease_terms))
    if nct_ids:
        payload["nct_id"] = sorted(set(nct_ids))
    if statuses:
        payload["status_filter"] = sorted(set(statuses))
    payload["page_size"] = page_size
    if page_token:
        payload["page_token"] = page_token
    return payload


class PageReplay:
    """A transport for examples and tests: it serves SYNTHETIC pages in order, marks them as replays and keeps the requests it saw."""

    def __init__(self, pages: Sequence[Mapping[str, Any]]) -> None:
        self._bodies = [page_fixture_body(page) for page in pages]
        self.requests: List[Request] = []

    def send(self, request: Request) -> Response:
        self.requests.append(request)
        if len(self.requests) > len(self._bodies):
            raise FixtureMissingError("no page left in the replay")
        return Response(200, (("content-type", "application/json"),), self._bodies[len(self.requests) - 1], "replay:SYNTHETIC")


class RefusingTransport:
    """The default transport: it refuses every request. A live read needs a person who has read the terms and a transport that is injected."""

    def send(self, request: Request) -> Response:
        raise NetworkDisabledError("no live client for ClinicalTrials.gov is wired in this package; inject a transport (terms unread, UNVERIFIED)")


@dataclass(frozen=True)
class SnapshotResult:
    """What a lookup returns: the snapshot (``None`` when the service could not be reached), the outbound records, counts and labels."""

    status: str  # "queried" or "not_queried"
    snapshot: Optional[CtgovSnapshot]
    outbound: Tuple[Outbound, ...]
    requests: int
    left_out: Tuple[str, ...]
    error_class: Optional[str]
    pages: Tuple[CtgovPage, ...]
    unverified: Tuple[str, ...]
    assumed: Dict[str, Any]


def _pace(sleep: Callable[[float], None], monotonic: Callable[[], float], last: Optional[float], gap: float) -> float:
    now = monotonic()
    if last is not None and now - last < gap:
        sleep(gap - (now - last))
        now = monotonic()
    return now


def fetch_snapshot(
    transport: Optional[Transport] = None,
    *,
    clock: Callable[[], datetime],
    pin_id: int,
    gene_symbols: Sequence[str] = (),
    disease_terms: Sequence[str] = (),
    seed_ids: Sequence[str] = (),
    statuses: Sequence[str] = (),
    assumptions: Assumptions = DEFAULTS,
    egress: Optional[Egress] = None,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> SnapshotResult:
    """Page through the topic query, then one request for the ids S11 passes on, within the request budget; return a ``CtgovSnapshot`` for the assembler.

    The service being down is not an error: the result says ``not_queried`` with the error class only. The mode is ``snapshot`` when every page came from a
    replay and ``live`` otherwise. ``api_docs_verified`` stays ``False`` (the official documentation was not read).
    """
    send = transport if transport is not None else RefusingTransport()
    adapter = CtgovStudiesAdapter()
    guard = egress if egress is not None else Egress()
    stamp = assumptions.stamp("ctgov_licence_class", "ctgov_min_interval_s", "ctgov_max_requests", "ctgov_page_size")
    budget = assumptions.ctgov_max_requests
    pages: List[CtgovPage] = []
    outbound: List[Outbound] = []
    last: Optional[float] = None
    requests = 0
    error: Optional[str] = None
    truncated = False
    plans: List[Dict[str, Any]] = []
    if gene_symbols or disease_terms:
        plans.append({"gene_symbols": gene_symbols, "disease_terms": disease_terms, "nct_ids": (), "statuses": statuses})
    if seed_ids:
        plans.append({"gene_symbols": (), "disease_terms": (), "nct_ids": seed_ids, "statuses": ()})
    for plan in plans:
        token: Optional[str] = None
        while True:
            if requests >= budget:
                truncated = True
                break
            request = adapter.build_request(page_size=assumptions.ctgov_page_size, page_token=token, **plan)
            outbound.append(
                guard.send(
                    _payload(plan["gene_symbols"], plan["disease_terms"], plan["nct_ids"], plan["statuses"], assumptions.ctgov_page_size, token), "ctgov"
                )
            )
            last = _pace(sleep, monotonic, last, assumptions.ctgov_min_interval_s)
            requests += 1
            try:
                response = send.send(request)
                page = adapter.parse_response(request, response, retrieved_at=format_timestamp(clock()))
            except ConnectorError as exc:
                error = type(exc).__name__
                break
            pages.append(page)
            token = page.next_page
            if token is None:
                break
        if error:
            break
    flags = _unverified_flags()
    if error and not pages:
        return SnapshotResult("not_queried", None, tuple(outbound), requests, (), error, (), flags, stamp)
    studies: Dict[str, CtgovStudy] = {}
    for page in pages:
        for study in page.studies:
            studies.setdefault(study.id, study)
    genes = sorted(set(gene_symbols))
    kept = tuple(
        sorted(
            ((s.model_copy(update={"matched_gene": genes[0]}) if len(genes) == 1 and s.matched_gene is None else s) for s in studies.values()),
            key=lambda s: s.id,
        )
    )
    total = pages[0].total_count if pages else None
    live = any(not page.origin.startswith("replay:") for page in pages)
    snapshot = CtgovSnapshot(
        registry=REGISTRY,
        mode="live" if live else "snapshot",
        pin_id=pin_id,
        retrieved_at=clock(),
        query={"cond": sorted(set(disease_terms)), "term": genes + sorted(set(seed_ids))},
        studies=list(kept),
        api_docs_verified=False,
        n_total=total,
        truncated=truncated or bool(error) or any(p.truncated for p in pages[-1:]),
    )
    left = tuple(sorted({name for page in pages for name in page.left_out}))
    return SnapshotResult("queried", snapshot, tuple(outbound), requests, left, error, tuple(pages), flags, stamp)


def apply_first_posted_filter(snapshot: CtgovSnapshot, asof: date) -> Tuple[CtgovSnapshot, Tuple[str, ...]]:
    """The snapshot without the rows first posted after the as-of date, and the ids that were dropped (S15 sections 4.6 and 6).

    Status and enrolment of the kept rows stay as retrieved: the assembler marks the section ``existence_only`` when the as-of date is before the run date.
    """
    kept = [s for s in snapshot.studies if s.first_posted <= asof]
    dropped = tuple(sorted(s.id for s in snapshot.studies if s.first_posted > asof))
    return snapshot.model_copy(update={"studies": kept}), dropped


def page_fixture_body(page: Mapping[str, Any]) -> bytes:
    """The bytes of a SYNTHETIC page, for building a replay fixture in a test or an example (compact JSON, sorted keys)."""
    return json.dumps(page, sort_keys=True, separators=(",", ":")).encode("utf-8")
