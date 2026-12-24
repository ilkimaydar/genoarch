"""Europe PMC REST search adapter (metadata only).

Endpoint source: A4 section 2.9 (`GET .../europepmc/webservices/rest/search?query=...&format=json&pageSize=...`) and SB3
section 3, which documents the `resultType=lite` fields. Pacing and per-article licence rules: tracker rows CE-023 and
CE-064. Request and response shapes were read from recorded responses (fixtures/recorded); see each fixture's header.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..egress import require_choice, require_cursor_mark, require_page_size, require_search_text
from ..errors import ParseError
from ..fixtures_io import RECORDED
from ..policy import E1, AdapterPolicy
from ..results import ConnectorResult, licence_class_for_text
from ..wire import Request, Response, make_request
from .base import Adapter, as_int, as_str, as_year, require_list, require_mapping

SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
RESULT_TYPES = ("lite", "core")
MAX_PAGE_SIZE = 100

EUROPE_PMC_POLICY = AdapterPolicy(
    source="Europe PMC REST",
    host="www.ebi.ac.uk",
    base_url="https://www.ebi.ac.uk/europepmc/webservices/rest/",
    min_interval_s=1.0,
    rate_limit_note=(
        "No limit is published (A4 section 2.9). This package paces at one request per second per host, the self-limit in "
        "CE-023 and CE-064. Call from the thin server only."
    ),
    terms_note=(
        "Use of the public API means accepting the Europe PMC Privacy Notice (A4 section 2.9). Metadata only: abstracts, "
        "affiliations and author identifiers are dropped and full text is never fetched. Full text may not be cached or "
        "re-served without checking the article's licence (A4 section 2.9, CE-064)."
    ),
    licence_note=(
        "Licence is per article (A4 section 2.9, CE-064). The metadata returned here is class B (attribution). Each record's "
        "`text_licence_class` governs any use of its abstract or full text: CC0 or public domain A, CC BY B, CC BY-SA C, anything "
        "else or missing D. That mapping is PROPOSED; the owner confirms it."
    ),
    licence_class="B",
    egress_level=E1,
    egress_note=(
        "The query holds public identifiers only (a gene, a disease or a drug name). No phenotype terms and no free text about a person ever go to a "
        "literature query (SB3-D6). A variant string is an E2 egress and is refused unless egress_gate_passed=True after the consent-ledger check; that "
        "flag is not consent."
    ),
    auth_note="None. No API key and no contact address are sent.",
    plan_sections=("A4 2.9", "SB3 section 3", "CE-023", "CE-064", "A10 4.1"),
    unverified=(
        "Europe PMC publishes no rate limit; the 1 request per second figure is the project's self-limit",
        "Terms beyond the Privacy Notice sentence in A4 were not read",
        "The Annotations API and full-text endpoints are not covered (CE-064: the Annotations API could not be read)",
        "The `license` field was seen only in resultType=core records and only on some of them; whether lite ever carries it is not known",
        "The mapping from a licence string to class A, B, C or D is this package's proposal (A10 4.1 gives the classes, not the mapping)",
    ),
)


@dataclass(frozen=True)
class EuropePmcRecord:
    """One bibliographic record. No abstract, affiliation, author id or full-text link is kept."""

    source: str
    id: str
    pmid: str | None
    pmcid: str | None
    doi: str | None
    title: str
    author_string: str
    journal: str
    pub_year: int | None
    pub_types: tuple[str, ...]
    is_open_access: bool | None
    cited_by_count: int | None
    first_publication_date: str | None
    first_index_date: str | None
    licence: str | None
    text_licence_class: str
    retracted: bool


@dataclass(frozen=True, kw_only=True)
class EuropePmcResult(ConnectorResult):
    """A page of records. `next_cursor_mark` is None when this was the last page."""

    result_type: str
    records: tuple[EuropePmcRecord, ...]
    next_cursor_mark: str | None


class EuropePmcSearch(Adapter):
    """`GET /search` with `format=json`: bibliographic metadata for a query, one page per call, cursor paging."""

    name = "europepmc.search"
    policy = EUROPE_PMC_POLICY
    fixture_kind = RECORDED

    def build_request(
        self,
        *,
        query: str,
        page_size: int = 25,
        result_type: str = "lite",
        cursor_mark: str = "*",
        egress_gate_passed: bool = False,
    ) -> Request:
        """Validate the inputs and build the GET request. `cursor_mark` is '*' for page one, then each response's `next_cursor_mark`."""
        params: dict[str, Any] = {
            "query": require_search_text(query, allow_variant=egress_gate_passed is True),
            "format": "json",
            "pageSize": require_page_size(page_size, low=1, high=MAX_PAGE_SIZE),
            "resultType": require_choice(result_type, RESULT_TYPES, "result type"),
            "cursorMark": require_cursor_mark(cursor_mark),
        }
        return make_request("GET", SEARCH_URL, params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> EuropePmcResult:
        """Parse a lite or core page. `hitCount` is required; each record needs an `id` and a `source`."""
        body = require_mapping(self._json(response, request), "response")
        hit_count = as_int(body.get("hitCount"))
        if hit_count is None:
            raise ParseError("response has no numeric hitCount")
        items = require_list(require_mapping(body.get("resultList"), "resultList").get("result"), "resultList.result")
        records = tuple(_record(require_mapping(item, "result item")) for item in items)
        params = dict(request.params)
        page_size = as_int(params.get("pageSize")) or 0
        cursor = as_str(body.get("nextCursorMark")) or None
        return EuropePmcResult(
            **self._envelope(
                request,
                response,
                retrieved_at,
                returned_count=len(records),
                total_count=hit_count,
                truncated=len(records) < hit_count,
                release=as_str(body.get("version")) or None,
            ),
            result_type=params.get("resultType", "lite"),
            records=records,
            next_cursor_mark=cursor if records and len(records) >= page_size else None,
        )


def _journal(item: dict[str, Any]) -> str:
    """lite carries `journalTitle`; core nests it under `journalInfo.journal`."""
    if as_str(item.get("journalTitle")):
        return as_str(item.get("journalTitle"))
    info = item.get("journalInfo")
    journal = info.get("journal") if isinstance(info, dict) else None
    if isinstance(journal, dict):
        return as_str(journal.get("title")) or as_str(journal.get("medlineAbbreviation"))
    return ""


def _pub_types(item: dict[str, Any]) -> tuple[str, ...]:
    """lite joins the types with '; ' in one string; core lists them under `pubTypeList.pubType`."""
    listed = item.get("pubTypeList")
    if isinstance(listed, dict) and isinstance(listed.get("pubType"), list):
        return tuple(as_str(t).strip() for t in listed["pubType"] if as_str(t).strip())
    return tuple(part.strip() for part in as_str(item.get("pubType")).split(";") if part.strip())


def _yes_no(value: Any) -> bool | None:
    text = as_str(value).upper()
    return True if text == "Y" else False if text == "N" else None


def _record(item: dict[str, Any]) -> EuropePmcRecord:
    record_id = as_str(item.get("id"))
    source = as_str(item.get("source"))
    if not record_id or not source:
        raise ParseError("a result item has no id or source")
    year = as_str(item.get("pubYear"))
    pub_types = _pub_types(item)
    licence = as_str(item.get("license")).strip() or None
    return EuropePmcRecord(
        source=source,
        id=record_id,
        pmid=as_str(item.get("pmid")) or None,
        pmcid=as_str(item.get("pmcid")) or None,
        doi=as_str(item.get("doi")) or None,
        title=as_str(item.get("title")).strip(),
        author_string=as_str(item.get("authorString")).strip(),
        journal=_journal(item),
        pub_year=as_year(year),
        pub_types=pub_types,
        is_open_access=_yes_no(item.get("isOpenAccess")),
        cited_by_count=as_int(item.get("citedByCount")),
        first_publication_date=as_str(item.get("firstPublicationDate")) or None,
        first_index_date=as_str(item.get("firstIndexDate")) or None,
        licence=licence,
        text_licence_class=licence_class_for_text(licence),
        retracted=any(t.lower() == "retracted publication" for t in pub_types),
    )
