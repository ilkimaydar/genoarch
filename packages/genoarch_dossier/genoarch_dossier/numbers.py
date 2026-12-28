"""Numbers guard: every number written in prose must be a numeric field of the input.

A number in prose is a numeral (with optional sign, thousands commas, decimals, exponent or percent sign) or a number word from two upward.
Identifier-like tokens (GRCh38, HP:0001250, c.100G>A, 1-1000100-G-A, v2026-09-01, hashes) are not numbers. A full ISO date must be one of the
dates the input itself holds. Values compare by decimal value, so 0.17 and 0.170 are the same number. A percentage is a number as written:
80% needs an 80 in the input, not 0.8. Counts and ratios derived by this package are never written in prose.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Optional

from . import constants as C
from .canonical import decimal_of
from .errors import NumbersFailure
from .model import DATE_RE, Dossier, date_strings, iter_text, numeric_leaves

WORD_NUMBERS = {
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "hundred": 100,
    "thousand": 1000,
    "million": 1000000,
}
_STRIP = "()[]{}<>\"'.,;:!?*"
_NUMBER = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?%?")
_RANGE = re.compile(r"(\d+(?:\.\d+)?)[-\u2013\u2014](\d+(?:\.\d+)?)")
_DIGITS = re.compile(r"\d+(?:\.\d+)?")
_HASH = re.compile(r"(?:sha256:)?[0-9a-f]{16,}")
_VERSIONED = re.compile(r"(?:v|rs|c\.|p\.|g\.|n\.|m\.)\d.*")


@dataclass(frozen=True)
class NumberToken:
    """One number found in a text: its written form, its kind ("number", "date" or "word") and its value."""

    written: str
    kind: str
    value: Optional[Decimal]


def _is_identifier(token: str) -> bool:
    return bool(re.search(r"[A-Z:_/@#>=]", token)) or bool(_VERSIONED.fullmatch(token)) or bool(_HASH.fullmatch(token))


def tokens_in(text: str) -> list[NumberToken]:
    """Return the numbers a prose text writes, in order. Identifier-like tokens are skipped."""
    found: list[NumberToken] = []
    for word in text.split():
        core = word.strip(_STRIP)
        if not core:
            continue
        if not any(ch.isdigit() for ch in core):
            if core.lower() in WORD_NUMBERS:
                found.append(NumberToken(core, "word", Decimal(WORD_NUMBERS[core.lower()])))
            continue
        if DATE_RE.fullmatch(core):
            found.append(NumberToken(core, "date", None))
        elif _NUMBER.fullmatch(core):
            found.append(NumberToken(core, "number", _decimal(core)))
        elif (ranged := _RANGE.fullmatch(core)) is not None:
            found.extend(NumberToken(part, "number", _decimal(part)) for part in ranged.groups())
        elif not _is_identifier(core):
            found.extend(NumberToken(part, "number", _decimal(part)) for part in _DIGITS.findall(core))
    return found


def _decimal(written: str) -> Decimal:
    try:
        return Decimal(written.replace(",", "").rstrip("%").lstrip("+")).normalize()
    except InvalidOperation:  # pragma: no cover - the patterns above only pass well-formed numerals
        raise ValueError(f"not a number: {written}") from None


def allowed_numbers(raw_input: Any) -> frozenset[Decimal]:
    """The numeric fields of the input (int and float leaves, booleans excluded), as normalised decimals."""
    return frozenset(decimal_of(value) for value in numeric_leaves(raw_input))


def allowed_dates(raw_input: Any) -> frozenset[str]:
    """The ISO dates that appear as strings in the input."""
    return frozenset(date_strings(raw_input))


@dataclass(frozen=True)
class NumberViolation:
    """A number in prose that no field of the input backs."""

    pointer: str
    written: str
    kind: str


def find_unbacked(text: str, numbers: Iterable[Decimal], dates: Iterable[str]) -> list[NumberToken]:
    """Return the number tokens of a text that the given numeric fields and dates do not back."""
    numbers, dates = frozenset(numbers), frozenset(dates)
    out = []
    for token in tokens_in(text):
        backed = token.written in dates if token.kind == "date" else token.value in numbers
        if not backed:
            out.append(token)
    return out


def check_dossier(dossier: Dossier, raw_input: Any) -> list[NumberViolation]:
    """Return every unbacked number in the prose fields of a dossier, checked against the numeric fields and dates of the parsed input."""
    numbers, dates = allowed_numbers(raw_input), allowed_dates(raw_input)
    out = []
    for item in iter_text(dossier):
        if item.kind != "prose" or item.text in C.EXEMPT_TEXTS:
            continue
        out.extend(NumberViolation(item.pointer, token.written, token.kind) for token in find_unbacked(item.text, numbers, dates))
    return out


def enforce(dossier: Dossier, raw_input: Any) -> None:
    """Raise NumbersFailure for the first unbacked number; the message names the place and the number as written."""
    violations = check_dossier(dossier, raw_input)
    if violations:
        first = violations[0]
        what = "date" if first.kind == "date" else "number"
        raise NumbersFailure("N01", first.pointer, f"the {what} '{first.written}' in prose is not a field of the input; put it in a numeric field or remove it")
