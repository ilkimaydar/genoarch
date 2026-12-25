"""Injected annotation sources and the dated-knowledge rules of S03 section 6 (tasks S3-02, S3-04, S3-05 offline parts, S3-12).

Nothing here opens a network connection. A source is any object with `lookup(keys, build, as_of)`; the only implementation shipped is `ReplaySource`, which
reads a fixture marked `"synthetic": true` (a live client is not built: the gnomAD client needs an unrestricted network and a licence decision, S03 section 10,
and `genoarch_connectors` has no gnomAD or ClinVar-by-position adapter). The fixture format is this package's own (UNVERIFIED as a model of the real services):
it carries a list of releases per source, each with a version, a release date and the records.

Dated knowledge (S03 section 6): a release is usable as of D when it was released on or before D (a month-only date counts as the last day of its month, so a
release is never used before it existed). ClinVar records carry `last_evaluated`; as of D a record evaluated after D is dropped and every ClinVar field is
labelled `approximate`, because live E-utilities cannot time-travel.
"""

from __future__ import annotations

import calendar
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Tuple

ENSEMBL_HOSTS: Dict[str, str] = {"GRCh38": "https://rest.ensembl.org", "GRCh37": "https://grch37.rest.ensembl.org"}  # S03 section 3
VEP_PATH = "/vep/homo_sapiens/region"  # S03 section 3
VEP_BATCH = 200  # S03 section 4.1: 200 per POST (assumed: the unit is not stated)
GNOMAD_BATCH = 25  # S03 section 3: a user-reported cap (May 2026), UNVERIFIED
CLINVAR_CAP = 300  # S03 section 4.3: tier 1 covers at most 300 shortlisted variants ("my pick")
VEP_MIN_INTERVAL_S = 1.0 / 3.0  # S03 section 4.1: at most 3 requests per second per user ("my pick")
MAX_RETRIES = 3  # S03 section 7: three retries, then worker, else VEP_UNAVAILABLE

SYNTHETIC_ORIGIN = "replay:SYNTHETIC"


class SourceUnavailable(Exception):
    """The service is down or timed out (S03 section 7)."""


class SourceRateLimited(Exception):
    """HTTP 429: wait `retry_after` seconds (S03 section 7)."""

    def __init__(self, retry_after: float) -> None:
        super().__init__("rate limited")
        self.retry_after = retry_after


class SourceBuildMismatch(Exception):
    """The source holds another genome build than the case."""


class FixtureError(ValueError):
    """A replay fixture is malformed or not marked SYNTHETIC."""


def end_of_period(text: str) -> str:
    """`YYYY-MM-DD` as is; `YYYY-MM` becomes the last day of that month (the conservative reading of a month-only release date)."""
    if len(text) == 10:
        return text
    if len(text) == 7:
        year, month = int(text[:4]), int(text[5:7])
        return "%04d-%02d-%02d" % (year, month, calendar.monthrange(year, month)[1])
    raise FixtureError("bad date")


@dataclass(frozen=True)
class Release:
    version: str
    released: str
    records: Mapping[str, Any]
    constraint_only: bool = False


def resolve_release(releases: Sequence[Release], as_of: Optional[str]) -> Optional[Release]:
    """The newest release not after `as_of` (S03 section 6); the newest release when `as_of` is None; None when every release is later."""
    usable = [r for r in releases if as_of is None or end_of_period(r.released) <= as_of]
    return max(usable, key=lambda r: (end_of_period(r.released), r.version)) if usable else None


@dataclass(frozen=True)
class SourceStamp:
    """Where a block of annotation came from and how it relates to the requested date."""

    source_id: str
    name: str
    version: str
    released: str
    endpoint: str
    retrieved_utc: str
    origin: str
    as_of: str
    as_of_status: str  # "exact" | "approximate" | "retrieval_date"

    def resource(self) -> Dict[str, Any]:
        """The S03 `resources[]` row (name, version, released, endpoint, retrieved_utc) plus the id, origin and as-of fields."""
        return {
            "id": self.source_id,
            "name": self.name,
            "version": self.version,
            "released": self.released,
            "endpoint": self.endpoint,
            "retrieved_utc": self.retrieved_utc,
            "origin": self.origin,
            "as_of": self.as_of,
            "as_of_status": self.as_of_status,
        }


@dataclass(frozen=True)
class SourceResult:
    records: Mapping[str, Any]
    stamp: SourceStamp


class ReplaySource:
    """A source that replays a SYNTHETIC fixture section. `calls` records every batch it was asked for (the tests count them)."""

    def __init__(self, source_id: str, section: Mapping[str, Any], build: str = "GRCh38", failures: Sequence[Exception] = ()) -> None:
        if section.get("synthetic") is not True:
            raise FixtureError("a replay fixture must be marked synthetic")
        self.source_id = source_id
        self.name = str(section["name"])
        self.endpoint = str(section["endpoint"])
        self.retrieved_utc = str(section["retrieved_utc"])
        self.build = str(section.get("build", build))
        self.releases = tuple(
            Release(str(item["version"]), str(item["released"]), dict(item["records"]), bool(item.get("constraint_only", False)))
            for item in section["releases"]
        )
        self.calls: List[Tuple[str, ...]] = []
        self._failures = list(failures)

    def lookup(self, keys: Sequence[str], build: str, as_of: Optional[str]) -> Optional[SourceResult]:
        """Replay one batch. Queued failures are raised first (to test retries). Returns None when no release exists on or before `as_of`."""
        self.calls.append(tuple(keys))
        if self._failures:
            raise self._failures.pop(0)
        if build != self.build:
            raise SourceBuildMismatch(build)
        release = resolve_release(self.releases, as_of)
        if release is None:
            return None
        records = {key: release.records[key] for key in keys if key in release.records}
        status = "retrieval_date" if as_of is None else ("approximate" if self.source_id == "clinvar" else "exact")
        stamp = SourceStamp(
            self.source_id,
            self.name,
            release.version,
            release.released,
            self.endpoint,
            self.retrieved_utc,
            SYNTHETIC_ORIGIN,
            as_of or self.retrieved_utc[:10],
            status,
        )
        return SourceResult(records, stamp)


def load_fixture(text: str, build: str = "GRCh38") -> Dict[str, ReplaySource]:
    """Build the four replay sources (vep, gnomad, clinvar, constraint) from fixture text. The fixture must say `"synthetic": true` at the top."""
    data = json.loads(text)
    if not isinstance(data, dict) or data.get("synthetic") is not True or "SYNTHETIC" not in str(data.get("label", "")):
        raise FixtureError("a replay fixture must be marked synthetic with a SYNTHETIC label")
    sources = {}
    for source_id, section in data["sources"].items():
        sources[source_id] = ReplaySource(source_id, dict(section, synthetic=True), build)
    return sources


def batched(items: Sequence[str], size: int) -> Iterator[List[str]]:
    """Consecutive batches of at most `size` items (S03 section 4.1: 200 per VEP POST)."""
    if size < 1:
        raise ValueError("batch size must be at least 1")
    for start in range(0, len(items), size):
        yield list(items[start : start + size])


def vep_region_line(key: str) -> str:
    """The VEP region line for a variant key: `chrom pos . ref alt . . .` (S03 section 4.1). It carries coordinates and alleles only, never an identifier."""
    chrom, pos, ref, alt = key.split("-")
    return "%s %s . %s %s . . ." % (chrom, pos, ref, alt)


def vep_request(build: str, keys: Sequence[str]) -> Dict[str, Any]:
    """The request that would be sent for one batch: method, URL by build, and the body. Nothing is sent. Raises KeyError for a build without a host."""
    return {"method": "POST", "url": ENSEMBL_HOSTS[build] + VEP_PATH, "body": {"variants": [vep_region_line(key) for key in keys]}}


def with_retries(call: Callable[[], Optional[SourceResult]], sleeper: Callable[[float], None], retries: int = MAX_RETRIES) -> Optional[SourceResult]:
    """Call with S03 section 7's policy: on 429 wait `Retry-After` and try again, on an outage retry; give up after `retries` retries by raising
    SourceUnavailable."""
    for attempt in range(retries + 1):
        try:
            return call()
        except SourceRateLimited as limited:
            if attempt == retries:
                raise SourceUnavailable("rate limited") from limited
            sleeper(limited.retry_after)
        except SourceUnavailable:
            if attempt == retries:
                raise
            sleeper(min(2.0**attempt, 8.0))
    raise SourceUnavailable("no attempt made")  # unreachable; keeps the type checker honest


def fetch_in_batches(
    source: Any,
    keys: Sequence[str],
    build: str,
    as_of: Optional[str],
    batch_size: int,
    sleeper: Callable[[float], None],
    pace_s: float = 0.0,
) -> Optional[SourceResult]:
    """Look up `keys` in batches with retries; merge the records and keep the stamp. None when no release exists as of the date."""
    merged: Dict[str, Any] = {}
    stamp: Optional[SourceStamp] = None
    first = True
    for batch in batched(list(keys), batch_size):
        if not first and pace_s > 0:
            sleeper(pace_s)
        first = False
        result = with_retries(lambda batch=batch: source.lookup(batch, build, as_of), sleeper)
        if result is None:
            return None
        merged.update(result.records)
        stamp = result.stamp
    if stamp is None:  # no keys: still report the stamp of an empty lookup
        result = with_retries(lambda: source.lookup([], build, as_of), sleeper)
        if result is None:
            return None
        return result
    return SourceResult(merged, stamp)


def drop_clinvar_after(records: Mapping[str, Any], as_of: Optional[str]) -> Tuple[Dict[str, Any], int]:
    """As of D, drop ClinVar records last evaluated after D (S03 section 6, labelled approximate by the stamp). Returns the kept records and how
    many were dropped."""
    if as_of is None:
        return dict(records), 0
    # no date: cannot be shown to be before D
    kept = {key: rec for key, rec in records.items() if rec.get("last_evaluated") and str(rec["last_evaluated"]) <= as_of}
    return kept, len(records) - len(kept)


def iter_present(records: Mapping[str, Any], keys: Iterable[str]) -> Iterator[Tuple[str, Any]]:
    for key in keys:
        if key in records:
            yield key, records[key]
