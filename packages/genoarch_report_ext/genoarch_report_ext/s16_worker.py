"""S16-08: the compute route of a segregation run, browser first with a worker fallback (S16 section 9, owner decision D-S16-6; task S16-08).

What is decided here, offline and without a clock: where one request runs. `decide_route` reads the pedigree, applies the size cap of D-S16-8, and asks the
in-process engine whether it can order its elimination within its scope limit (the engine does that in its constructor, from the structure only). A request
that fits runs in the browser tier (this in-process engine stands in for it: the TypeScript port is S16-05 and is not built). A request that does not fit goes
to the worker, but only when relatives' data may leave the device: under the default of D-S16-8 (browser only, attestation) it may not, so the route is
`blocked` and names what resolves it. A transfer attestation is a record that a person makes in a human session for one request digest; this module checks one
and never makes one.

* `WORKER_SCOPE_LIMIT` is a package pick, UNVERIFIED: S16 gives no number for the worker (it says the reference stays exact for a 53-person looped family).
* `LocalWorker` is an in-process stand-in that raises the engine's scope limit for the length of one call. It is not thread safe; a real worker is another
  process (PATCH_NOTES proposes a `max_scope` parameter for `LikelihoodEngine`). No live transport is built: the default transport refuses every job.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_pedigree import NOTICE, EngineLimitError, PedigreeParseError, S16InputError, read_family, run
from genoarch_pedigree import engine as _engine
from genoarch_prov import parse_utc_timestamp, sha256_hex

from .decisions import Settings, assumed, default_settings, require_built
from .errors import WITHHELD, ExtRefused
from .s16_links import driver_request

WORKER_SCOPE_LIMIT = 12  # package pick, UNVERIFIED: the widest factor (in variables) the stand-in worker builds; 3 ** 12 table cells
ATTESTATION_SCOPE = "worker_transfer"
Transport = Callable[[Mapping[str, Any]], Mapping[str, Any]]


@dataclass(frozen=True)
class RouteDecision:
    """Where one request runs: `browser`, `worker`, `blocked` (a rule of D-S16-8 holds it back; `needs` says what resolves it) or `refused`."""

    route: str
    reasons: tuple[str, ...]
    needs: tuple[str, ...]
    n_persons: int
    request_digest: Optional[str]
    default_assumed: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "udp.report_ext.s16_route/1",
            "research_use_only": True,
            "route": self.route,
            "reasons": list(self.reasons),
            "needs": list(self.needs),
            "n_persons": self.n_persons,
            "request_digest": self.request_digest,
            "default_assumed": list(self.default_assumed),
            "messages": [WITHHELD[r] for r in self.reasons if r in WITHHELD],
        }


def request_digest(request: Mapping[str, Any]) -> str:
    """The digest of a request under the one canonical form of the platform (theme TH11)."""
    return sha256_hex(dict(request))


def check_attestation(record: Any, digest: str) -> None:
    """Refuse (`ATTESTATION_INVALID`) a transfer attestation that is not a person's record for this request digest."""
    ok = (
        isinstance(record, Mapping)
        and record.get("actor_type") == "human_session"
        and record.get("scope") == ATTESTATION_SCOPE
        and isinstance(record.get("attester_ref"), str)
        and bool(record["attester_ref"])
        and record.get("request_digest") == digest
        and parse_utc_timestamp(record.get("decided_at")) is not None
    )
    if not ok:
        raise ExtRefused("ATTESTATION_INVALID")


def _fits_in_process(pedigree: Any, mode: str) -> bool:
    try:
        _engine.LikelihoodEngine(pedigree, _engine.Model(mode=mode, pen=dict(_engine.DEFAULT_PEN[mode])))
    except EngineLimitError:
        return False
    except S16InputError:  # the driver reports its own coded refusal for this input
        return True
    return True


def decide_route(request: Mapping[str, Any], *, settings: Optional[Settings] = None, attestation: Optional[Mapping[str, Any]] = None) -> RouteDecision:
    """Decide where `request` runs (see the module note). A malformed attestation is refused with an error; a missing one only blocks the worker route."""
    s = settings or default_settings()
    if not isinstance(request, Mapping):
        raise ExtRefused("S16_REQUEST_TYPE")
    labels = tuple(assumed(s, "D-S16-6", "D-S16-8"))
    digest = request_digest(request)
    try:
        pedigree = read_family(request["family"]).pedigree
    except (PedigreeParseError, KeyError, TypeError):
        return RouteDecision("refused", ("PEDIGREE_UNREADABLE",), ("correct_family_block",), 0, digest, labels)
    n = len(pedigree.persons)
    if n > s.s16_size_cap:
        return RouteDecision("refused", ("ABOVE_SIZE_CAP",), ("reduce_family_size",), n, digest, labels)
    mode = (request.get("candidate") or {}).get("inheritance")
    fits = _fits_in_process(pedigree, mode if mode in _engine.DEFAULT_PEN else "AD")
    if fits and s.s16_compute_tier == "browser_first":
        return RouteDecision("browser", ("WITHIN_BROWSER_TIER",), (), n, digest, labels)
    why = "ENGINE_SCOPE_EXCEEDED" if not fits else "WORKER_ONLY_TIER"
    require_built(s, "s16_relatives_data")
    if s.s16_relatives_data != "worker_transfer_attested" or attestation is None:
        return RouteDecision("blocked", (why, "WORKER_NOT_ATTESTED"), ("record_transfer_attestation",), n, digest, labels)
    check_attestation(attestation, digest)
    return RouteDecision("worker", (why,), (), n, digest, labels)


def build_job(request: Mapping[str, Any], decision: RouteDecision, *, settings: Optional[Settings] = None) -> dict[str, Any]:
    """The job envelope of a request routed to the worker; a request on any other route has no job."""
    s = settings or default_settings()
    if decision.route != "worker" or decision.request_digest != request_digest(request):
        raise ExtRefused("JOB_NEEDS_WORKER_ROUTE")
    return {
        "schema": "udp.report_ext.s16_job/1",
        "job_kind": "s16_segregation",
        "research_use_only": True,
        "notice": NOTICE,
        "request_digest": decision.request_digest,
        "max_persons": s.s16_size_cap,
        "contains_relatives_data": True,
        "request": dict(request),
        "default_assumed": list(decision.default_assumed),
    }


class RefusingTransport:
    """The default transport: no live worker is built, so every job is refused (the rule of the R12 brief: a network call needs an injected transport)."""

    def __call__(self, job: Mapping[str, Any]) -> Mapping[str, Any]:
        raise ExtRefused("NO_LIVE_WORKER")


@contextmanager
def raised_scope(limit: int) -> Iterator[None]:
    """Raise the engine's scope limit to at least `limit` for the length of the block and restore it afterwards, whatever happens."""
    previous = _engine.MAX_ELIMINATION_SCOPE
    _engine.MAX_ELIMINATION_SCOPE = max(previous, limit)
    try:
        yield
    finally:
        _engine.MAX_ELIMINATION_SCOPE = previous


class LocalWorker:
    """An in-process stand-in for a CPU worker: the S16 driver with the scope limit raised to `scope_limit` for one call."""

    def __init__(self, scope_limit: int = WORKER_SCOPE_LIMIT):
        self.scope_limit = scope_limit

    def __call__(self, job: Mapping[str, Any]) -> Mapping[str, Any]:
        with raised_scope(self.scope_limit):
            output = run(driver_request(job["request"]), max_persons=job["max_persons"])
        return {"schema": "udp.report_ext.s16_job_result/1", "request_digest": job["request_digest"], "worker": "local_stand_in", "output": output}


def submit(job: Mapping[str, Any], transport: Optional[Transport] = None) -> dict[str, Any]:
    """Send a job through an injected transport (the default refuses) and check that the answer carries the digest of the job; add the output digest."""
    answer = (transport or RefusingTransport())(job)
    if not isinstance(answer, Mapping) or answer.get("request_digest") != job.get("request_digest") or not isinstance(answer.get("output"), Mapping):
        raise ExtRefused("WORKER_RESULT_DIGEST")
    return {**answer, "output_digest": sha256_hex(dict(answer["output"]))}


__all__ = [
    "ATTESTATION_SCOPE",
    "WORKER_SCOPE_LIMIT",
    "LocalWorker",
    "RefusingTransport",
    "RouteDecision",
    "build_job",
    "check_attestation",
    "decide_route",
    "raised_scope",
    "request_digest",
    "submit",
]
