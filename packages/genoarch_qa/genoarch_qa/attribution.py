"""Attribute a golden change to a cause from S08's release delta (SL10 section 4.1 and 4.2).

The input is the `ReleaseDeltaReport` shape of S08 (`changed`, `minimal_sets`, `necessary_pins`, `chronological_flip_pin`, `method`, `code_only_replay`,
`unattributable`, `integrity`). The causes are SL10's: data pin, code, model, calibration, unattributable. A change with no usable delta is unattributable,
and an unattributable golden change gives HOLD.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from .constants import CAUSES


@dataclass(frozen=True)
class Attribution:
    """The cause of one change and the reason in words."""

    cause: str
    detail: str


def _resources(delta: Mapping[str, Any]) -> set[str]:
    out: set[str] = set()
    for group in delta.get("minimal_sets") or []:
        for item in group if isinstance(group, (list, tuple, set)) else [group]:
            out.add(item.get("resource") if isinstance(item, Mapping) else str(item))
    return {r for r in out if isinstance(r, str) and r}


def attribute_change(delta: Optional[Mapping[str, Any]], resource_kinds: Optional[Mapping[str, str]] = None) -> Attribution:
    """The cause of a golden change given an S08-style delta. `resource_kinds` maps a resource id to "data pin", "model" or "calibration" (default "data pin").

    * no delta, a delta whose `integrity` is not "reproduced", or any entry in `unattributable`: unattributable;
    * the code-only replay flipped and no pin set is needed: code;
    * the code-only replay stayed the same and minimal pin sets exist: the kind of the resources in the sets (one kind only; mixed kinds: unattributable);
    * both a code flip and pin sets, or neither: unattributable (the change must be split before it can be signed off).
    """
    if not isinstance(delta, Mapping):
        return Attribution("unattributable", "no release delta was supplied")
    if delta.get("integrity") != "reproduced":
        return Attribution("unattributable", "the release delta did not reproduce R0 (integrity is not 'reproduced')")
    if delta.get("unattributable"):
        return Attribution("unattributable", "the release delta lists unattributable changes")
    resources = _resources(delta)
    flipped = delta.get("code_only_replay") == "flipped"
    if flipped and not resources:
        return Attribution("code", "the code-only replay on the old pins gives the changed output")
    if flipped:
        return Attribution("unattributable", "both the code change and a pin change reproduce the change; split it")
    if not resources:
        return Attribution("unattributable", "the delta names no pin set and the code-only replay did not flip")
    kinds = {(resource_kinds or {}).get(r, "data pin") for r in resources}
    unknown = kinds - set(CAUSES)
    if unknown or len(kinds) != 1:
        return Attribution("unattributable", "the necessary pins are of more than one kind" if not unknown else "a resource kind is not one of SL10's causes")
    return Attribution(kinds.pop(), "the minimal sufficient pin set is of this kind and the code-only replay is unchanged")
