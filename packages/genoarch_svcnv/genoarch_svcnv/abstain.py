"""Abstention objects and failure-mode text (S20 §5 table and §7), and their conversion to the platform's `Abstention` through `genoarch_interop`.

An abstention here has the S20 shape `{event?, code, reason, message, resolves_with}`. The message is the spec's own wording with its placeholders filled.
`reason` is the
A10 reason of `constants.CODE_REASONS`. `to_platform` converts one with `genoarch_interop.convert_to_abstention`, so a code or reason the platform does not
know fails
loudly instead of passing as free text. An abstention is never turned into a result by anything in this package.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Optional

from genoarch_interop import ConversionError, convert_to_abstention

from .constants import CODE_REASONS, MESSAGES, RESOLVES

if TYPE_CHECKING:  # the result type of `convert_to_abstention`; it is not exported at the top of the interop package
    from genoarch_interop.abstention import Converted


def _points(hundredths: int) -> str:
    """Hundredths as the spec's decimal text (30 becomes 0.30, -5 becomes -0.05)."""
    sign = "-" if hundredths < 0 else ""
    return f"{sign}{abs(hundredths) // 100}.{abs(hundredths) % 100:02d}"


def make_abstention(code: str, *, event: Optional[str] = None, extra_resolves: Sequence[dict[str, Any]] = (), **fields: Any) -> dict[str, Any]:
    """Build one abstention of a known code with the spec's message; `fields` fill the message placeholders (`tiers`, `lo`, `hi`, `resource`, `reason`,
    `as_of`)."""
    if code not in CODE_REASONS:
        raise ValueError("unknown abstention code")
    values = dict(fields)
    if code == "TIER_UNSTABLE":
        values["tiers"] = ", ".join(values["tiers"])
        values["lo"], values["hi"] = _points(values["lo"]), _points(values["hi"])
    out: dict[str, Any] = {
        "code": code,
        "reason": CODE_REASONS[code][0],
        "message": MESSAGES[code].format(**values),
        "resolves_with": [dict(r) for r in RESOLVES[code]],
    }
    out["resolves_with"].extend(dict(r) for r in extra_resolves)
    if event is not None:
        out = {"event": event, **out}
    return out


def to_platform(item: dict[str, Any]) -> "Converted":
    """The platform `Abstention` (or `Denial` for LICENCE_DENIED) for an S20 abstention, through `genoarch_interop.convert_to_abstention`.

    The S20 codes are passed as the code table, so they convert; `UNKNOWN_FIELDS_IGNORED` in the notes only reports the S20 fields (`event`, `text`) the
    platform shape lacks.
    """
    clean = {k: v for k, v in item.items() if k in ("code", "reason", "message", "resolves_with")}
    clean["resolves_with"] = [
        {"action": r["action"], **({"quantity": r["quantity"]} if isinstance(r.get("quantity"), (int, float)) else {})} for r in item["resolves_with"]
    ]
    return convert_to_abstention(clean, shape="code_reason_message_resolves", code_reasons=CODE_REASONS)


__all__ = ["ConversionError", "make_abstention", "to_platform"]
