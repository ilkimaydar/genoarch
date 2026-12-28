"""SF6 4.3 response cache (task F6-05; LICENCE flag D1 built under its default, label DEFAULT_ASSUMED): single-flight, licence-class policy, key rules.

* Single flight: concurrent identical requests share one upstream call (AT-3). The leader fetches; followers wait for its answer or its error.
* Licence-class policy (SF6 4.3): OPEN and ATTRIBUTION (classes A, B) persist; SHARE_ALIKE (class C) sits in a separate partition until D1 is decided (default:
  stored apart, never exported with the persistent entries); RESTRICTED and UNVERIFIED (classes D, U) are request-scoped (shared with the callers of one
  in-flight
  fetch, then dropped); a resource flagged BLOCKER is never fetched.
* Key rules: the entry id is a digest of the resource id, the resource version and plain parameters. A parameter that names or holds a user id, a variant (a
  canonical variant key or an HGVS-like string) or case text is refused, so no table holds one (AT-4; SF3 flags `api_cache.params`).
* Stale on error: when the upstream fails (429, 5xx) a held entry past its time to live is served labelled `stale` with its age; with none held the error is
  raised
  and the caller records FAILED (infrastructure), never an abstention (SF6 4.1, change 5).
* The shared limiter, when given, is asked before each upstream call and told the answer. Time comes from the injected clock.

Time to live and the loop bounds are placeholders (UNVERIFIED): SF6 gives no figure.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional

from genoarch_interop import is_canonical_key

from ._common import doc_digest
from .limiter import SharedLimiter

DEFAULT_TTL_S = 86400.0  # placeholder, UNVERIFIED
FORBIDDEN_PARAM_NAMES = frozenset(
    {
        "user",
        "user_id",
        "userid",
        "account",
        "account_id",
        "variant",
        "variant_key",
        "variants",
        "hgvs",
        "genotype",
        "case",
        "case_text",
        "case_id",
        "phenotype_text",
        "note",
    }
)
_HGVS_LIKE = re.compile(r"^(?:[A-Z]{2}_[0-9]+(?:\.[0-9]+)?:)?[cgmnp]\.[0-9*-]")
PERSISTENT_CLASSES = ("A", "B")
APART_CLASSES = ("C",)


class KeyRuleViolation(ValueError):
    """A cache parameter would put a user id, a variant or case text into a key."""

    def __init__(self, name: str, why: str) -> None:
        self.name = name
        super().__init__(f"parameter {name!r} refused: {why}")


class UpstreamError(RuntimeError):
    """An upstream answer that is not usable: the HTTP status and any Retry-After seconds."""

    def __init__(self, status: int, retry_after_s: Optional[float] = None) -> None:
        self.status = status
        self.retry_after_s = retry_after_s
        super().__init__(f"upstream answered {status}")


class NeverFetched(RuntimeError):
    """The resource is a BLOCKER: it is never fetched (SF6 4.3)."""


def check_params(params: Mapping[str, Any]) -> None:
    """Refuse a parameter whose name is a user, variant or case field, or whose value looks like a variant. Gene symbols and release names pass."""
    for name, value in params.items():
        if str(name).lower() in FORBIDDEN_PARAM_NAMES:
            raise KeyRuleViolation(str(name), "the name is a user, variant or case field")
        if isinstance(value, str) and (is_canonical_key(value) or _HGVS_LIKE.match(value)):
            raise KeyRuleViolation(str(name), "the value looks like a variant")
        if isinstance(value, (list, tuple)):
            for item in value:
                if isinstance(item, str) and (is_canonical_key(item) or _HGVS_LIKE.match(item)):
                    raise KeyRuleViolation(str(name), "a value looks like a variant")


def entry_id(resource_id: str, resource_version: str, params: Mapping[str, Any]) -> str:
    """The entry identifier: SHA-256 of the canonical JSON of the resource, its version and the checked parameters. The version is part of it, so a new
    release is a new entry."""
    check_params(params)
    return doc_digest({"resource": resource_id, "version": resource_version, "params": dict(params)})


def partition_for(licence_class: str, blocker: bool = False) -> str:
    """`never` for a BLOCKER, `persistent` for A and B, `apart` for C, `request` for D, U and anything unknown (fail closed)."""
    if blocker:
        return "never"
    if licence_class in PERSISTENT_CLASSES:
        return "persistent"
    if licence_class in APART_CLASSES:
        return "apart"
    return "request"


@dataclass(frozen=True)
class CacheResult:
    """What a caller gets: the value, where it came from and, for a stale answer, its age."""

    value: Any
    source: str
    partition: str
    stale: bool = False
    age_s: Optional[float] = None


@dataclass
class _Entry:
    value: Any
    stored_at: float
    partition: str


class _Flight:
    def __init__(self) -> None:
        self.event = threading.Event()
        self.value: Any = None
        self.error: Optional[BaseException] = None


@dataclass
class SingleFlightCache:
    """The response cache. Thread-safe."""

    clock: Any
    limiter: Optional[SharedLimiter] = None
    ttl_s: float = DEFAULT_TTL_S
    upstream_calls: int = 0
    _entries: dict[str, _Entry] = field(default_factory=dict)
    _flights: dict[str, _Flight] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def get_or_fetch(
        self,
        resource_id: str,
        resource_version: str,
        params: Mapping[str, Any],
        licence_class: str,
        fetch: Callable[[], Any],
        *,
        limiter_resource: Optional[str] = None,
        blocker: bool = False,
    ) -> CacheResult:
        """Serve a fresh entry, join an in-flight fetch or lead one. Raises `NeverFetched` for a BLOCKER and `UpstreamError` when the upstream failed with
        nothing stale held."""
        eid = entry_id(resource_id, resource_version, params)
        partition = partition_for(licence_class, blocker)
        if partition == "never":
            raise NeverFetched(resource_id)
        with self._lock:
            held = self._entries.get(eid)
            now = float(self.clock.now())
            if held is not None and now - held.stored_at <= self.ttl_s:
                return CacheResult(held.value, "hit", held.partition)
            flight = self._flights.get(eid)
            leader = flight is None
            if leader:
                flight = _Flight()
                self._flights[eid] = flight
        assert flight is not None
        if not leader:
            flight.event.wait()
            if flight.error is not None:
                return self._on_error(eid, flight.error, partition)
            return CacheResult(flight.value, "shared", partition)
        try:
            if self.limiter is not None and limiter_resource is not None:
                self.limiter.wait_acquire(limiter_resource)
            self.upstream_calls += 1
            value = fetch()
            if self.limiter is not None and limiter_resource is not None:
                self.limiter.report_response(limiter_resource, 200)
            with self._lock:
                if partition in ("persistent", "apart"):
                    self._entries[eid] = _Entry(value, float(self.clock.now()), partition)
            flight.value = value
            return CacheResult(value, "fetched", partition)
        except UpstreamError as err:
            if self.limiter is not None and limiter_resource is not None:
                self.limiter.report_response(limiter_resource, err.status, err.retry_after_s)
            flight.error = err
            return self._on_error(eid, err, partition)
        except BaseException as err:  # the followers must be released with the same error
            flight.error = err
            raise
        finally:
            with self._lock:
                self._flights.pop(eid, None)
            flight.event.set()

    def _on_error(self, eid: str, err: BaseException, partition: str) -> CacheResult:
        with self._lock:
            held = self._entries.get(eid)
            now = float(self.clock.now())
        if isinstance(err, UpstreamError) and held is not None:
            return CacheResult(held.value, "stale", held.partition, True, round(now - held.stored_at, 3))
        raise err

    def export_persistent(self) -> list[str]:
        """Entry ids of persistent entries only: the share-alike partition and request-scoped values never appear here."""
        with self._lock:
            return sorted(k for k, e in self._entries.items() if e.partition == "persistent")

    def table_rows(self) -> list[dict[str, Any]]:
        """The cache table as rows (entry id, partition, stored time): the AT-4 scan reads this and finds no user id or variant."""
        with self._lock:
            return [{"entry_id": k, "partition": e.partition, "stored_at": e.stored_at} for k, e in sorted(self._entries.items())]
