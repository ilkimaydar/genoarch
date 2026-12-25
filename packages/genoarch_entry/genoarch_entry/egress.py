"""F1b: the identifiers-only egress check and the capture of what leaves (SX1 section 4 F1b "CI fails on any outbound payload that is not identifiers"; F1B-5).

Every call a question makes to a step goes through `guarded_call`: the payload is built from the accepted question only, checked, appended to the capture as
canonical JSON, and only then handed to the injected client. A payload may carry the step name, identifiers (HGNC, MONDO, ORPHA), and two closed values: the
as-of date and a mechanism from the closed list (SX1 section 6 passes `knowledge_asof` to every step). Free text, a person or sample field or a variant-like
string makes `check_outbound` return a problem token, and `guarded_call` then raises `EgressRefused` before the client is reached. This module opens no
connection; the client is injected (the default in tests is the SYNTHETIC `ReplayStepClient`).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple

from genoarch_schema import canonical_json

from .ids import MECHANISMS, is_disease_id, is_gene_id, is_real_date, variant_like

PAYLOAD_KEYS = ("stage", "ids", "knowledge_asof", "mechanism_set")
_STAGE_NAME = re.compile(r"(?:S[0-9]{2}|[0-9]{1,2}[a-z])")
MAX_IDS = 60  # 50 genes plus 10 diseases (SX1 section 2)


class EgressRefused(RuntimeError):
    """A payload that is not identifiers was about to leave. Nothing was sent. The message names the problem token only, never the value."""


class StepClient(Protocol):
    """What a step client must offer: one call per (step, identifiers). Real clients belong to the step packages; none exists for S06, S09, S11, S14 or 4c
    yet."""

    def call(self, stage: str, ids: Sequence[str], *, knowledge_asof: Optional[str], mechanism_set: Sequence[str]) -> Mapping[str, Any]: ...


def check_outbound(payload: Any) -> List[str]:
    """Problem tokens for one outbound payload; an empty list means the payload carries identifiers (and the two closed values) only."""
    if not isinstance(payload, Mapping):
        return ["not_an_object"]
    problems: List[str] = []
    extra = sorted(str(k) for k in payload if k not in PAYLOAD_KEYS)
    if extra:
        problems.append("key_not_allowed")
    stage = payload.get("stage")
    if not isinstance(stage, str) or _STAGE_NAME.fullmatch(stage) is None:
        problems.append("stage_not_a_step_name")
    ids = payload.get("ids")
    if not isinstance(ids, list) or not ids or len(ids) > MAX_IDS:
        problems.append("ids_missing_or_too_many")
    elif not all(is_gene_id(i) or is_disease_id(i) for i in ids):
        problems.append("id_not_an_identifier")
    if "knowledge_asof" in payload and not is_real_date(payload["knowledge_asof"]):
        problems.append("asof_not_a_date")
    if "mechanism_set" in payload:
        mechanisms = payload["mechanism_set"]
        if not isinstance(mechanisms, list) or any(not isinstance(m, str) or m not in MECHANISMS for m in mechanisms):
            problems.append("mechanism_not_closed")
    try:
        text = canonical_json(payload)
    except (TypeError, ValueError):
        return problems + ["not_canonicalisable"]
    if variant_like(text):
        problems.append("variant_like_text")
    return problems


class EgressCapture:
    """The list of canonical-JSON payloads that left, in order. A test reads it; a denied or skipped step leaves nothing in it."""

    def __init__(self) -> None:
        self._sent: List[str] = []

    @property
    def sent(self) -> Tuple[str, ...]:
        return tuple(self._sent)

    def record(self, payload: Mapping[str, Any]) -> None:
        self._sent.append(canonical_json(payload))


def guarded_call(
    client: StepClient, capture: EgressCapture, stage: str, ids: Sequence[str], *, knowledge_asof: Optional[str] = None, mechanism_set: Sequence[str] = ()
) -> Mapping[str, Any]:
    """Check, capture, then call. Raises `EgressRefused` (and calls nothing) when the payload is not identifiers."""
    payload: Dict[str, Any] = {"stage": stage, "ids": list(ids)}
    if knowledge_asof is not None:
        payload["knowledge_asof"] = knowledge_asof
    if mechanism_set:
        payload["mechanism_set"] = list(mechanism_set)
    problems = check_outbound(payload)
    if problems:
        raise EgressRefused("outbound payload refused: " + ",".join(problems))
    capture.record(payload)
    return client.call(stage, tuple(ids), knowledge_asof=knowledge_asof, mechanism_set=tuple(mechanism_set))


class ReplayStepClient:
    """A SYNTHETIC replay client: it answers every call with a canned, labelled result and never touches a network.

    It stands in for the step packages of S06, S09, S11, S14 and 4c, which do not exist yet (integration shim). The answer says nothing about any gene or
    disease: it echoes the number of identifiers and carries one invented pin so that the run record has something to pin.
    """

    def __init__(self) -> None:
        self.calls: List[Tuple[str, Tuple[str, ...]]] = []

    def call(self, stage: str, ids: Sequence[str], *, knowledge_asof: Optional[str], mechanism_set: Sequence[str]) -> Mapping[str, Any]:
        self.calls.append((stage, tuple(ids)))
        return {
            "synthetic": True,
            "stage": stage,
            "n_ids": len(ids),
            "pins": [{"resource_id": "synthetic_public_record", "release_id": "synthetic-release-1"}],
        }
