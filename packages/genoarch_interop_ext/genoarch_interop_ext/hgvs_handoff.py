"""HGVS hand-off record (SF4 task 4, sections 4.2 and 7; owner decision D-SF4-2, built under the recommended default: offline only).

`genoarch_interop.gate_hgvs` is the HGVS policy as a gate (versioned accession and build required, no service, a `c.` string is never converted). What the
spec adds in task 4 is the hand-off: a `c.` description goes to the F5 transcript snapshot, and the answer comes back as a genomic description that is gated
again. This module builds that record. Nothing here parses `c.` positions or reaches a service: the converter is a callable the caller injects (the S04 or S19
side, or a later snapshot reader), and the record never repeats the input string. The option "public REST validation" of D-SF4-2 would send variant strings
to a third party and is never built.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_interop import gate_hgvs

from .settings import DEFAULT_SETTINGS, Settings

Converter = Callable[[str, Optional[str]], Optional[str]]
HAND_OFF_TARGET = "F5 transcript snapshot"


@dataclass(frozen=True)
class HgvsHandoff:
    """`status` is `keyed`, `converted`, `needs_transcript_snapshot` or `refused`. The record holds codes and a key, never the description."""

    status: str
    key: Optional[str]
    gate_code: Optional[str]
    coordinate_type: Optional[str]
    needs: tuple[str, ...]
    hand_off_to: Optional[str]
    default_assumed: tuple[dict[str, str], ...]

    def to_dict(self) -> dict[str, Any]:
        """JSON-like form."""
        return {
            "status": self.status,
            "key": self.key,
            "gate_code": self.gate_code,
            "coordinate_type": self.coordinate_type,
            "needs": list(self.needs),
            "hand_off_to": self.hand_off_to,
            "default_assumed": list(self.default_assumed),
        }


def handoff_hgvs(text: Any, *, build: Optional[str] = None, converter: Optional[Converter] = None, settings: Settings = DEFAULT_SETTINGS) -> HgvsHandoff:
    """Gate one HGVS description and say what has to happen next.

    A genomic description with a versioned `NC_` accession is keyed at once. A transcript (`c.`) description is `needs_transcript_snapshot` unless the caller
    injected a `converter(text, build)` that returns a genomic description; that answer goes through the gate again, so a converter cannot smuggle in an
    unversioned or wrong-build string. Any other refusal is reported with its gate code.
    """
    settings.require("D-SF4-2")
    if settings.identifier_policy == "public_rest_hgvs":  # pragma: no cover - require() already refuses it; kept as a second lock
        raise AssertionError("a public service is never called")
    labels = tuple(settings.label("D-SF4-2"))
    first = gate_hgvs(text, build=build)
    if first.status == "keyed":
        return HgvsHandoff("keyed", first.key, None, first.coordinate_type, (), None, labels)
    if first.status == "unresolved" and first.code == "HGVS_NEEDS_TRANSCRIPT_SNAPSHOT":
        if converter is None:
            return HgvsHandoff("needs_transcript_snapshot", None, first.code, first.coordinate_type, tuple(first.resolves_with), HAND_OFF_TARGET, labels)
        genomic = converter(text, build)
        second = gate_hgvs(genomic, build=build) if genomic is not None else None
        if second is not None and second.status == "keyed":
            return HgvsHandoff("converted", second.key, None, first.coordinate_type, (), HAND_OFF_TARGET, labels)
        code = second.code if second is not None else "E_CONVERTER_NO_ANSWER"
        return HgvsHandoff("refused", None, code, first.coordinate_type, ("supply_transcript_snapshot",), HAND_OFF_TARGET, labels)
    return HgvsHandoff("refused", None, first.code, first.coordinate_type, tuple(first.resolves_with), None, labels)


__all__ = ["HAND_OFF_TARGET", "HgvsHandoff", "handoff_hgvs"]
