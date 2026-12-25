"""Content-addressed blob store and result cache.

Blobs are canonical-JSON values stored under the digest that the run's ``Hasher`` gives them, and every read re-hashes (``BlobCorrupt``
when the bytes no longer match). The store keeps stage outputs and the artifacts that flow between stages; case inputs are never
written to it (SF6 section 4.5: digests of case content stay on the client side, so a replay is given the case inputs again).

The cache maps ``(hash scheme, stage, stage version, input hash, seed)`` to the digests of a stored successful result (A10 section 2.2:
a new stage version is a new cache namespace). Only SUCCEEDED results are cached: an abstention may change once its ``next_action``
is followed, and failures are not results.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol

from .errors import BlobCorrupt, BlobMissing
from .hashing import Hasher, PlainHasher, canonical_json


class BlobStore(Protocol):
    """What the runner and replay need from a store."""

    def put(self, value: Any) -> str:
        """Store a value and return its digest."""

    def get(self, digest: str) -> Any:
        """Return the value stored under ``digest`` after re-checking its hash."""

    def has(self, digest: str) -> bool:
        """True when a value is stored under ``digest``."""


class MemoryBlobStore:
    """In-memory store (tests and the worked example)."""

    def __init__(self, hasher: Hasher | None = None) -> None:
        self.hasher: Hasher = hasher or PlainHasher()
        self._data: dict[str, str] = {}

    def put(self, value: Any) -> str:
        digest = self.hasher.digest(value)
        self._data[digest] = canonical_json(value)
        return digest

    def has(self, digest: str) -> bool:
        return digest in self._data

    def get(self, digest: str) -> Any:
        text = self._data.get(digest)
        if text is None:
            raise BlobMissing(f"no blob {digest[:12]}")
        value = json.loads(text)
        if self.hasher.digest(value) != digest:
            raise BlobCorrupt(f"blob {digest[:12]} no longer hashes to its name")
        return value

    def corrupt(self, digest: str, text: str) -> None:
        """Overwrite the stored text without re-hashing (used by tamper tests)."""
        self._data[digest] = text


class DirBlobStore:
    """Directory-backed store: ``<root>/<first two hex chars>/<digest>.json``."""

    def __init__(self, root: str | Path, hasher: Hasher | None = None) -> None:
        self.root = Path(root)
        self.hasher: Hasher = hasher or PlainHasher()

    def _path(self, digest: str) -> Path:
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise BlobMissing("a digest is 64 lower-case hex characters")
        return self.root / digest[:2] / f"{digest}.json"

    def put(self, value: Any) -> str:
        digest = self.hasher.digest(value)
        path = self._path(digest)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(canonical_json(value), encoding="utf-8", newline="\n")
        return digest

    def has(self, digest: str) -> bool:
        try:
            return self._path(digest).is_file()
        except BlobMissing:
            return False

    def get(self, digest: str) -> Any:
        path = self._path(digest)
        if not path.is_file():
            raise BlobMissing(f"no blob {digest[:12]}")
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise BlobCorrupt(f"blob {digest[:12]} is not valid JSON") from exc
        if self.hasher.digest(value) != digest:
            raise BlobCorrupt(f"blob {digest[:12]} no longer hashes to its name")
        return value


@dataclass(frozen=True)
class CacheEntry:
    """A stored successful result: digest of the whole output and of each artifact."""

    output_hash: str
    artifact_hashes: Mapping[str, str]


def cache_key(scheme: str, stage: str, version: str, input_hash: str, seed: int | None) -> str:
    """SHA-256 over the five parts; the seed is part of the key so that two seeds never share a result."""
    material = "|".join([scheme, stage, version, input_hash, "-" if seed is None else str(seed)])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class ResultCache:
    """In-memory result cache with hit and miss counters."""

    def __init__(self) -> None:
        self._entries: dict[str, CacheEntry] = {}
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, key: str) -> CacheEntry | None:
        entry = self._entries.get(key)
        if entry is None:
            self.misses += 1
        else:
            self.hits += 1
        return entry

    def put(self, key: str, entry: CacheEntry) -> None:
        self._entries[key] = entry

    def drop(self, key: str) -> None:
        """Forget an entry that cannot be used (its blobs are gone) and count its lookup as a miss instead of a hit."""
        if self._entries.pop(key, None) is not None:
            self.hits -= 1
            self.misses += 1
