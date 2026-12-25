"""Europe PMC, PubMed and Crossref clients over injected transports: limiter, back-off, cache, egress classes, ledger rows (backlog SB3-11, owner
decision SB3-D6).

Nothing here opens a connection. Every client takes a `genoarch_connectors` transport; the tests and the worked example use a replay transport with SYNTHETIC
fixtures, and the live transport of that package refuses to send unless GENOARCH_ALLOW_NETWORK=1 is set (not used here). The Europe PMC and PubMed requests are
built by the adapters of `genoarch_connectors`; the Crossref adapter below is this package's own (the connectors package has none), written against
SB3 section 3:
`GET works/{DOI}` shows `updated-by` with type, label and source (read live there). Where the date of a notice sits inside an entry is UNVERIFIED, so a notice
without a readable date makes the lookup `unchecked`, never `clear`.

Under the recorded default (DEFAULT_ASSUMED, SB3-D6) a gene query is E1; a query that names a variant is E2 and needs a consent that carries a ledger
id; nothing that
holds phenotype terms, free text, sex or age is ever sent (the connectors refuse it as well). No contact address, key or token goes into any request.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Literal, Mapping, Optional, Sequence, Tuple

from genoarch_connectors import ConnectorResult, EuropePmcSearch, Fixture, NcbiESearch, ReplayTransport, Transport, fetch
from genoarch_connectors.adapters.base import Adapter, as_str, require_list, require_mapping
from genoarch_connectors.adapters.europepmc import EuropePmcRecord
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError, ParseError, UpstreamError, UpstreamUnavailableError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_mito_validity import (
    CachedSource,
    EgressConsent,
    LiteratureRecord,
    RateLimited,
    RetryingSource,
    SourceQuery,
    SourceResult,
    UpdateNotice,
    query_digest,
)

from ._base import Strict
from .assumed import DEFAULT_SETTINGS, Settings
from .textmining import all_forms

# Minimum seconds between two requests to one host. Europe PMC: the project's own limit of 1 request per second (SB3 section 3; no published limit). PubMed: 3
# requests per second (SB3 section 3, L02A-51), so one in 0.34 s. Crossref: 1 request per second (the common brief).
DEFAULT_INTERVALS: Dict[str, float] = {"www.ebi.ac.uk": 1.0, "eutils.ncbi.nlm.nih.gov": 0.34, "api.crossref.org": 1.0}
BACKOFF_SECONDS = (2.0, 4.0, 8.0, 16.0, 16.0)  # the common brief: 2, 4, 8, 16 s, at most 5 retries
_DOI = re.compile(r"^10\.[0-9]{4,9}/[^\s?#]{1,100}$")
_PMID = re.compile(r"^[1-9][0-9]{0,8}$")
_NOTICE_TYPE = re.compile(r"^[a-z][a-z_-]{1,31}$")
MAX_FORMS_IN_QUERY = 6


# ----------------------------------------------------------------------------- limiter, audit, ledger
class RequestLimiter:
    """Keeps at least `min_interval_s` between two calls of `wait`. The clock and the sleep are injected, so a test never waits."""

    def __init__(self, min_interval_s: float, clock: Callable[[], float], sleep: Callable[[float], None]) -> None:
        if min_interval_s < 0:
            raise ValueError("the interval is not negative")
        self._interval = min_interval_s
        self._clock = clock
        self._sleep = sleep
        self._last: Optional[float] = None

    def wait(self) -> float:
        """Sleep until the interval since the previous call has passed; return the seconds slept (0.0 for the first call)."""
        now = self._clock()
        slept = 0.0
        if self._last is not None:
            remaining = self._last + self._interval - now
            if remaining > 0:
                self._sleep(remaining)
                slept, now = remaining, now + remaining
        self._last = now
        return slept


class PacedTransport:
    """Wraps a transport: waits per host through a limiter and keeps every request that left (no body, no header values beyond Accept) in `sent`."""

    def __init__(self, inner: Transport, clock: Callable[[], float], sleep: Callable[[float], None], intervals: Optional[Mapping[str, float]] = None) -> None:
        self._inner = inner
        self._clock = clock
        self._sleep = sleep
        self._intervals = dict(DEFAULT_INTERVALS if intervals is None else intervals)
        self._limiters: Dict[str, RequestLimiter] = {}
        self.sent: List[Request] = []

    def send(self, request: Request) -> Response:
        """Pace by host, record the request, pass it on."""
        host = request.host
        if host in self._intervals:
            self._limiters.setdefault(host, RequestLimiter(self._intervals[host], self._clock, self._sleep)).wait()
        self.sent.append(request)
        return self._inner.send(request)


class LedgerRow(Strict):
    """One request that was sent: the host, the egress class, the SHA-256 of the query text and the consent ledger id (E2 only)."""

    host: str
    egress: Literal["E1", "E2"]
    text_sha256: str
    ledger_id: Optional[str]


class RequestLog:
    """The ledger rows of a run and counters for what the clients dropped or could not read. Plain data, no clock."""

    def __init__(self) -> None:
        self.rows: List[LedgerRow] = []
        self.dropped_no_date = 0
        self.unreadable_pages = 0

    def add(self, host: str, query: SourceQuery, ledger_id: Optional[str]) -> None:
        """Append one row for a query as it was sent."""
        self.rows.append(LedgerRow(host=host, egress=query.egress, text_sha256=query_digest(query.text), ledger_id=ledger_id))


def a8_findings(requests: Sequence[Request]) -> List[str]:
    """Acceptance test A8 over the requests that actually left: indexes of requests whose query text the connectors' egress rules would refuse as phenotype,
    free text, a contact address or a URL. An empty list means clean (variant strings are allowed here because E2 is checked by the ledger rows)."""
    from genoarch_connectors.egress import require_search_text

    bad: List[str] = []
    for index, request in enumerate(requests):
        for name, value in request.params:
            if name in ("query", "term"):
                try:
                    require_search_text(value, allow_variant=True)
                except EgressRefusedError:
                    bad.append(f"request {index}: {name}")
    return bad


def with_backoff(call: Callable[[], Any], sleep: Callable[[float], None]) -> Any:
    """Run `call`; on `RateLimited` wait 2, 4, 8, 16 and 16 seconds and try again, at most 5 retries; then raise `RateLimited`."""
    for attempt in range(len(BACKOFF_SECONDS) + 1):
        try:
            return call()
        except RateLimited:
            if attempt == len(BACKOFF_SECONDS):
                raise
            sleep(BACKOFF_SECONDS[attempt])
    raise RateLimited()  # pragma: no cover - the loop always returns or raises


# ----------------------------------------------------------------------------- Crossref adapter (this package's own)
CROSSREF_POLICY = AdapterPolicy(
    source="Crossref REST",
    host="api.crossref.org",
    base_url="https://api.crossref.org/",
    min_interval_s=1.0,
    rate_limit_note="1 request per second (the common brief). No published limit was read.",
    terms_note="UNVERIFIED: SB3 section 3 notes that no licence-register row exists for Crossref.",
    licence_note="UNVERIFIED: no register row; treated as class D until a person reads the terms.",
    licence_class="D",
    egress_level=E1,
    egress_note="The request holds a DOI, a public identifier of a publication, and nothing else: no contact address, no parameters.",
    auth_note="None. No mailto parameter, key or token is sent.",
    plan_sections=("SB3 section 3", "SB3 section 4d"),
    unverified=(
        "where the date of an updated-by entry sits (this package reads updated.date-parts)",
        "the full list of notice types",
        "the terms and licence of the service",
    ),
)


@dataclass(frozen=True)
class CrossrefNotice:
    """One `updated-by` entry: its type, label, source and the date of the notice (None when no readable date was found)."""

    type: str
    label: str
    source: str
    date: Optional[str]


@dataclass(frozen=True, kw_only=True)
class CrossrefStatusResult(ConnectorResult):
    """The notices of one work. An empty tuple means the service listed none."""

    doi: str
    notices: Tuple[CrossrefNotice, ...]


def _date_of(entry: Mapping[str, Any]) -> Optional[str]:
    updated = entry.get("updated")
    parts = updated.get("date-parts") if isinstance(updated, dict) else None
    if (
        isinstance(parts, list)
        and parts
        and isinstance(parts[0], list)
        and len(parts[0]) == 3
        and all(isinstance(p, int) and not isinstance(p, bool) for p in parts[0])
    ):
        year, month, day = parts[0]
        text = f"{year:04d}-{month:02d}-{day:02d}"
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return None
        return text
    return None


class CrossrefWorks(Adapter):
    """`GET /works/{DOI}`: the notices that update a work. SYNTHETIC fixtures only in this package; no live check was made."""

    name = "crossref.works"
    policy = CROSSREF_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, doi: str) -> Request:
        """The GET request for one DOI; a DOI that does not have the plain 10.xxxx/suffix shape is refused before anything is built."""
        if not isinstance(doi, str) or not _DOI.match(doi):
            raise InvalidArgumentError("the DOI must be written 10.xxxx/suffix without a query or fragment")
        return make_request("GET", "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/()-._:;"), headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> CrossrefStatusResult:
        """Read `message.updated-by`. A missing list means no notices; an entry that is not an object is a parse error."""
        body = require_mapping(self._json(response, request), "response")
        message = require_mapping(body.get("message"), "message")
        entries = message.get("updated-by")
        notices: List[CrossrefNotice] = []
        for entry in require_list(entries, "updated-by") if entries is not None else []:
            item = require_mapping(entry, "updated-by entry")
            notices.append(
                CrossrefNotice(type=as_str(item.get("type")).lower(), label=as_str(item.get("label")), source=as_str(item.get("source")), date=_date_of(item))
            )
        doi = as_str(message.get("DOI")).lower() or urllib.parse.unquote(request.url.rsplit("/works/", 1)[-1]).lower()
        return CrossrefStatusResult(**self._envelope(request, response, retrieved_at, returned_count=len(notices)), doi=doi, notices=tuple(notices))


# ----------------------------------------------------------------------------- the status lookup the 4d engine calls
StatusLookup = Callable[[str], Optional[Sequence[UpdateNotice]]]


class CrossrefStatusClient:
    """Looks up the notices of a DOI through a transport, with a cache of the answers that were read and back-off on a rate limit.

    `lookup` returns the notices (possibly none) or None when the answer cannot be trusted: unknown DOI, service down, unreadable body, a notice with
    no readable date
    or a type that is not a lower-case word. None makes the record `unchecked` in the 4d output. Failures are not cached.
    """

    def __init__(self, transport: Transport, clock: Callable[[], datetime], sleep: Callable[[float], None], log: Optional[RequestLog] = None) -> None:
        self._transport = transport
        self._clock = clock
        self._sleep = sleep
        self._log = log
        self._cache: Dict[str, Tuple[UpdateNotice, ...]] = {}
        self.requests = 0

    def lookup(self, doi: str) -> Optional[Tuple[UpdateNotice, ...]]:
        """The notices for one DOI; repeats are served from the cache."""
        key = doi.lower()
        if key in self._cache:
            return self._cache[key]

        def call() -> Optional[Tuple[UpdateNotice, ...]]:
            self.requests += 1
            try:
                result = fetch(CrossrefWorks(), self._transport, clock=self._clock, doi=doi)
            except UpstreamUnavailableError as exc:
                if exc.status == 429:
                    raise RateLimited() from None
                return None
            except (UpstreamError, ParseError, InvalidArgumentError):
                return None
            notices: List[UpdateNotice] = []
            for item in result.notices:
                if item.date is None or not _NOTICE_TYPE.match(item.type):
                    return None
                notices.append(UpdateNotice(type=item.type, date=item.date))
            return tuple(notices)

        try:
            answer = with_backoff(call, self._sleep)
        except RateLimited:
            return None
        if answer is not None:
            self._cache[key] = answer
        return answer


# ----------------------------------------------------------------------------- Europe PMC source
def europe_pmc_query(query: SourceQuery) -> str:
    """The query text: the gene, quoted; for E2 also the variant forms (at most six, shortest first), quoted and joined with OR. Syntax UNVERIFIED
    beyond the quoted gene."""
    text = f'"{query.gene}"'
    if query.egress == "E2" and query.variant:
        forms = sorted(all_forms(query.variant), key=lambda f: (len(f), f))[:MAX_FORMS_IN_QUERY]
        if forms:
            text += " AND (" + " OR ".join(f'"{form}"' for form in forms) + ")"
    return text


def to_literature_record(record: EuropePmcRecord) -> Optional[LiteratureRecord]:
    """A 4d record from a Europe PMC record, or None when it cannot be one: no usable id, or no first index date or first publication date.

    Only the title is text here (the connectors drop abstracts), so `match_basis` is `gene_only`: nothing was seen of an abstract or full text.
    `lookup_ok` is False because Europe PMC gives no update notices; the Crossref lookup decides the status.
    """
    if record.pmid and _PMID.match(record.pmid):
        record_id = f"PMID:{record.pmid}"
    elif record.source == "PPR" and re.match(r"^[A-Za-z0-9]{1,20}$", record.id):
        record_id = f"PPR:{record.id}"
    else:
        return None
    if not record.first_index_date or not record.first_publication_date:
        return None
    doi = record.doi if record.doi and _DOI.match(record.doi) else None
    try:
        return LiteratureRecord(
            id=record_id,
            doi=doi,
            first_index=record.first_index_date,
            first_pub=record.first_publication_date,
            oa=record.is_open_access is True,
            pubtypes=tuple(t[:64] for t in record.pub_types if t),
            lookup_ok=False,
            match_basis="gene_only",
            text=record.title[:2000],
        )
    except ValueError:
        return None


class EuropePmcSource:
    """A `LiteratureSource` over Europe PMC. Pages of 100, at most `max_pages`; a rate limit raises `RateLimited` for `RetryingSource`; a down
    service gives ok=False."""

    name = "europepmc"

    def __init__(
        self,
        transport: Transport,
        clock: Callable[[], datetime],
        *,
        log: Optional[RequestLog] = None,
        consent: Optional[EgressConsent] = None,
        settings: Settings = DEFAULT_SETTINGS,
        page_size: int = 100,
        max_pages: int = 2,
    ) -> None:
        self._transport = transport
        self._clock = clock
        self._log = log or RequestLog()
        self._consent = consent
        self._settings = settings
        self._page_size = page_size
        self._max_pages = max_pages

    def search(self, query: SourceQuery) -> SourceResult:
        """One query, all pages. An E2 query without a consent, or under `E1_only`, is refused (EgressRefusedError) before any request."""
        if query.egress == "E2" and (self._settings.variant_egress != "E2_per_run" or self._consent is None):
            raise EgressRefusedError("a variant-level query needs the E2 setting and a consent with a ledger id")
        text = europe_pmc_query(query)
        adapter = EuropePmcSearch()
        records: List[LiteratureRecord] = []
        total: Optional[int] = None
        cursor = "*"
        for _ in range(self._max_pages):
            try:
                page = fetch(
                    adapter,
                    self._transport,
                    clock=self._clock,
                    query=text,
                    page_size=self._page_size,
                    result_type="lite",
                    cursor_mark=cursor,
                    egress_gate_passed=query.egress == "E2",
                )
            except UpstreamUnavailableError as exc:
                if exc.status == 429:
                    raise RateLimited() from None
                return SourceResult(ok=False)
            except (UpstreamError, ParseError):
                self._log.unreadable_pages += 1
                return SourceResult(ok=False)
            self._log.add("www.ebi.ac.uk", query, self._consent.ledger_id if (query.egress == "E2" and self._consent) else None)
            total = page.total_count
            for item in page.records:
                mapped = to_literature_record(item)
                if mapped is None:
                    self._log.dropped_no_date += 1
                else:
                    records.append(mapped)
            if page.next_cursor_mark is None:
                break
            cursor = page.next_cursor_mark
        return SourceResult(ok=True, records=tuple(records), total=total)


def make_literature_source(
    transport: Transport,
    clock: Callable[[], datetime],
    sleep: Callable[[float], None],
    *,
    log: Optional[RequestLog] = None,
    consent: Optional[EgressConsent] = None,
    settings: Settings = DEFAULT_SETTINGS,
) -> CachedSource:
    """The source `run_4d` takes: Europe PMC with back-off on a rate limit and a cache that serves the last good answer while the service is down
    (marked partial)."""
    return CachedSource(RetryingSource(EuropePmcSource(transport, clock, log=log, consent=consent, settings=settings), sleep))


# ----------------------------------------------------------------------------- PubMed ids
class PmidHits(Strict):
    """What a PubMed search returned: the ids and the total the service reports. The ids carry no dates, so they cannot enter 4d on their own."""

    ok: bool
    pmids: Tuple[str, ...] = ()
    total: Optional[int] = None


class PubMedPmidSource:
    """PubMed esearch for ids, `tool=udp-research` and no contact address (set by the connectors). Used to cross-check recall against Europe PMC."""

    name = "pubmed"

    def __init__(
        self,
        transport: Transport,
        clock: Callable[[], datetime],
        *,
        log: Optional[RequestLog] = None,
        consent: Optional[EgressConsent] = None,
        settings: Settings = DEFAULT_SETTINGS,
        retmax: int = 200,
    ) -> None:
        self._transport = transport
        self._clock = clock
        self._log = log or RequestLog()
        self._consent = consent
        self._settings = settings
        self._retmax = retmax

    def pmids(self, query: SourceQuery) -> PmidHits:
        """The ids for one query. Same egress rule as the Europe PMC source."""
        if query.egress == "E2" and (self._settings.variant_egress != "E2_per_run" or self._consent is None):
            raise EgressRefusedError("a variant-level query needs the E2 setting and a consent with a ledger id")
        try:
            page = fetch(
                NcbiESearch(),
                self._transport,
                clock=self._clock,
                db="pubmed",
                term=europe_pmc_query(query),
                retmax=self._retmax,
                egress_gate_passed=query.egress == "E2",
            )
        except UpstreamUnavailableError as exc:
            if exc.status == 429:
                raise RateLimited() from None
            return PmidHits(ok=False)
        except (UpstreamError, ParseError):
            return PmidHits(ok=False)
        self._log.add("eutils.ncbi.nlm.nih.gov", query, self._consent.ledger_id if (query.egress == "E2" and self._consent) else None)
        return PmidHits(ok=True, pmids=tuple(i for i in page.ids if _PMID.match(i)), total=page.total_count)


def missing_from(hits: PmidHits, records: Sequence[LiteratureRecord]) -> Tuple[str, ...]:
    """PubMed ids that the dated records do not hold: a recall cross-check, sorted. PubMed-only ids are not joined to dates here (that needs a dated source)."""
    have = {r.id for r in records}
    return tuple(sorted(f"PMID:{p}" for p in hits.pmids if f"PMID:{p}" not in have))


# ----------------------------------------------------------------------------- replay helper for tests and the worked example
def synthetic_replay(entries: Sequence[Tuple[str, Request, int, Any]]) -> ReplayTransport:
    """A replay transport from (adapter name, request, status, JSON body) entries, every fixture marked SYNTHETIC. The request must be the one the
    adapter builds."""
    import json

    fixtures = []
    for number, (adapter, request, status, body) in enumerate(entries, start=1):
        payload = json.dumps(body, sort_keys=True).encode("utf-8")
        fixtures.append(
            Fixture(
                kind=SYNTHETIC,
                fixture_id=f"SYNTHETIC_ext_{number:03d}",
                adapter=adapter,
                request=request,
                response=Response(status, (("content-type", "application/json"),), payload, "replay:SYNTHETIC"),
                header={"synthetic": True},
            )
        )
    return ReplayTransport(fixtures)
