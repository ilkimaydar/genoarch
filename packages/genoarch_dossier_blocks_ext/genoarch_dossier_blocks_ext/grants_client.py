"""SB12-19 leftovers: a replay-fixture client for Grants.gov search, on ``genoarch_connectors`` (15f).

Documented in SB12 section 3: ``POST https://api.grants.gov/v1/api/search2`` with a JSON body, no key, calls spaced 0.5 s, record keys id, number,
title, agencyCode, oppStatus, openDate (MM/DD/YYYY) and closeDate (may be empty), titles with HTML entities. UNVERIFIED: the key that wraps the
record list in a response, the value format of ``oppStatuses`` (a pipe-joined string is assumed) and the terms page, which was not read. Queries
carry only the closed outbound keys (the disease term, the generic phrase, the status filter, a page size). A busy or refusing service ends the
block FAILED with the connector's own words, no retry and no workaround (SB12 section 7). A run as of a date before the run date makes no call
(SB12 section 6, F08). SB12-D10 default (DEFAULT_ASSUMED): 15f stays ``later`` with Grants.gov only; NIH RePORTER is not built (its fields, limits
and terms are UNVERIFIED).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from genoarch_connectors import SYNTHETIC, ReplayTransport, Transport, fetch
from genoarch_connectors.adapters.base import Adapter
from genoarch_connectors.errors import ConnectorError, EgressRefusedError, ParseError
from genoarch_connectors.fixtures_io import Fixture
from genoarch_connectors.policy import AdapterPolicy
from genoarch_connectors.results import content_hash
from genoarch_connectors.wire import Request, Response, canonical_json_bytes, make_request
from genoarch_translation import BlockCase, Egress
from genoarch_translation.builders import build_s15f
from genoarch_translation.egress import outbound_findings
from genoarch_translation.inputs import GrantsRecord, GrantsResponse
from genoarch_translation.models import S15fOutput
from pydantic import ValidationError

from .base import Clock, Ext, Sleeper, unverified
from .defaults import DEFAULT_SETTINGS, DefaultLabel, DefaultSettings, label, licence_label

SEARCH_URL = "https://api.grants.gov/v1/api/search2"
SPACING_SECONDS = 0.5
STATUSES = ("forecasted", "posted")
GENERIC_PHRASE = "rare disease"  # SB12 4.6 step 1: the generic rare-disease phrase
RESPONSE_RECORDS_KEY = "records"  # UNVERIFIED: the real wrapper key was not read
DEFAULT_ROWS = 25
BODY_KEYS = (
    "keyword",
    "oppNum",
    "cfda",
    "agencies",
    "oppStatuses",
    "eligibilities",
    "fundingCategories",
    "fundingInstruments",
    "rows",
    "startRecordNum",
    "sortBy",
)
_RECORD_KEYS = ("id", "number", "title", "agencyCode", "oppStatus", "openDate", "closeDate")

POLICY = AdapterPolicy(
    source="Grants.gov search2",
    host="api.grants.gov",
    base_url=SEARCH_URL,
    min_interval_s=SPACING_SECONDS,
    rate_limit_note="no key; the skill helper spaces calls 0.5 s (SB12 section 3)",
    terms_note="the terms page of the API was not read; the non-endorsement notice is required and printed verbatim by the 15f block",
    licence_note="UNVERIFIED: terms unread, so the source is treated as restricted until a person reads them",
    licence_class="D",
    egress_level="E1",
    egress_note="a disease term or a generic phrase, a status filter and a page size only",
    auth_note="no key",
    plan_sections=("SB12 section 3", "SB12 section 4.6"),
    unverified=("wrapper key of the response", "value format of oppStatuses", "terms page", "page size limits"),
)


@dataclass(frozen=True)
class GrantsPage:
    records: Tuple[GrantsRecord, ...]
    total: Optional[int]
    retrieved_at: str
    content_hash: str
    origin: str


class GrantsSearchAdapter(Adapter):
    """Request builder and parser for one search page. Never sends."""

    name = "grants.search2"
    policy = POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, **params: Any) -> Request:
        keyword = params.get("keyword")
        statuses = tuple(params.get("statuses", STATUSES))
        rows = int(params.get("rows", DEFAULT_ROWS))
        start = int(params.get("start", 0))
        payload = {"keyword": keyword, "status_filter": list(statuses), "page_size": rows}
        if outbound_findings(payload) or not set(statuses) <= set(STATUSES) or start < 0:
            raise EgressRefusedError("the query holds a field or value that may not leave the platform")
        body = {"keyword": keyword, "oppStatuses": "|".join(statuses), "rows": rows, "startRecordNum": start}
        return make_request("POST", SEARCH_URL, headers={"Content-Type": "application/json", "Accept": "application/json"}, body=canonical_json_bytes(body))

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> GrantsPage:
        body = self._json(response, request)
        raw = body.get(RESPONSE_RECORDS_KEY) if isinstance(body, dict) else None
        if not isinstance(raw, list):
            raise ParseError("expected a list of records under the wrapper key (UNVERIFIED against the real API)")
        records: List[GrantsRecord] = []
        for item in raw:
            if not isinstance(item, dict):
                raise ParseError("a record is not an object")
            try:
                records.append(GrantsRecord.model_validate({k: (item.get(k) or None) if k in ("openDate", "closeDate") else item.get(k) for k in _RECORD_KEYS}))
            except ValidationError:
                raise ParseError("a record does not have the documented keys") from None
        total = body.get("total")
        return GrantsPage(
            tuple(records),
            total if isinstance(total, int) and not isinstance(total, bool) else None,
            retrieved_at,
            content_hash(response.body),
            response.origin,
        )


class GrantsRun(Ext):
    status: str
    n_calls: int
    sleeps: List[float]
    n_records: int
    message: Optional[str] = None
    release: str
    default_assumed: List[DefaultLabel]
    unverified: List[str]


def fetch_grants(
    case: BlockCase,
    transport: Transport,
    *,
    clock: Clock,
    sleep: Sleeper,
    settings: DefaultSettings = DEFAULT_SETTINGS,
    egress: Optional[Egress] = None,
) -> Tuple[GrantsRun, S15fOutput]:
    """Query for the disease term and the generic phrase (statuses forecasted and posted), then build the 15f block with the sibling builder."""
    if settings.d10_funding_release == "r2_plus_reporter":
        raise NotImplementedError("NIH RePORTER is not built: its fields, limits and terms are UNVERIFIED (SB12-D10)")
    egress = egress or Egress()
    adapter = GrantsSearchAdapter()
    release = {"later": "Later", "r2_grants_only": "R2"}[settings.d10_funding_release]
    moment = clock()
    keywords = [case.disease.label if case.disease else GENERIC_PHRASE, GENERIC_PHRASE]
    sleeps: List[float] = []
    records: Dict[str, GrantsRecord] = {}
    status, message, calls = "SUCCEEDED", None, 0
    if case.knowledge_asof < case.run_date:
        status = "SKIPPED"
    else:
        for index, keyword in enumerate(dict.fromkeys(keywords)):
            if index:
                sleeps.append(SPACING_SECONDS)
                sleep(SPACING_SECONDS)
            calls += 1
            try:
                page = fetch(adapter, transport, clock=clock, keyword=keyword, statuses=STATUSES)
            except ConnectorError as error:
                status, message = "FAILED", str(error)
                break
            records.update({r.id: r for r in page.records})
    response = GrantsResponse(
        source="grants.gov",
        pin_id=case.pins["grants"],
        retrieved_at=moment,
        query={"keyword": list(dict.fromkeys(keywords)), "status_filter": list(STATUSES)},
        records=sorted(records.values(), key=lambda r: r.number),
    )
    run = GrantsRun(
        status=status,
        n_calls=calls,
        sleeps=sleeps,
        n_records=len(records),
        message=message,
        release=release,
        default_assumed=[label("SB12-D10", settings), licence_label("LICENCE:grants.gov")],
        unverified=[unverified("15f", "grants_response_wrapper_key"), unverified("15f", "opp_statuses_value_format"), unverified("15f", "reporter_not_built")],
    )
    if status == "FAILED":
        base = build_s15f(case, response.model_copy(update={"records": []}), egress=Egress()).model_dump()
        base.update(status="FAILED", abstentions=[], outbound_queries=[])
        return run, S15fOutput.model_validate(base)
    return run, build_s15f(case, response, egress=egress)


def replay_transport_for(pages: Dict[str, Sequence[Dict[str, Any]]]) -> ReplayTransport:
    """A replay transport serving one synthetic page per keyword (``{keyword: [record dicts]}``), with the wrapper key of this module."""
    adapter = GrantsSearchAdapter()
    fixtures = []
    for keyword, records in sorted(pages.items()):
        request = adapter.build_request(keyword=keyword, statuses=STATUSES)
        body = json.dumps({RESPONSE_RECORDS_KEY: list(records), "total": len(records)}, sort_keys=True).encode("utf-8")
        fixtures.append(
            Fixture(SYNTHETIC, f"synthetic-grants-{len(fixtures)}", adapter.name, request, Response(200, (("content-type", "application/json"),), body))
        )
    return ReplayTransport(fixtures)
