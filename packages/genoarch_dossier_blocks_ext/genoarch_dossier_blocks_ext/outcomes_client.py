"""SB12-05 leftovers: a replay-fixture client for per-trial outcome records, on ``genoarch_connectors``.

The client reads one study record per NCT id, once per run, through an injected transport; the live transport is not used here. The path
``/api/v2/studies/{nct_id}`` is the one S14 section 3 names; the fields of a study body are UNVERIFIED (SB12 section 3), so the parser reads the
shape of the synthetic example files of the specification (``genoarch_translation.inputs.CtgovStudy``) and says so in its policy. The terms of
ClinicalTrials.gov are LICENCE-flagged: the classic copy was read (L02A register row 45), the current page was not, so the source stays UNVERIFIED.

Rules from SB12: the outbound guard sees every call first (4.1 item 2); calls are spaced and back off, and stop after five tries (section 7, "my
pick"); a body with no NCT id is aggregate-shape output and is refused (section 7); a failed lookup ends FAILED and no partial list is passed on.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

from genoarch_connectors import SYNTHETIC, ReplayTransport, Transport, fetch
from genoarch_connectors.adapters.base import Adapter
from genoarch_connectors.errors import InvalidArgumentError, NotFoundError, ParseError, UpstreamUnavailableError
from genoarch_connectors.policy import AdapterPolicy
from genoarch_connectors.results import content_hash
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_translation import AggregateOutputRefused, BlockCase, Egress
from genoarch_translation.builders import build_s15b
from genoarch_translation.inputs import CtgovSnapshot, CtgovStudy
from genoarch_translation.models import S15bOutput
from pydantic import ValidationError

from .base import Clock, Sleeper, unverified
from .defaults import DefaultLabel, licence_label

STUDIES_URL = "https://clinicaltrials.gov/api/v2/studies"
MAX_TRIES = 5  # SB12 section 7 (my pick)
SPACING_SECONDS = 0.5  # S15 spaces calls 0.5 s (its pick)
NCT_SHAPE = "NCT or SYNTH-NCT followed by eight digits"
MODIFICATIONS = ("outcome measures grouped by normalised text", "text cut to at most 500 characters")  # SB12 4.1 item 7

POLICY = AdapterPolicy(
    source="ClinicalTrials.gov API v2",
    host="clinicaltrials.gov",
    base_url=STUDIES_URL,
    min_interval_s=SPACING_SECONDS,
    rate_limit_note="about 50 requests per minute per A4, page unreadable (UNVERIFIED); S15 spaces calls 0.5 s (its pick)",
    terms_note="L02A-45 ATTRIBUTION: credit the source, show the processing date, describe modifications; only the classic terms copy was read",
    licence_note="ATTRIBUTION per the register row L02A-45; the current terms page is script-rendered and unread",
    licence_class="B",
    egress_level="E1",
    egress_note="one registry id per request; no case data leaves (SB12 4.1 item 2)",
    auth_note="no key",
    plan_sections=("SB12 section 3", "S14 section 3"),
    unverified=("outcome field names of a study body", "page size and rate limit", "the current terms page"),
)


@dataclass(frozen=True)
class FetchedStudy:
    study: CtgovStudy
    retrieved_at: str
    content_hash: str
    origin: str


class CtgovStudyAdapter(Adapter):
    """Request builder and parser for one study record. Never sends."""

    name = "ctgov.study"
    policy = POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, **params: Any) -> Request:
        nct_id = params.get("nct_id")
        if not isinstance(nct_id, str) or not _is_nct(nct_id):
            raise InvalidArgumentError(f"nct_id must be {NCT_SHAPE}")
        return make_request("GET", f"{STUDIES_URL}/{nct_id}", headers={"Accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> FetchedStudy:
        body = self._json(response, request)
        if not isinstance(body, dict) or not body.get("id"):
            raise AggregateOutputRefused("an outcome row without an NCT id cannot carry provenance")
        try:
            study = CtgovStudy.model_validate(body)
        except ValidationError:
            raise ParseError("a study body does not have the shape the parser reads (UNVERIFIED against the real API)") from None
        return FetchedStudy(study, retrieved_at, content_hash(response.body), response.origin)


def _is_nct(value: str) -> bool:
    return value.startswith(("NCT", "SYNTH-NCT")) and value.rsplit("NCT", 1)[1].isdigit() and len(value.rsplit("NCT", 1)[1]) == 8


@dataclass(frozen=True)
class OutcomeRun:
    status: str
    snapshot: Optional[CtgovSnapshot]
    failed: Dict[str, str]
    attempts: Dict[str, int]
    sleeps: List[float]
    credit: Dict[str, Any]
    default_assumed: List[DefaultLabel]
    unverified: List[str]
    reason: Optional[str] = None

    def summary(self) -> Dict[str, Any]:
        """A small deterministic dictionary for logs and the worked example (``reason`` appears only for a SKIPPED run)."""
        return {
            **({"reason": self.reason} if self.reason else {}),
            "status": self.status,
            "n_studies": len(self.snapshot.studies) if self.snapshot else 0,
            "failed": dict(sorted(self.failed.items())),
            "attempts": dict(sorted(self.attempts.items())),
            "sleeps": self.sleeps,
            "credit": self.credit,
            "default_assumed": [d.model_dump() for d in self.default_assumed],
            "unverified": self.unverified,
        }


def fetch_outcomes(
    nct_ids: Iterable[str],
    transport: Transport,
    *,
    case: BlockCase,
    clock: Clock,
    sleep: Sleeper,
    egress: Optional[Egress] = None,
    max_tries: int = MAX_TRIES,
) -> OutcomeRun:
    """Fetch every distinct NCT id once, in sorted order, spaced and with back-off, and build the pinned snapshot ``build_s15b`` reads.

    An id that fails after ``max_tries`` makes the whole run FAILED with no snapshot. An aggregate-shape body raises ``AggregateOutputRefused``;
    a payload the outbound guard refuses raises ``OutboundRefused``. Nothing is sent when the guard refuses. With no identifiers at all nothing is
    sent either and the run is SKIPPED with the reason ``no_identifiers``, never a SUCCEEDED run with an empty snapshot (VER23-017).
    """
    ids = sorted(set(nct_ids))
    if not ids:
        return OutcomeRun("SKIPPED", None, {}, {}, [], {}, [], [], "no_identifiers")  # nothing read, so no source credit, licence label or flag
    egress = egress or Egress()
    adapter = CtgovStudyAdapter()
    studies: List[CtgovStudy] = []
    failed: Dict[str, str] = {}
    attempts: Dict[str, int] = {}
    sleeps: List[float] = []

    def pause(seconds: float) -> None:
        sleeps.append(seconds)
        sleep(seconds)

    for index, nct in enumerate(ids):
        if index:
            pause(SPACING_SECONDS)
        egress.send({"nct_id": nct}, "clinicaltrials.gov")
        for attempt in range(1, max_tries + 1):
            attempts[nct] = attempt
            try:
                studies.append(fetch(adapter, transport, clock=clock, nct_id=nct).study)
                break
            except NotFoundError:
                failed[nct] = "not_found"
                break
            except UpstreamUnavailableError as error:
                if attempt == max_tries:
                    failed[nct] = "upstream_unavailable"
                    break
                pause(error.retry_after_s if error.retry_after_s else float(2**attempt))
    moment = clock()
    credit = {"source": "ClinicalTrials.gov", "processing_date": moment.date().isoformat(), "modifications": sorted(MODIFICATIONS)}
    flags = [unverified("15b", "api_outcome_field_names"), unverified("15b", "ctgov_current_terms_page_unread"), unverified("15b", "rate_limit")]
    snapshot = None
    if not failed:
        snapshot = CtgovSnapshot(
            registry="clinicaltrials.gov",
            mode="snapshot",
            pin_id=case.pins["ctgov"],
            retrieved_at=moment,
            query={"nct_id": sorted(s.id for s in studies)},
            studies=sorted(studies, key=lambda s: s.id),
            n_total=len(studies),
        )
    return OutcomeRun("FAILED" if failed else "SUCCEEDED", snapshot, failed, attempts, sleeps, credit, [licence_label("L02A-45")], flags)


def failed_block(case: BlockCase) -> S15bOutput:
    """The 15b block of a failed lookup (SB12 section 7): status FAILED, no rows, no abstention, the reason as an UNVERIFIED flag."""
    base = build_s15b(case, None).model_dump()
    base.update(status="FAILED", abstentions=[], unverified=[*base["unverified"], unverified("15b", "lookup_failed_no_partial_list")])
    return S15bOutput.model_validate(base)


def skipped_block(case: BlockCase) -> S15bOutput:
    """The 15b block of a lookup that had nothing to look up: SKIPPED, no rows, no abstention, no claim that a registry was searched.

    The closed list of block skip reasons (SB12 section 2) has no entry for "no identifiers"; ``no_case`` is the nearest. UNVERIFIED mapping.
    """
    base = build_s15b(case, None).model_dump()
    base.update(status="SKIPPED", abstentions=[], skipped_reason="no_case")
    return S15bOutput.model_validate(base)


def outcome_block(
    case: BlockCase, nct_ids: Iterable[str], transport: Transport, *, clock: Clock, sleep: Sleeper, egress: Optional[Egress] = None
) -> "tuple[OutcomeRun, S15bOutput]":
    """Run the fetch and build the 15b block from it with the sibling package's builder (failed lookups give a FAILED block, no identifiers a SKIPPED one)."""
    egress = egress or Egress()
    run = fetch_outcomes(nct_ids, transport, case=case, clock=clock, sleep=sleep, egress=egress)
    if run.status == "SKIPPED":
        return run, skipped_block(case)
    return run, (build_s15b(case, run.snapshot, egress=egress) if run.snapshot is not None else failed_block(case))


def replay_transport_for(studies: Iterable[Dict[str, Any]]) -> ReplayTransport:
    """A replay transport serving the given study bodies (dicts in the shape of ``CtgovStudy``); used by tests and the worked example."""
    from genoarch_connectors.fixtures_io import Fixture

    adapter = CtgovStudyAdapter()
    fixtures = []
    for body in studies:
        request = adapter.build_request(nct_id=body["id"])
        response = Response(200, (("content-type", "application/json"),), json.dumps(body, sort_keys=True).encode("utf-8"))
        fixtures.append(Fixture(SYNTHETIC, f"synthetic-{body['id']}", adapter.name, request, response))
    return ReplayTransport(fixtures)
