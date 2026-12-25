"""The E2 egress rule of SB2 section 3 and SF3 section 4.6 for the service and registry lanes, and the replay store (SB2-08).

`Egress.send(payload, dest)` is the one door. It refuses unless the destination is known, the payload holds variant strings and nothing else, no string
carries
a phenotype id or a personal word, and the governance gate allows level E2 for that destination. The reference mock of SB2_examples sets the same four
rules.
The gate is injected: `gate_from_gov` builds one from `genoarch_gov.check`. No destination here makes a network call; a destination is a `Worker` that the
caller injects.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple

from genoarch_connectors.egress import require_search_text
from genoarch_connectors.errors import EgressRefusedError

from .events import Emitter

LEVEL = "E2"  # variant strings only (SF3 section 4.6)
_PERSONAL = re.compile(r"HP:\d|\b(male|female|age|years?)\b", re.I)


class EgressRefused(Exception):
    """The door stayed shut. `code` names the rule; the message holds no string that was offered."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(code + (": " + message if message else ""))
        self.code = code


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    code: str = ""
    message: str = ""


Gate = Callable[[str, str], GateDecision]


class Worker(Protocol):
    """A destination: a self-hosted worker or an external REST client (SB2-D1, SB2-D2). The caller injects it; `validate` returns one answer per call."""

    name: str
    version: str

    def validate(self, variants: Sequence[str]) -> Mapping[str, Any]:  # pragma: no cover - protocol
        ...


def gate_from_gov(record: Mapping[str, Any], now: datetime) -> Gate:
    """A gate over `genoarch_gov.check(record, "egress", {level, processor}, now=now)`. Allow and allow-with-conditions pass; anything else does not."""
    import genoarch_gov as gov  # imported late: the gate is optional

    def gate(level: str, dest: str) -> GateDecision:
        decision = gov.check(record, "egress", {"level": level, "processor": dest}, now=now)
        verdict = getattr(decision.verdict, "value", str(decision.verdict))
        return GateDecision(verdict in ("allow", "allow_with_conditions"), getattr(getattr(decision, "code", None), "value", "") or "", "")

    return gate


def strings_only(payload: Mapping[str, Any]) -> List[str]:
    """The variant strings of an E2 payload, or an EgressRefused. Exactly one key (`variants`), a non-empty list of strings, each clean."""
    if not isinstance(payload, Mapping) or set(payload) != {"variants"}:
        raise EgressRefused("E2_STRINGS_ONLY", "E2 allows variant strings only")
    variants = payload["variants"]
    if not isinstance(variants, (list, tuple)) or not variants or not all(isinstance(v, str) for v in variants):
        raise EgressRefused("E2_STRINGS_ONLY", "variants must be a non-empty list of strings")
    for text in variants:
        if _PERSONAL.search(text):
            raise EgressRefused("E2_NON_VARIANT_CONTENT", "non-variant content")
        try:
            require_search_text(text, allow_variant=True)
        except EgressRefusedError:
            raise EgressRefused("E2_NON_VARIANT_CONTENT", "a string failed the connectors' input guard") from None
    return list(variants)


class Egress:
    """The door. `calls` records `(destination, number of strings)` only, never the strings."""

    def __init__(self, gate: Gate, destinations: Mapping[str, Worker], *, emitter: Optional[Emitter] = None) -> None:
        self._gate = gate
        self._destinations = dict(destinations)
        self._emit = emitter or Emitter(None, None, "run", "annotate_ext_egress")
        self.calls: List[Tuple[str, int]] = []

    def send(self, payload: Mapping[str, Any], dest: str) -> Mapping[str, Any]:
        worker = self._destinations.get(dest)
        if worker is None:
            raise EgressRefused("E2_DESTINATION_UNKNOWN", "destination not in processors_allowed")
        variants = strings_only(payload)
        decision = self._gate(LEVEL, dest)
        if not decision.allowed:
            raise EgressRefused("E2_GATE_DENIED", decision.code)
        self.calls.append((dest, len(variants)))
        self._emit.emit("resource_called", activity="egress.send:" + dest, detail={"level": LEVEL, "strings": len(variants)})
        return worker.validate(variants)


def request_digest(dest: str, variants: Sequence[str]) -> str:
    """Hash of the request, so a stored answer is found without keeping the string in clear as an index."""
    return hashlib.sha256(json.dumps({"dest": dest, "variants": list(variants)}, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


class ReplayStore:
    """Answers kept for replay (SB2 section 4, 3b step 7: stored for replay). Keys are request digests. It holds the answers as received, which name
    alleles,
    so the caller decides whether and where to persist `to_dict()` (a governance matter), and a SYNTHETIC store is the only kind in this package's tests."""

    def __init__(self, items: Optional[Mapping[str, Mapping[str, Any]]] = None) -> None:
        self._items: Dict[str, Dict[str, Any]] = {k: dict(v) for k, v in (items or {}).items()}

    def get(self, dest: str, variants: Sequence[str]) -> Optional[Mapping[str, Any]]:
        item = self._items.get(request_digest(dest, variants))
        return item["answer"] if item else None

    def put(self, dest: str, variants: Sequence[str], answer: Mapping[str, Any], recorded_utc: str) -> None:
        self._items[request_digest(dest, variants)] = {"answer": dict(answer), "recorded_utc": recorded_utc, "destination": dest}

    def __len__(self) -> int:
        return len(self._items)

    def to_dict(self) -> Dict[str, Any]:
        return {digest: self._items[digest] for digest in sorted(self._items)}
