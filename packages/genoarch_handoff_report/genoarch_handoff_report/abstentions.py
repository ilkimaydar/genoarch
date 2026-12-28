"""Abstention records, denials, resolving tokens and the 300-character detail guard (IFC02 adapters AD08, AD25, AD26, AD27; themes TH12, TH13, TH14).

Stage specs write an abstention in five shapes; `genoarch_interop.to_abstention` converts them to the schema `Abstention` when the A10 reason of a stage code is
known. This module supplies the per-code table (`Picks.abstention_reasons`, DEFAULT_ASSUMED TH13), turns the free sentences of S06 into registered action tokens
with the sentence kept in `detail`, refuses a detail text of more than 300 characters instead of cutting it, and rebuilds a DENIED stage envelope so that it
carries a denial and no output hash. `consent_missing` is a denial, never an abstention reason.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from genoarch_interop import ConversionError
from genoarch_interop import convert_to_abstention as _to_abstention
from genoarch_interop.abstention import Converted
from genoarch_schema import ResolveWith
from genoarch_schema.runs import Denial

from .codes import HandoffRefusal
from .picks import DEFAULT_PICKS, Picks, default_assumed

MAX_DETAIL = 300  # genoarch_schema Detail
CONSENT_DENIAL_CODE = "GOV_ATTESTATION_REQUIRED"  # genoarch_schema GovCode; the code for consent_missing is an IFC02 pick (AD25), the owner confirms


def fit_detail(text: str) -> str:
    """The text unchanged when it fits the schema's 300-character detail; otherwise `HR-DETAIL-LONG`. Nothing is cut."""
    if not isinstance(text, str) or len(text) > MAX_DETAIL:
        raise HandoffRefusal("HR-DETAIL-LONG")
    return text


def template_overruns(templates: Mapping[str, str]) -> dict[str, int]:
    """Names and lengths of the templates (or filled messages) that exceed the detail limit; empty when all fit. Run it once over every stage's texts."""
    return {name: len(text) for name, text in templates.items() if len(text) > MAX_DETAIL}


@default_assumed("TH12")
def resolve_with(action_text: str, quantity: Optional[float] = None, picks: Picks = DEFAULT_PICKS) -> tuple[ResolveWith, str]:
    """A resolving sentence as a registered action token plus the sentence as detail text. DEFAULT_ASSUMED TH12.

    S06 writes a sentence where the schema takes a lower-case token. The tokens come from `picks.resolve_tokens` (they still need registering, owner decision
    OD-044); a sentence with no entry is refused with `HR-RESOLVE-TOKEN`, and a quantity that is not a non-negative number is refused by the schema.
    """
    detail = fit_detail(action_text)
    token = next((tok for prefix, tok in picks.resolve_tokens.items() if detail.startswith(prefix)), None)
    if token is None:
        raise HandoffRefusal("HR-RESOLVE-TOKEN")
    try:
        return ResolveWith(action=token, quantity=quantity), detail
    except ValueError:
        raise HandoffRefusal("HR-RESOLVE-TOKEN") from None


@default_assumed("TH12", "TH13")
def convert_abstention(obj: Mapping[str, Any], stage: str, picks: Picks = DEFAULT_PICKS) -> Converted:
    """Any stage's abstention as a schema `Abstention` (or a `Denial` for a denial reason), through the per-code table of `picks`. DEFAULT_ASSUMED TH12, TH13.

    The text field (`message` or `detail`) must fit 300 characters. A code or reason with no table entry raises `HR-REASON-UNMAPPED` with the interop code in
    `detail_code`; nothing is turned into a result.
    """
    text = obj.get("detail") if "detail" in obj else obj.get("message")
    if isinstance(text, str):
        fit_detail(text)
    try:
        return _to_abstention(obj, stage=stage, code_reasons=picks.abstention_reasons, allow_inferred=True)
    except ConversionError as exc:
        raise HandoffRefusal("HR-REASON-UNMAPPED", exc.code) from None


@default_assumed("TH12", "TH13")
def convert_s06_abstention(item: Mapping[str, Any], picks: Picks = DEFAULT_PICKS) -> Converted:
    """An S06 verdict abstention (`code`, `message`, `resolves_with` of sentences) as a schema record: sentences become tokens, the message stays as detail.

    The first sentence's text is not added to the detail; each sentence that has no registered token raises `HR-RESOLVE-TOKEN`.
    """
    steps = []
    for step in item.get("resolves_with") or []:
        token, _ = resolve_with(str(step.get("action", "")), step.get("quantity"), picks)
        steps.append({"action": token.action, **({"quantity": token.quantity} if token.quantity is not None else {})})
    converted = {"code": item.get("code"), "message": item.get("message"), "resolves_with": steps}
    return convert_abstention(converted, "S06", picks)


@default_assumed("TH14")
def fix_denied(envelope: Mapping[str, Any]) -> dict[str, Any]:
    """A DENIED stage envelope rebuilt the way the run rules want it: a denial, no abstention, no output hash, no cascade status. DEFAULT_ASSUMED TH14.

    Rules RN-02 and RN-04 of the schema tie DENIED to a denial and an output hash to SUCCEEDED or ABSTAINED. The old S08 example carried an abstention with
    `consent_missing`, an output hash and a cascade status. The code `GOV_ATTESTATION_REQUIRED` is an IFC02 pick; `resolves_with` stays empty until the
    message register names the actions. Any envelope that is not DENIED is returned unchanged (as a plain dictionary).
    """
    env = dict(envelope)
    if env.get("status") != "DENIED":
        return env
    old = env.get("abstention") or {}
    text = old.get("detail") if isinstance(old, Mapping) else None
    detail = fit_detail(text) if isinstance(text, str) and text else None
    denial = Denial(code=CONSENT_DENIAL_CODE, detail=detail, resolves_with=[])
    kept = {key: value for key, value in env.items() if key not in ("abstention", "output_hash", "cascade_status")}
    kept["denial"] = denial.model_dump(mode="json", exclude_none=True)
    return kept


__all__ = [
    "CONSENT_DENIAL_CODE",
    "MAX_DETAIL",
    "convert_abstention",
    "convert_s06_abstention",
    "fit_detail",
    "fix_denied",
    "resolve_with",
    "template_overruns",
]
