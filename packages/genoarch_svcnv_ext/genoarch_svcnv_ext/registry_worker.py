"""Candidate worker for the hypothesis ledger (SX3-19; LICENCE flag, replay only): public status by NCT id or application number, suggestions only, a
person confirms.

Spec: SX3 §3 (Drugs@FDA through openFDA; ClinicalTrials.gov by NCT id; both "server worker, 8i candidates only"; each lookup sends one public
identifier and no case field), §4.8 (results
are `candidate` entries, never scored, and reach the counts only through a person-confirmed outcome) and §6 (the observation date is the day of the
lookup, never a source date).

The two adapters follow the `genoarch_connectors` pattern and run on a `ReplayTransport` over SYNTHETIC fixtures; no connection is opened. The
response shapes of both services were NOT read
(spec §3: ClinicalTrials.gov parameters and limits UNVERIFIED; the openFDA query parameters were not read either), so the parsers read a SIMPLIFIED
SYNTHETIC shape of this package's own and
must be redone against a recorded real response before any live use. The identifier patterns are PICKs (UNVERIFIED). The terms were read second-hand
(L02A-43 to 45, as the spec quotes
them): the reading is open (LICENCE), so the class values below are provisional. `ConnectorStatusSource` is a `genoarch_casebook.StatusSource`, so
`suggest_from_registry` is the casebook's
`suggest_candidate` with a connector behind it; nothing is scored and nothing reaches a count.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_casebook import Ledger, ObservedStatus, SourceUnavailable, suggest_candidate
from genoarch_casebook.entries import SourceRef
from genoarch_connectors import SYNTHETIC, ConnectorResult, Fixture, ReplayTransport, fetch
from genoarch_connectors.adapters.base import Adapter, as_str, require_mapping
from genoarch_connectors.errors import ConnectorError, EgressRefusedError, InvalidArgumentError, NotFoundError
from genoarch_connectors.policy import E0, AdapterPolicy
from genoarch_connectors.wire import Request, Response, canonical_json_bytes, make_request

NCT_PATTERN = re.compile(r"^NCT[0-9]{8}$")  # UNVERIFIED shape of a ClinicalTrials.gov id
APPLICATION_PATTERN = re.compile(r"^(NDA|ANDA|BLA)[0-9]{6}$")  # PICK, UNVERIFIED
CTGOV_STATUS = {
    "RECRUITING": "recruiting",
    "COMPLETED": "completed",
    "TERMINATED": "terminated",
}  # PICK: words of the synthetic shape mapped to the closed list
EGRESS_NOTE = (
    "One public identifier only. SF3 section 4.6 has no level for identifier lookups (SX3 conflicts table); "
    "E0 is the table's second option, an assumption pending the owner."
)


def _policy(source: str, host: str, url: str, interval: float, rate: str, terms: str, klass: str, unverified: tuple[str, ...]) -> AdapterPolicy:
    return AdapterPolicy(
        source=source,
        host=host,
        base_url=url,
        min_interval_s=interval,
        rate_limit_note=rate,
        terms_note=terms,
        licence_note="Reading open (LICENCE): terms known only as the SX3 spec quotes them; replay fixtures only.",
        licence_class=klass,
        egress_level=E0,
        egress_note=EGRESS_NOTE,
        auth_note="None. No key, no account and no contact address are sent.",
        plan_sections=("SX3 3", "SX3 4.8", "SX3 6"),
        unverified=unverified,
    )


POLICY_FDA = _policy(
    "openFDA Drugs@FDA (by application number), replay only",
    "api.fda.gov",
    "https://api.fda.gov/drug/drugsfda.json",
    0.25,
    "240 per minute and 1,000 per day per IP without a key (SX3 §3); 0.25 seconds is the spacing that follows.",
    "CC0 for most content (L02A-43); FDA site policy (L02A-44), as SX3 §3 quotes them.",
    "A",
    ("The query parameter and field names", "The response keys of an empty result", "The application-number pattern"),
)
POLICY_CTGOV = _policy(
    "ClinicalTrials.gov (study by NCT id), replay only",
    "clinicaltrials.gov",
    "https://clinicaltrials.gov/api/v2/studies/",
    1.0,
    "Parameters and limits UNVERIFIED (S15 could not read the API pages); one request a second is a PICK.",
    "Credit the source, show the processing date, describe changes (L02A-45; the page is dated 2014), as SX3 §3 quotes it.",
    "B",
    ("All parameters and limits", "The response keys (status words, results flag)", "The NCT id pattern"),
)


@dataclass(frozen=True, kw_only=True)
class RegistryResult(ConnectorResult):
    """What one lookup showed: the identifier, a status word of the closed list (None when the registry word is not on it) and the day of the lookup."""

    identifier: str
    status: Optional[str]
    observed_on: str


class _RegistryAdapter(Adapter):
    fixture_kind = SYNTHETIC
    pattern: re.Pattern[str]

    def _check_id(self, identifier: str, extra: Mapping[str, Any]) -> str:
        if extra:
            raise EgressRefusedError("only one public identifier may be sent")
        if not isinstance(identifier, str) or not self.pattern.match(identifier):
            raise InvalidArgumentError("the identifier does not have the expected shape")
        return identifier

    def _result(self, request: Request, response: Response, retrieved_at: str, identifier: str, status: Optional[str], release: str) -> RegistryResult:
        envelope = self._envelope(request, response, retrieved_at, returned_count=0 if status is None else 1, release=release)
        return RegistryResult(**envelope, identifier=identifier, status=status, observed_on=retrieved_at[:10])


class CtgovStudy(_RegistryAdapter):
    """`registry.ctgov_study`: one study by NCT id (SYNTHETIC shape `overall_status`, `has_results`)."""

    name = "registry.ctgov_study"
    policy = POLICY_CTGOV
    pattern = NCT_PATTERN

    def build_request(self, *, identifier: str, **extra: Any) -> Request:
        """The GET for one NCT id; anything else is refused."""
        return make_request("GET", POLICY_CTGOV.base_url + self._check_id(identifier, extra), headers={"Accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> RegistryResult:
        """Map the study's status word to the closed list; `results_posted` when a completed study has results."""
        data = require_mapping(self._json(response, request), "response")
        word = as_str(data.get("overall_status")).upper()
        status = CTGOV_STATUS.get(word)
        if status == "completed" and data.get("has_results") is True:
            status = "results_posted"
        return self._result(request, response, retrieved_at, request.url.rsplit("/", 1)[-1], status, "synthetic-shape")


class OpenFdaApplication(_RegistryAdapter):
    """`registry.openfda_application`: one application by number (SYNTHETIC shape `results[].approval_status`)."""

    name = "registry.openfda_application"
    policy = POLICY_FDA
    pattern = APPLICATION_PATTERN

    def build_request(self, *, identifier: str, **extra: Any) -> Request:
        """The GET for one application number; anything else is refused."""
        app = self._check_id(identifier, extra)
        return make_request("GET", POLICY_FDA.base_url, params={"search": f"application_number:{app}", "limit": 1}, headers={"Accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> RegistryResult:
        """`approved` when the first result says so; an empty result list is no record."""
        data = require_mapping(self._json(response, request), "response")
        results = data.get("results") or []
        identifier = dict(request.params).get("search", "").split(":", 1)[-1]
        status = "approved" if results and as_str(require_mapping(results[0], "result").get("approval_status")) == "approved" else None
        return self._result(request, response, retrieved_at, identifier, status, "synthetic-shape")


def replay_fixture(adapter: Adapter, body: Mapping[str, Any], *, identifier: str, fixture_id: str, status: int = 200) -> Fixture:
    """A SYNTHETIC fixture for one identifier: the request the adapter would build and `body` as the response."""
    request = adapter.build_request(identifier=identifier)
    response = Response(status, (("content-type", "application/json"),), canonical_json_bytes(dict(body)), "replay:SYNTHETIC")
    return Fixture(SYNTHETIC, fixture_id, adapter.name, request, response, {"synthetic": True, "unverified": list(adapter.policy.unverified)})


class ConnectorStatusSource:
    """A `genoarch_casebook` status source backed by the two adapters. It receives a `SourceRef` and sends its identifier and nothing else."""

    def __init__(self, transport: ReplayTransport, *, clock: Callable[[], Any]) -> None:
        self._transport = transport
        self._clock = clock
        self._adapters: dict[str, Adapter] = {"NCT": CtgovStudy(), "FDA_APPL": OpenFdaApplication()}

    def __call__(self, source: SourceRef) -> Optional[ObservedStatus]:
        """The observed status, None when the registry has no record or a word outside the closed list; `SourceUnavailable` when the lookup failed."""
        adapter = self._adapters.get(source.type)
        if adapter is None:
            raise SourceUnavailable("this source type is not looked up")
        try:
            result = fetch(adapter, self._transport, clock=self._clock, identifier=source.id)
        except NotFoundError:
            return None
        except ConnectorError:
            raise SourceUnavailable("the lookup failed") from None
        return None if result.status is None else ObservedStatus(observed_status=result.status, observed_on=result.observed_on)


def suggest_from_registry(
    ledger: Ledger,
    transport: ReplayTransport,
    *,
    clock: Callable[[], Any],
    hypothesis_hash: str,
    source: Mapping[str, str],
    entry_id: str,
    candidate_id: str,
    recorded_at: str,
) -> Optional[dict[str, Any]]:
    """Look up one identifier and record the answer as a `suggested` candidate (never scored). Returns the entry, or None when the registry gave
    nothing usable."""
    return suggest_candidate(
        ledger,
        ConnectorStatusSource(transport, clock=clock),
        hypothesis_hash=hypothesis_hash,
        source=source,
        entry_id=entry_id,
        candidate_id=candidate_id,
        recorded_at=recorded_at,
    )
