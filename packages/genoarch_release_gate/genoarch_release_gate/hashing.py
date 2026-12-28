"""One digest function for this package (interface theme TH11, recommended option (a)): the `genoarch_dag` plain hasher over its canonical JSON.

The digest is bare lowercase hex; a `sha256:` prefix is added only at the edge, by `with_prefix`, when a record that follows the golden manifest's
`HashRef` form needs one. `genoarch_schema.canonical.sha256_hex` is the function the golden comparison of `genoarch_qa` uses; the two give the same
digest for every JSON value this package hashes (a test checks it).
"""

from __future__ import annotations

from typing import Any

from genoarch_dag.hashing import PlainHasher

_HASHER = PlainHasher()


def digest(obj: Any) -> str:
    """SHA-256 over the canonical JSON of `obj`, as 64 lowercase hex characters."""
    return _HASHER.digest(obj)


def with_prefix(hex_digest: str) -> str:
    """The `sha256:` form of a bare digest."""
    return hex_digest if hex_digest.startswith("sha256:") else "sha256:" + hex_digest
