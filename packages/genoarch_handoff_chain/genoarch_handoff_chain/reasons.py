"""One reason register for every stage code, and one abstention normaliser (IFC01-CODEUNMAPPED, -RESOLVE_S03, -RESOLVE_S16, -RESOLVE_S20;
IFC04 themes TH13 and TH12).

`genoarch_interop.CODE_REASONS` maps only the codes that S04, S05 and S13 state. Each stage package that ships its own table keeps it; this module
composes them by import into one register keyed by (stage, code), so the same code name in two stages (BUILD_UNDETERMINED is in S02 and S20 with different
picks, PEDIGREE_INCONSISTENT is in S03 and S16) never collides. S03 ships no table: its seven codes get the picks of `settings.ReasonPicks`
(DEFAULT_ASSUMED, decision TH13, option (a); every pick UNVERIFIED until the stage owner confirms it).

`normalise_abstention` turns one stage abstention into the platform `Abstention` through `genoarch_interop.convert_to_abstention`. It also repairs the
two things the converter drops without a sound: a free-text action (S03, S02) becomes a token action and the sentence is kept beside it, and the S20
event id is carried inside the detail. A code with no register row and no stated reason is refused (`ABSTENTION_CODE_UNMAPPED`); it is never guessed,
and an abstention is never turned into a result.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Optional

from genoarch_interop import ConversionError, convert_to_abstention
from genoarch_schema import Abstention

from .errors import HandoffRefused
from .ids import SV_EVENT
from .settings import DEFAULT_REASON_PICKS, ReasonPicks

_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
MAX_DETAIL = 300
FALLBACK_ACTION = "see_message"  # the token used when a sentence gives no usable words; the same word as the S02 package uses
STAGES = ("S01", "S02", "S03", "S04", "S16", "S20")


@dataclass(frozen=True)
class ReasonRow:
    """One row of the register: the stage, the code, the A10 reason and where the pick comes from."""

    stage: str
    code: str
    reason: str
    source: str


def _word(value: Any) -> str:
    return str(getattr(value, "value", value))


@lru_cache(maxsize=8)
def _register(picks: ReasonPicks) -> tuple[ReasonRow, ...]:
    from genoarch_evidence.envelope import S04_CODE_REASONS
    from genoarch_pedigree.abstain import CODE_REASONS as S16_CODE_REASONS
    from genoarch_phenotyping.bridge import REASON_OF_CODE as S01_REASONS
    from genoarch_svcnv.constants import CODE_REASONS as S20_CODE_REASONS
    from genoarch_variants.abstain import A10_REASON as S02_REASONS

    rows = [ReasonRow("S01", code, _word(reason), "genoarch_phenotyping.bridge.REASON_OF_CODE") for code, reason in S01_REASONS.items()]
    rows += [ReasonRow("S02", code, _word(reason), "genoarch_variants.abstain.A10_REASON") for code, reason in S02_REASONS.items()]
    rows += [ReasonRow("S03", code, reason, f"{picks.label} {picks.decision} (UNVERIFIED)") for code, reason in picks.s03]
    rows += [ReasonRow("S04", code, reason, source) for code, (reason, source) in S04_CODE_REASONS.items()]
    rows += [ReasonRow("S16", code, reason, source) for code, (reason, source) in S16_CODE_REASONS.items()]
    rows += [ReasonRow("S20", code, reason, source) for code, (reason, source) in S20_CODE_REASONS.items()]
    return tuple(sorted(rows, key=lambda row: (row.stage, row.code)))


def reason_register(picks: ReasonPicks = DEFAULT_REASON_PICKS) -> tuple[ReasonRow, ...]:
    """Every (stage, code) row, sorted. Stage tables are read from the stage packages; the S03 rows come from `picks`."""
    return _register(picks)


def reason_table(stage: str, picks: ReasonPicks = DEFAULT_REASON_PICKS) -> dict[str, tuple[str, str]]:
    """The `code_reasons` argument of `convert_to_abstention` for one stage: code to (reason, source)."""
    if stage not in STAGES:
        raise HandoffRefused("ABSTENTION_SHAPE_UNKNOWN", cause="stage")
    return {row.code: (row.reason, row.source) for row in _register(picks) if row.stage == stage}


def unmapped_codes(picks: ReasonPicks = DEFAULT_REASON_PICKS) -> tuple[str, ...]:
    """Codes that S03 declares (its `S03_ABSTENTION_CODES`) and the register does not cover; empty when the gap of IFC01-CODEUNMAPPED is closed."""
    from genoarch_annotate.codes import S03_ABSTENTION_CODES

    have = {row.code for row in _register(picks) if row.stage == "S03"}
    return tuple(code for code in S03_ABSTENTION_CODES if code not in have)


def action_token(text: Any) -> str:
    """The token action for a sentence: the first five words in lower case joined by `_` (letters and digits only, at most 48 characters).
    Text with no usable word gives `see_message`. The same rule as the S02 package applies, so both stages give the same tokens."""
    if not isinstance(text, str):
        return FALLBACK_ACTION
    words = "".join(ch if ch.isascii() and ch.isalnum() else " " for ch in text.lower()).split()
    token = "_".join(words[:5])[:48].rstrip("_")
    return token if _TOKEN.match(token) else FALLBACK_ACTION


@dataclass(frozen=True)
class Normalised:
    """The result of `normalise_abstention`. `action_texts` pairs each token action with the sentence it replaced (the schema holds the token only)."""

    stage: str
    code: Optional[str]
    abstention: Optional[Abstention]
    denial: Optional[Any]
    reason_origin: str
    action_texts: tuple[tuple[str, str], ...]
    notes: tuple[str, ...]


_ACTION_KEYS = frozenset({"action", "quantity", "text", "value", "id", "needs", "provider"})


def _quantity(row: Mapping[str, Any], notes: list[str]) -> Any:
    """The numeric quantity of an action row. S16 rows give `quantity` and `value` (a gain); the S16 package takes the gain when the row has no quantity, and so
    does this function (note `VALUE_USED_AS_QUANTITY`; the pick is the package's and UNVERIFIED)."""
    if row.get("quantity") is not None:
        return row["quantity"]
    if row.get("value") is not None:
        notes.append("VALUE_USED_AS_QUANTITY")
        return row["value"]
    return None


def _actions(raw: Any, texts: list[tuple[str, str]], notes: list[str]) -> list[Any]:
    out: list[Any] = []
    for item in raw if isinstance(raw, (list, tuple)) else []:
        row = dict(item) if isinstance(item, Mapping) else {"action": item}
        if set(row) - _ACTION_KEYS:
            notes.append("RESOLVES_FIELDS_NOT_CARRIED")
        if {"id", "needs"} & set(row):
            notes.append("RESOLVES_ID_AND_NEEDS_NOT_CARRIED")
        action = row.get("action")
        if not (isinstance(action, str) and _TOKEN.match(action)):
            token = action_token(action)
            if token == FALLBACK_ACTION:
                notes.append("ACTION_TEXT_UNUSABLE")
            if isinstance(action, str) and action.strip():
                texts.append((token, action.strip()))
            action = token
        elif isinstance(row.get("text"), str) and row["text"].strip():
            texts.append((action, row["text"].strip()))  # S20 gives a token and the sentence side by side
        out.append({"action": action, "quantity": _quantity(row, notes)})
    return out


def normalise_abstention(obj: Any, *, stage: str, picks: ReasonPicks = DEFAULT_REASON_PICKS) -> Normalised:
    """One stage abstention as the platform `Abstention` (or the `Denial` of a licence reason), with the register of `stage` as the code table.

    Refusals: `ABSTENTION_SHAPE_UNKNOWN` (not a mapping, stage unknown, fields fit none of the five shapes), `ABSTENTION_CODE_UNMAPPED` (no stated reason and no
    register row for the code at this stage). A stated reason that disagrees with the register is refused as well (`ABSTENTION_SHAPE_UNKNOWN` with the library
    code as cause); the table never overrides what a stage said.
    """
    if not isinstance(obj, Mapping):
        raise HandoffRefused("ABSTENTION_SHAPE_UNKNOWN", cause="not a mapping")
    table = reason_table(stage, picks)
    texts: list[tuple[str, str]] = []
    notes: list[str] = []
    row = dict(obj)
    if "resolves_with" in row:
        row["resolves_with"] = _actions(row["resolves_with"], texts, notes)
    event = row.pop("event", None)
    if event is not None:
        message = row.get("message") if isinstance(row.get("message"), str) else row.get("detail")
        if isinstance(event, str) and SV_EVENT.match(event) and isinstance(message, str):
            suffix = f" [event {event}]"
            row["detail" if "detail" in row and "message" not in row else "message"] = message[: MAX_DETAIL - len(suffix)] + suffix
            notes.append("EVENT_CARRIED_IN_DETAIL")
        else:
            notes.append("EVENT_DROPPED")
    try:
        converted = convert_to_abstention(row, code_reasons=table)
    except ConversionError as error:
        refusal = "ABSTENTION_CODE_UNMAPPED" if error.code == "CODE_UNMAPPED" else "ABSTENTION_SHAPE_UNKNOWN"
        raise HandoffRefused(refusal, cause=error.code) from error
    code = converted.abstention.code if converted.abstention is not None else (converted.denial.code if converted.denial is not None else None)
    stated = isinstance(obj.get("reason"), str)
    origin = "stated by the stage" if stated else (table[str(obj.get("code"))][1] if str(obj.get("code")) in table else "interop table")
    return Normalised(
        stage, code, converted.abstention, converted.denial, origin, tuple(texts), tuple(sorted(set(notes) | set(converted.notes))),
    )


__all__ = [
    "FALLBACK_ACTION", "MAX_DETAIL", "STAGES", "Normalised", "ReasonRow", "action_token", "normalise_abstention", "reason_register", "reason_table",
    "unmapped_codes",
]
