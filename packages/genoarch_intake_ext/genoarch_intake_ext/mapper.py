"""The c. to g. mapper for the hand-off contract, built on the annotation step's reference (S19 task 5, second half).

`genoarch_intake.handoff` defines the contract (`TranscriptMapper`) and abstains until a snapshot and a mapper are supplied; it ships no mapper. Sub-step 3b
of `genoarch_annotate` has an offline c. to g. mapper over a pinned reference (offsets, UTRs, minus strand, reference check, normalisation), so this module
wraps it, imported and not copied. The reference is whatever the caller pins: the tests use a SYNTHETIC one (invented contig and transcript). A real
transcript snapshot (F5) is not read here.

The mapper answers with a genomic string only when the 3b check returns a key (`KEYED_STATUSES`: VALID, VALID_NORMALIZED or VALID_ASSUMED). A gene-only
string or a reference mismatch gives no answer, and the contract then abstains with its own code. Indels are normalised by 3b, so the returned
position can differ from the lab's text; that is 3b's rule, not a change made here.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Optional

from genoarch_annotate import Reference, analyse
from genoarch_annotate.codes import KEYED_STATUSES
from genoarch_intake.handoff import HandoffRequest, TranscriptSnapshotRef

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

_KEY = re.compile(r"^(?P<contig>[0-9XY]+)-(?P<pos>[0-9]+)-(?P<ref>[ACGT]+)-(?P<alt>[ACGT]+)$")
ORIGIN = "patient"  # 3b's word for a string that came with the case (the other word is public)


def key_to_hgvs_g(key: str) -> Optional[str]:
    """`1-1000-A-G` as the A10 genomic string `chr1:g.1000A>G`; None for a key that is not a plain chromosome-position-ref-alt key."""
    match = _KEY.match(key)
    if match is None:
        return None
    return f"chr{match['contig']}:g.{match['pos']}{match['ref']}>{match['alt']}"


class AnnotateTranscriptMapper:
    """`TranscriptMapper` over a `genoarch_annotate.Reference`. `run_utc` stamps the 3b check and is passed in, so the result is deterministic."""

    def __init__(self, reference: Reference, run_utc: str) -> None:
        self.reference = reference
        self.run_utc = run_utc

    def check(self, request: HandoffRequest, snapshot: TranscriptSnapshotRef) -> "Mapping[str, Any]":
        """The 3b check of the request's c. string on the snapshot's build."""
        verdict, _info = analyse(self.reference, request.hgvs_c or "", request.variant_id, ORIGIN, snapshot.build, self.run_utc)
        return verdict

    def map_c_to_g(self, request: HandoffRequest, snapshot: TranscriptSnapshotRef) -> Optional[str]:
        """The genomic string of the request's c. change, or None when 3b gives no key (not pinned, wrong build, reference mismatch, out of its domain)."""
        if request.hgvs_c is None:
            return None
        verdict = self.check(request, snapshot)
        if verdict.get("status") not in KEYED_STATUSES or not verdict.get("key"):
            return None
        return key_to_hgvs_g(str(verdict["key"]))


def snapshot_for(reference: Reference, snapshot_id: str, released: str) -> TranscriptSnapshotRef:
    """The snapshot reference for a pinned reference: its id and release date come from the caller (an F5 snapshot), its build from the reference."""
    return TranscriptSnapshotRef(snapshot_id=snapshot_id, build=reference.build, released=released)  # type: ignore[arg-type]
