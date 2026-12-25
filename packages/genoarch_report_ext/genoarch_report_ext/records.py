"""The one check for a record that a person makes in a human session (an opt-in, a consent decision, a review).

S17 section 4.4 says a sign-off is live only if it came from a human session, names a person and is judged against the evidence now. The records of this package
(the fragment opt-in, the deposit consent, the counsel review) follow the same rule: this module checks one and never makes one. A record is a mapping with
`actor_type` "human_session", a `scope`, a reference to the person, a digest of the thing it was made for and a UTC decision time. The checks read
the shape only;
whether the person is who they say is the identity layer's task (S17 task 6, not built here). Research use only.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional

from genoarch_prov import parse_utc_timestamp

from .errors import ExtRefused


def check_person_record(record: Any, *, scope: str, ref_field: str, digest_field: str, digest: str, invalid: str, stale: Optional[str] = None) -> None:
    """Refuse `invalid` when `record` is not a human-session record of `scope`.

    Refuse `stale` (or `invalid` when no stale code is given) when the record names another digest.
    """
    ok = (
        isinstance(record, Mapping)
        and record.get("actor_type") == "human_session"
        and record.get("scope") == scope
        and isinstance(record.get(ref_field), str)
        and bool(record[ref_field])
        and isinstance(record.get(digest_field), str)
        and parse_utc_timestamp(record.get("decided_at")) is not None
    )
    if not ok:
        raise ExtRefused(invalid)
    if record[digest_field] != digest:
        raise ExtRefused(stale or invalid)


__all__ = ["check_person_record"]
