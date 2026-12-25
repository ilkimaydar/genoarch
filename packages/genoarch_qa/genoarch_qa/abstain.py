"""The single abstention-code map (V01 F15): stage codes to A10 reasons, and a normaliser for the five shapes the stage specs use.

The map holds only pairings that a source gives: the six rows of SL10's golden-manifest example and the six `spec_exact` cards of SL11's catalogue
(whose own status flags say "my pick" where the mapping is a proposal). Every other code is UNMAPPED and raises; nothing is guessed. V01 F15 is
open for the owner, so this file will change.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Optional

from pydantic import Field, model_validator

from ._base import IsoDate, ShortText, StrictModel, Text
from .constants import A10_REASONS, PROPOSED_REASONS
from .models import AbstentionMapEntry

MAP_FILE = Path(__file__).resolve().parent / "data" / "abstention_code_map.json"
ALL_REASONS = tuple(A10_REASONS) + tuple(PROPOSED_REASONS)


class MapEntry(AbstentionMapEntry):
    """A map entry with its provenance: where the pairing comes from and whether it is an example or a proposed pick."""

    status: Literal["example", "proposed_pick"]
    source: ShortText


class AbstentionMap(StrictModel):
    """The data file of the map."""

    read_on: IsoDate
    note: Text
    reasons: Annotated[list[str], Field(min_length=1)]
    entries: list[MapEntry] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def _distinct(self) -> "AbstentionMap":
        keys = [(e.stage, e.stage_code) for e in self.entries]
        if len(set(keys)) != len(keys) or any(e.a10_reason not in ALL_REASONS for e in self.entries) or list(self.reasons) != list(ALL_REASONS):
            raise ValueError("GC-11: one entry per (stage, stage_code), reasons from A10 or V01 F15, and the reason list as in constants")
        return self

    def lookup(self, stage: str, code: str) -> Optional[str]:
        """The A10 reason for a stage code, or None when the map has no entry."""
        for e in self.entries:
            if e.stage == stage and e.stage_code == code:
                return e.a10_reason
        return None

    def manifest_entries(self) -> list[AbstentionMapEntry]:
        """The entries in the three-field form a golden manifest carries."""
        return [AbstentionMapEntry(stage=e.stage, stage_code=e.stage_code, a10_reason=e.a10_reason) for e in self.entries]


def load_map(path: Optional[Path] = None) -> AbstentionMap:
    """Read and validate the map data file."""
    return AbstentionMap.model_validate(json.loads(Path(path or MAP_FILE).read_text(encoding="utf-8")))


class AbstentionMapError(ValueError):
    """The normaliser could not give an A10 reason; `kind` is UNMAPPED, CONFLICT, SHAPE or INVALID_REASON."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(f"{kind}: {message}")
        self.kind = kind


@dataclass(frozen=True)
class Normalised:
    """An abstention in the one shape: stage, the stage's own code (if any), the A10 reason and which of the five shapes it came in."""

    stage: str
    code: Optional[str]
    a10_reason: str
    shape: str



def normalise_abstention(stage: str, raw: Mapping[str, Any], mapping: AbstentionMap) -> Normalised:
    """Turn one stage's abstention object into (stage, code, A10 reason).

    Shapes: A10 `{reason, detail, statistic, next_action}`; `{code, message, resolves_with}`; the same with a `reason`; `{reason, detail_code}`;
    `{code, message}`. A `reason` is used as given and must be an A10 or F15 reason; a code is looked up. When both are present and the map disagrees
    with the stated reason the result is CONFLICT.
    """
    if not isinstance(raw, Mapping):
        raise AbstentionMapError("SHAPE", "an abstention is an object")
    reason, code = raw.get("reason"), raw.get("code", raw.get("detail_code"))
    if code is not None and (not isinstance(code, str) or len(code) > 64):
        raise AbstentionMapError("SHAPE", "a code is a string of at most 64 characters")
    mapped = mapping.lookup(stage, code) if isinstance(code, str) else None
    if reason is not None:
        if reason not in ALL_REASONS:
            raise AbstentionMapError("INVALID_REASON", "the reason is not an A10 or V01 F15 reason")
        if mapped is not None and mapped != reason:
            raise AbstentionMapError("CONFLICT", f"the map gives {mapped} for {stage} {code} but the stage states {reason}")
        shape = "reason+code" if code is not None else "a10"
        return Normalised(stage, code, reason, shape)
    if isinstance(code, str):
        if mapped is None:
            raise AbstentionMapError("UNMAPPED", f"no A10 reason is mapped for {stage} {code}")
        return Normalised(stage, code, mapped, "code")
    raise AbstentionMapError("SHAPE", "an abstention has a reason or a code")
