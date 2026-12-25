"""A gnomAD structural-variant client behind an injected transport, and the frequency states it feeds (S20 §3 and §4.2; backlog S20-10). OWNER flag
O3, built under its default.

The adapter follows the `genoarch_connectors` pattern (`build_request`, `parse_response`, `policy`, `fixture_kind`) and is run with
`genoarch_connectors.fetch`; the transport is
a `ReplayTransport` over SYNTHETIC fixtures, so nothing here opens a connection. The live host is a separate step whose terms nobody has read (class
C, ODbL as the terms page
reads, SV terms UNVERIFIED; S20 §3): the gate `require_licence` keeps the real resource id `gnomad_sv` closed until a person records D-S20-1.

What the plan gives: the host and method (S03 §3: a POST to the gnomAD browser API), the dataset names `gnomad_sv_r4` and `gnomad_cnv_r4`, the fields
`Region.structural_variants` and
`Region.copy_number_variants`, the budget of 25 events (S20 §3) and the spacing of about 10 queries a minute (S03 §3). What it does NOT give: the
query text and every selected field.
Both are a SYNTHETIC stand-in here (UNVERIFIED) and must be checked against the service before any live use.

Privacy (S20 §12): only the contig, the start and the end of a region and the dataset leave. The event type and size stay on this side and filter the
answer. Case id, sample names,
phenotype terms and genotypes cannot enter `build_request`. The caller passes `egress_gate_passed=True` to say that the E2 consent step ran above this
package; it is not consent.

Frequency states are `genoarch_svcnv.frequency_state` (reciprocal overlap 0.8, common at 0.01, absence is ABSENT_NOT_CERTIFIED, never rare). Under the
default O3 setting
(DEFAULT_ASSUMED: live lookups only, nothing derived is stored) the prefetch result is request-scoped and carries `persist: false`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_connectors import SYNTHETIC, ConnectorResult, Fixture, ReplayTransport, fetch
from genoarch_connectors.adapters.base import Adapter, as_int, as_str, require_list, require_mapping
from genoarch_connectors.errors import ConnectorError, EgressRefusedError, InvalidArgumentError, ParseError
from genoarch_connectors.policy import E2, AdapterPolicy
from genoarch_connectors.wire import Request, Response, canonical_json_bytes, make_request
from genoarch_interop import normalise_contig
from genoarch_schema import canonical_json
from genoarch_svcnv import ReplayFrequencySource, frequency_state
from genoarch_svcnv.freq import FreqRecord

from .constants import GNOMAD_EVENT_BUDGET
from .decisions import DEFAULT_SETTINGS, DecisionSettings
from .licence import require_licence

API_URL = "https://gnomad.broadinstitute.org/api"  # S03 §3
DATASET_SV = "gnomad_sv_r4"  # S20 §3
DATASET_CNV = "gnomad_cnv_r4"  # S20 §3
_FIELD = {DATASET_SV: "structural_variants", DATASET_CNV: "copy_number_variants"}  # S20 §3 (`Region.structural_variants`, `Region.copy_number_variants`)
_MAX_COORD = 3_000_000_000

POLICY = AdapterPolicy(
    source="gnomAD GraphQL (structural variants), replay only",
    host="gnomad.broadinstitute.org",
    base_url=API_URL,
    min_interval_s=6.0,
    rate_limit_note=(
        "About 10 queries a minute, no batch, the API serves the browser front end (S03 §3, a staff reply the plan quotes); "
        "6 seconds is the spacing that follows. "
        "A user's report of a 25-variant cap is the plan's reason for the 25-event budget (S20 §3)."
    ),
    terms_note="The terms page says ODbL (attribution, share-alike) per L02A-01; the SV terms are UNVERIFIED and the policies page is unread (S20 §3, OD-018).",
    licence_note="Class C until a person reads the policies page and counsel agrees (OD-018 option A with C: live lookups only, nothing derived stored).",
    licence_class="C",
    egress_level=E2,
    egress_note=(
        "Only a region (contig, start, end) and the dataset leave: no case id, sample, phenotype or genotype (S20 §12, through the E2 ledger). The caller's "
        "egress_gate_passed=True records that its consent step ran; it is not consent."
    ),
    auth_note="None. No key, no account and no contact address are sent.",
    plan_sections=("S20 3", "S20 4.2", "S20 12", "S03 3", "DEC01 3.7"),
    unverified=(
        "The whole query text and every selected field name (chrom, pos, end, type, af): "
        "the plan names only Region.structural_variants(dataset: gnomad_sv_r4) and the CNV twin",
        "Whether the service accepts a region of this size, and its genome build for the SV dataset (only GRCh38 is built here)",
        "The terms for SV data and the redistribution of any derived track (O3)",
        "The response keys of an error and of an empty region",
    ),
    licence_taint="ODbL share-alike (L02A-01), unread",
)


@dataclass(frozen=True, kw_only=True)
class GnomadSvResult(ConnectorResult):
    """Population SV records for one region: the dataset, the records kept (as `genoarch_svcnv` frequency records) and how many entries were dropped as
    invalid."""

    dataset: str
    records: tuple[FreqRecord, ...]
    dropped: int


class GnomadSvRegion(Adapter):
    """`gnomad.sv_region`: the structural variants of one region from one dataset. Replay fixtures only (`fixture_kind` is SYNTHETIC)."""

    name = "gnomad.sv_region"
    policy = POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, chrom: str, start: int, end: int, dataset: str = DATASET_SV, egress_gate_passed: bool = False, **extra: Any) -> Request:
        """The POST for one region. Anything but `chrom`, `start`, `end`, `dataset` and the gate flag is refused (no case field can ride along)."""
        if extra:
            raise EgressRefusedError("only a region and a dataset may be sent")
        if egress_gate_passed is not True:
            raise EgressRefusedError("the E2 gate was not passed by the caller")
        contig = normalise_contig(str(chrom))
        if contig is None:
            raise InvalidArgumentError("chrom is not one of 1 to 22, X, Y, MT")
        if dataset not in _FIELD:
            raise InvalidArgumentError("dataset is gnomad_sv_r4 or gnomad_cnv_r4")
        if not (isinstance(start, int) and isinstance(end, int)) or isinstance(start, bool) or isinstance(end, bool) or not 1 <= start <= end <= _MAX_COORD:
            raise InvalidArgumentError("start and end are integers with 1 <= start <= end")
        query = (
            "query SvRegion($chrom: String!, $start: Int!, $stop: Int!) { region(chrom: $chrom, start: $start, stop: $stop) "
            f"{{ {_FIELD[dataset]}(dataset: {dataset}) {{ chrom pos end type af }} }} }}"
        )
        body = canonical_json_bytes({"query": query, "variables": {"chrom": contig, "start": start, "stop": end}})
        return make_request("POST", API_URL, headers={"Accept": "application/json", "Content-Type": "application/json"}, body=body)

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> GnomadSvResult:
        """Turn the JSON body into records. Entries with a bad contig, span or frequency are dropped and counted; a GraphQL `errors` member is a parse error."""
        data = require_mapping(self._json(response, request), "response")
        if data.get("errors"):
            raise ParseError("the response holds GraphQL errors")
        region = require_mapping(require_mapping(data.get("data"), "data").get("region"), "region")
        field, items = next(((f, region[f]) for f in _FIELD.values() if f in region), (None, None))
        if field is None:
            raise ParseError("the region holds no variant list")
        dataset = DATASET_SV if field == _FIELD[DATASET_SV] else DATASET_CNV
        records: list[FreqRecord] = []
        dropped = 0
        for item in require_list(items, field):
            entry = require_mapping(item, "variant")
            contig = normalise_contig(as_str(entry.get("chrom")))
            pos, stop = as_int(entry.get("pos")), as_int(entry.get("end"))
            try:
                freq = float(entry.get("af"))
            except (TypeError, ValueError):
                freq = -1.0
            svtype = as_str(entry.get("type")).upper()
            if contig is None or pos is None or stop is None or stop < pos or not svtype or not 0 <= freq <= 1:
                dropped += 1
                continue
            records.append(FreqRecord(contig, pos, stop, svtype, freq))
        records.sort(key=lambda r: (r.chrom, r.start, r.end, r.svtype, r.af))
        envelope = self._envelope(request, response, retrieved_at, returned_count=len(records), total_count=len(records) + dropped, release=dataset)
        return GnomadSvResult(**envelope, dataset=dataset, records=tuple(records), dropped=dropped)


def replay_fixture(
    adapter: GnomadSvRegion, body: Mapping[str, Any], *, chrom: str, start: int, end: int, fixture_id: str, dataset: str = DATASET_SV
) -> Fixture:
    """A SYNTHETIC fixture for one region: the request the adapter would build and the given JSON `body` as the 200 response."""
    request = adapter.build_request(chrom=chrom, start=start, end=end, dataset=dataset, egress_gate_passed=True)
    response = Response(200, (("content-type", "application/json"),), canonical_json_bytes(dict(body)), "replay:SYNTHETIC")
    return Fixture(SYNTHETIC, fixture_id, adapter.name, request, response, {"synthetic": True, "unverified": list(POLICY.unverified)})


@dataclass(frozen=True)
class PrefetchResult:
    """What a prefetch over a list of events produced. `states` has one entry per event (a lookup state or NOT_QUERIED with a reason)."""

    source: ReplayFrequencySource
    states: dict[str, dict[str, Any]]
    queried: int
    not_queried: dict[str, str]
    request_keys: tuple[str, ...]
    persist: bool
    default_assumed: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        """A JSON view: states, counts, the request keys and the label rows (the records themselves are not listed: nothing derived is stored under the
        default)."""
        return {
            "dataset": self.source.dataset,
            "resource_id": self.source.resource_id,
            "queried": self.queried,
            "not_queried": dict(sorted(self.not_queried.items())),
            "states": {key: self.states[key] for key in sorted(self.states)},
            "request_keys": list(self.request_keys),
            "persist": self.persist,
            "default_assumed": list(self.default_assumed),
        }


def prefetch_frequencies(
    events: Iterable[Any],
    transport: ReplayTransport,
    *,
    clock: Any,
    egress_gate_passed: bool,
    resource_id: str = "synthetic_gnomad_sv",
    dataset: str = DATASET_SV,
    decisions: Optional[Mapping[str, str]] = None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
    budget: int = GNOMAD_EVENT_BUDGET,
) -> PrefetchResult:
    """Look up each event's region (at most `budget` events, S20 §3) and give each event a frequency state.

    `events` are objects with `id`, `chrom`, `start`, `end` and `svtype` (a `genoarch_svcnv.Event`). An event past the budget, or whose lookup
    fails (no fixture, source
    down), is `NOT_QUERIED` with a reason: absence of a lookup is never a frequency. Raises `LicenceDenied` when the resource is not cleared.
    """
    require_licence(resource_id, decisions, settings)
    adapter = GnomadSvRegion()
    collected: dict[tuple[str, int, int, str, float], FreqRecord] = {}
    reasons: dict[str, str] = {}
    keys: list[str] = []
    queried_ids: list[Any] = []
    for index, event in enumerate(events):
        if index >= budget:
            reasons[event.id] = "budget_exceeded"
            continue
        try:
            result = fetch(
                adapter, transport, clock=clock, chrom=event.chrom, start=event.start, end=event.end, dataset=dataset, egress_gate_passed=egress_gate_passed
            )
        except EgressRefusedError:
            raise
        except ConnectorError:
            reasons[event.id] = "source_unavailable"
            continue
        keys.append(result.request_key)
        queried_ids.append(event)
        for record in result.records:
            collected[(record.chrom, record.start, record.end, record.svtype, record.af)] = record
    records = [collected[key] for key in sorted(collected)]
    digest = hashlib.sha256(canonical_json([[r.chrom, r.start, r.end, r.svtype, r.af] for r in records]).encode("utf-8")).hexdigest()
    source = ReplayFrequencySource(records, dataset, digest, resource_id=resource_id)
    states: dict[str, dict[str, Any]] = {event.id: frequency_state(event, source) for event in queried_ids}
    for event_id, reason in reasons.items():
        states[event_id] = {"dataset": dataset, "state": "NOT_QUERIED", "matches": None, "reason": reason}
    persist = settings.redistribution == "thinned_track"
    return PrefetchResult(source, states, len(queried_ids), reasons, tuple(keys), persist, tuple(settings.stamp("O3")))


TEXTS = {"unverified_shape": POLICY.unverified[0]}
