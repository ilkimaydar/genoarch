"""Redaction: typed, case-consistent placeholders, day offsets, age bands.

A placeholder is `[CLASS_n]`; the same normalised surface gets the same number in every text of one request, numbered in order of first
appearance. A date becomes `[DATE_n: day k]` (k counted from day 0) or `[DATE_n: 2026]` under the year-only option and for an export payload; a date
with no year becomes `[DATE_n: no year]`. An age becomes its band (`5-9 y`). An UNRESOLVED span becomes `[UNRESOLVED_n]` so that the redacted text
never carries it, and the span is still reported for review. Kept spans (relatives, eponyms, genes) stay as written.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Optional

from .constants import DATE_POLICY, DATE_POLICY_YEAR_ONLY
from .hits import Hit
from .temporal import band_text

PLACEHOLDER_CLASSES = ("NAME", "CONTACT", "ID", "DATE", "PLACE", "ORG", "URL_IP", "UNRESOLVED")


@dataclass(frozen=True)
class RedactionOptions:
    """`day0` is the user-set origin of day offsets (None: the first parsed full date in the request). `year_only` selects D-SF3-4 option (a)."""

    day0: Optional[dt.date] = None
    year_only: bool = DATE_POLICY == DATE_POLICY_YEAR_ONLY


@dataclass(frozen=True)
class FinalSpan:
    """A resolved hit as it appears in the report, with its placeholder text."""

    text_id: str
    start: int
    end: int
    cls: str
    detector: str
    action: str
    replacement: Optional[str]  # None for a kept span


def first_full_date(hits_by_text: list[tuple[str, list[Hit]]]) -> Optional[dt.date]:
    """Day 0 when the user set none: the first parsed full date in text order, then offset order."""
    for _text_id, hits in hits_by_text:
        for hit in hits:
            if hit.cls == "DATE" and hit.value is not None and hit.value[0] == "date":
                return hit.value[1]
    return None


def _norm(surface: str) -> str:
    s = " ".join(surface.lower().split())
    return s[:-2] if s.endswith(("'s", "\u2019s")) and len(s) > 3 else s


def _key(hit: Hit, surface: str) -> str:
    if hit.cls == "CONTACT":
        digits = "".join(c for c in surface if c.isdigit())
        return surface.lower() if "@" in surface else digits or surface.lower()
    if hit.cls == "ID":
        return "".join(c for c in surface.lower() if c.isalnum())
    return _norm(surface)


def redact(
    texts: list[tuple[str, str]], hits_by_text: dict[str, list[Hit]], options: RedactionOptions,
) -> tuple[list[tuple[str, str]], list[FinalSpan]]:
    """Redacted texts (id, text) and the final spans, in request order. `texts` are the original (id, text) pairs."""
    day0 = options.day0 if options.day0 is not None else first_full_date([(tid, hits_by_text.get(tid, [])) for tid, _ in texts])
    numbers: dict[str, dict[str, int]] = {cls: {} for cls in PLACEHOLDER_CLASSES}
    out_texts: list[tuple[str, str]] = []
    spans: list[FinalSpan] = []
    for text_id, text in texts:
        pieces: list[str] = []
        cursor = 0
        for hit in hits_by_text.get(text_id, []):
            surface = text[hit.start:hit.end]
            if hit.action == "keep":
                spans.append(FinalSpan(text_id, hit.start, hit.end, hit.cls, hit.detector, "keep", None))
                continue
            if hit.cls == "AGE" and hit.value is not None and hit.value[0] == "age":
                replacement, action = band_text(hit.value[1]), "band"
            else:
                cls = "UNRESOLVED" if hit.action == "review" else hit.cls
                key = _key(hit, surface) if hit.cls != "DATE" else repr(hit.value)
                table = numbers[cls]
                number = table.setdefault(key, len(table) + 1)
                action = hit.action
                suffix = ""
                if hit.cls == "DATE":
                    suffix = _date_suffix(hit, day0, options.year_only)
                    action = "offset" if suffix.startswith(": day ") else "replace"
                replacement = f"[{cls}_{number}{suffix}]"
            pieces.append(text[cursor:hit.start])
            pieces.append(replacement)
            cursor = hit.end
            spans.append(FinalSpan(text_id, hit.start, hit.end, hit.cls, hit.detector, action, replacement))
        pieces.append(text[cursor:])
        out_texts.append((text_id, "".join(pieces)))
    spans.sort(key=lambda s: (_order(texts, s.text_id), s.start))
    return out_texts, spans


def _order(texts: list[tuple[str, str]], text_id: str) -> int:
    return next(i for i, (tid, _) in enumerate(texts) if tid == text_id)


def _date_suffix(hit: Hit, day0: Optional[dt.date], year_only: bool) -> str:
    kind, value = hit.value if hit.value is not None else ("none", None)
    if kind == "date":
        if year_only or day0 is None:
            return f": {value.year}"
        return f": day {(value - day0).days}"
    if kind == "year":
        return f": {value}"
    return ": no year"


def placeholders_in(text: str) -> list[str]:
    """The placeholders present in a text, in order."""
    return re.findall(r"\[(?:NAME|CONTACT|ID|DATE|PLACE|ORG|URL_IP|UNRESOLVED)_[0-9]{1,4}(?::[ ][^\]\n]{1,24})?\]", text)
