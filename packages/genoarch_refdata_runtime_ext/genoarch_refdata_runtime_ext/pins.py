"""SF5 replay harness pieces (task T-14): replay readiness from held bytes, byte compare, the pin-diff report (G02-053) and the as-of coverage classes.

This is the F5 side of replay: are the pinned bytes held, do they hash to their pins, what changed between two runs' pins. It does not seal or verify
third-party
records, cap replays or diff outputs (those are `genoarch_replay`, IMP33: F6b, F6c, F2a) and it does not re-execute stages (`genoarch_dag.replay` does).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Protocol, Sequence

from ._common import doc_digest
from .models import Pin, Registry
from .texts import replay_impossible_message

EXACT_REPLAY = "EXACT_REPLAY"
ROW_DATE_FILTER = "ROW_DATE_FILTER"
ARCHIVE_BY_US = "ARCHIVE_BY_US"
NOT_REPLAYABLE = "NOT_REPLAYABLE"
_CLASS_BY_HISTORY = {"archived_release": EXACT_REPLAY, "row_dated": ROW_DATE_FILTER, "snapshot_from_now": ARCHIVE_BY_US, "none": NOT_REPLAYABLE}


class Holdings(Protocol):
    """Where pinned bytes are kept: `has` says whether a digest is held, `read` returns the bytes (raises KeyError when absent)."""

    def has(self, sha256: str) -> bool: ...

    def read(self, sha256: str) -> bytes: ...


class MemoryHoldings:
    """Holdings in a dictionary (tests and examples). Bytes are stored under the digest the caller names, which is how a corrupt copy can be represented."""

    def __init__(self, items: Optional[Mapping[str, bytes]] = None) -> None:
        self._items = dict(items or {})

    def put(self, data: bytes) -> str:
        digest = hashlib.sha256(data).hexdigest()
        self._items[digest] = data
        return digest

    def put_as(self, sha256: str, data: bytes) -> None:
        """Store bytes under a named digest without checking it: the way a corrupt or swapped copy is represented in a test."""
        self._items[sha256] = data

    def has(self, sha256: str) -> bool:
        return sha256 in self._items

    def read(self, sha256: str) -> bytes:
        return self._items[sha256]


class CacheHoldings:
    """Holdings over a `genoarch_resources.CacheClient` (it re-hashes on read and quarantines a corrupt object, so a hit is already verified)."""

    def __init__(self, cache: Any) -> None:
        self._cache = cache

    def has(self, sha256: str) -> bool:
        return bool(self._cache.has(sha256))

    def read(self, sha256: str) -> bytes:
        return self._cache.get(sha256).read_bytes()


@dataclass(frozen=True)
class PinReadiness:
    """One pin's replay state: `held`, `fetch_needed` (not held, the publisher still serves it), `hash_mismatch` (held bytes differ from the pin) or `lost`."""

    resource_id: str
    release_id: str
    sha256: str
    state: str
    got_sha256: Optional[str] = None
    message: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "resource_id": self.resource_id,
            "release_id": self.release_id,
            "sha256": self.sha256,
            "state": self.state,
            "got_sha256": self.got_sha256,
            "message": self.message,
        }


@dataclass(frozen=True)
class ReplayReadiness:
    """Whether a stored run can be replayed exactly from what is held. `replay` is `possible` or `replay_impossible` (the two values of SF5 section 2)."""

    replay: str
    pins: tuple[PinReadiness, ...]

    @property
    def fetch_needed(self) -> tuple[str, ...]:
        return tuple(p.resource_id for p in self.pins if p.state == "fetch_needed")

    def to_dict(self) -> dict[str, Any]:
        return {"replay": self.replay, "fetch_needed": list(self.fetch_needed), "pins": [p.to_dict() for p in self.pins]}


def replay_readiness(pins: Sequence[Pin], registry: Registry, holdings: Holdings) -> ReplayReadiness:
    """Check every pin against the held bytes. A hash mismatch is never overwritten or substituted (SF5 section 7); a pin whose publisher no longer serves it
    and
    whose bytes are not held is `lost` and ends the replay `replay_impossible` with the SF5 message."""
    out: list[PinReadiness] = []
    for pin in pins:
        entry = registry.get(pin.resource_id)
        available = True if entry is None else entry.bytes_available
        if holdings.has(pin.sha256):
            got = hashlib.sha256(holdings.read(pin.sha256)).hexdigest()
            if got == pin.sha256:
                out.append(PinReadiness(pin.resource_id, pin.release_id, pin.sha256, "held"))
            else:
                out.append(
                    PinReadiness(
                        pin.resource_id,
                        pin.release_id,
                        pin.sha256,
                        "hash_mismatch",
                        got,
                        "the held bytes do not match the pinned digest; both digests are kept",
                    )
                )
        elif available:
            out.append(PinReadiness(pin.resource_id, pin.release_id, pin.sha256, "fetch_needed"))
        else:
            out.append(
                PinReadiness(pin.resource_id, pin.release_id, pin.sha256, "lost", None, replay_impossible_message(pin.resource_id, pin.release_id, pin.sha256))
            )
    bad = any(p.state in ("lost", "hash_mismatch") for p in out)
    return ReplayReadiness("replay_impossible" if bad else "possible", tuple(out))


def compare_output_hashes(expected: Mapping[str, str], actual: Mapping[str, str]) -> dict[str, list[str]]:
    """Byte compare of output hashes by name (AT1): `match`, `mismatch`, `missing` (expected, not produced) and `extra` (produced, not expected), each
    sorted."""
    names = set(expected) | set(actual)
    out: dict[str, list[str]] = {"match": [], "mismatch": [], "missing": [], "extra": []}
    for name in sorted(names):
        if name not in actual:
            out["missing"].append(name)
        elif name not in expected:
            out["extra"].append(name)
        elif expected[name] == actual[name]:
            out["match"].append(name)
        else:
            out["mismatch"].append(name)
    return out


def pin_diff(before: Sequence[Mapping[str, Any]], after: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The pin diff between two runs (G02-053 reduces to this). Pins are dictionaries as `Pin.to_dict` gives them.

    Changes per resource: `release_changed`, `bytes_changed_same_release` (an in-place replacement: the release id is unchanged but the digest is not),
    `status_changed` (exact to approximate or back), `licence_class_changed`, `date_changed`. Lists are sorted; the report carries a digest of itself."""
    a = {p["resource_id"]: p for p in before}
    b = {p["resource_id"]: p for p in after}
    changed: list[dict[str, Any]] = []
    unchanged = 0
    for rid in sorted(set(a) & set(b)):
        x, y = a[rid], b[rid]
        kinds: list[str] = []
        if x["release_id"] != y["release_id"]:
            kinds.append("release_changed")
        elif x["sha256"] != y["sha256"]:
            kinds.append("bytes_changed_same_release")
        if x.get("status") != y.get("status"):
            kinds.append("status_changed")
        if x.get("licence_class") != y.get("licence_class"):
            kinds.append("licence_class_changed")
        if x.get("released_at") != y.get("released_at"):
            kinds.append("date_changed")
        if kinds:
            changed.append(
                {
                    "resource_id": rid,
                    "kinds": kinds,
                    "from": {"release_id": x["release_id"], "sha256": x["sha256"]},
                    "to": {"release_id": y["release_id"], "sha256": y["sha256"]},
                }
            )
        else:
            unchanged += 1
    report = {
        "added": sorted(set(b) - set(a)),
        "removed": sorted(set(a) - set(b)),
        "changed": changed,
        "unchanged": unchanged,
        "in_place_replacements": [c["resource_id"] for c in changed if "bytes_changed_same_release" in c["kinds"]],
    }
    report["report_digest"] = doc_digest({k: v for k, v in report.items()})
    return report


def coverage_classes(pins: Sequence[Pin], registry: Registry, holdings: Optional[Holdings] = None) -> dict[str, Any]:
    """The as-of replay matrix classes (EXACT_REPLAY, ROW_DATE_FILTER, ARCHIVE_BY_US, NOT_REPLAYABLE) for the resources of one run, with counts that sum to
    the pins.
    A resource whose bytes are gone is NOT_REPLAYABLE whatever its history. A pin with no registry row takes the conservative class (the skill's rule for
    unread rows)."""
    rows: list[dict[str, Any]] = []
    for pin in pins:
        entry = registry.get(pin.resource_id)
        if entry is None or not entry.bytes_available:
            cls = NOT_REPLAYABLE
        elif entry.row_date_admitted and pin.direction == "both":
            cls = ROW_DATE_FILTER
        else:
            cls = _CLASS_BY_HISTORY.get(entry.history, NOT_REPLAYABLE)
        held = holdings.has(pin.sha256) if holdings is not None else None
        rows.append({"resource_id": pin.resource_id, "class": cls, "status": pin.status, "held": held})
    counts = {c: sum(1 for r in rows if r["class"] == c) for c in (EXACT_REPLAY, ROW_DATE_FILTER, ARCHIVE_BY_US, NOT_REPLAYABLE)}
    return {"rows": rows, "counts": counts, "total": len(rows)}
