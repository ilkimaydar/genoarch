"""Dates and ages: the written forms that are detected, how they are parsed, and how an age becomes a band.

Dates (SF3 section 4.1) become a day offset from day 0 or, under the year-only option, a year. Ages become five-year bands, with one band for 90
and above (HHS Safe Harbor aggregates ages over 89; the five-year width is the specification's example). A date that does not parse (a month
13, a 30 February) is reported as UNRESOLVED instead of being guessed. Patterns follow the same ECMAScript-compatible subset as rules.py.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Any, Optional

from .constants import AGE_BAND_WIDTH, AGE_TOP_FROM
from .hits import Hit
from .rules import CHECKS, RULE_MONTH

TWO_DIGIT_YEAR_PIVOT = 30  # a two-digit year 00 to 30 is read as 2000 to 2030, 31 to 99 as 1931 to 1999 (a guess; stated in the README)
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_B = r"(?<![A-Za-z0-9_])"
_E = r"(?![A-Za-z0-9_])"
_ORD = r"(?:st|nd|rd|th)?"


@dataclass(frozen=True)
class TemporalRule:
    id: str
    kind: str
    pattern: str
    flags: str = ""
    group: int = 0
    check: str = ""
    note: str = ""


_NUM_L = r"(?<![0-9/.-])"  # left guard of a numeric date
_AGE_L = r"(?<![0-9A-Za-z_.+/-])"  # left guard of an age: not inside a band (5-9), a decimal, a path or a word
_OLD = r"[ -]?(?:old|of[ ]age)"
_DAY_YEAR = r"(?![0-9])"
_AGE_UNITS = r"y|yo|yrs?|years?|months?|mos?|weeks?|wks?|days?|%|mg|ml|kg|cm|mm"

DATE_RULES: tuple[TemporalRule, ...] = (
    TemporalRule(
        "T-DATE-ISO", "iso",
        r"(?<![0-9-])([0-9]{4})-([0-9]{2})-([0-9]{2})(?:[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?(?:Z|[+-][0-9]{2}:?[0-9]{2})?)?(?![0-9])",
        note="YYYY-MM-DD with an optional time, which is dropped with the date",
    ),
    TemporalRule(
        "T-DATE-DMY4", "dmy4", _NUM_L + r"([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{4})" + _DAY_YEAR,
        note="d/m/yyyy or m/d/yyyy; both orders possible gives year only",
    ),
    TemporalRule(
        "T-DATE-DMY2", "dmy2", _NUM_L + r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{2})(?![0-9/])", note="d/m/yy or m/d/yy; the century is a guess (pivot 30)",
    ),
    TemporalRule(
        "T-DATE-MDY", "month_d_y", _B + "(" + RULE_MONTH + r")\.?[ ]+([0-9]{1,2})" + _ORD + r",?[ ]+([0-9]{4})" + _DAY_YEAR, note="March 14, 2026",
    ),
    TemporalRule(
        "T-DATE-DMONY", "d_month_y", _B + r"([0-9]{1,2})" + _ORD + r"[ ]+(?:of[ ]+)?(" + RULE_MONTH + r")\.?,?[ ]+([0-9]{4})" + _DAY_YEAR,
        note="14 March 2026",
    ),
    TemporalRule("T-DATE-MONY", "month_y", _B + "(" + RULE_MONTH + r")\.?,?[ ]+([0-9]{4})" + _DAY_YEAR, note="March 2026: year only"),
    TemporalRule(
        "T-DATE-MD", "month_d", _B + "(" + RULE_MONTH + r")\.?[ ]+([0-9]{1,2})" + _ORD + r"(?![0-9A-Za-z_])", check="not_unit_follower",
        note="March 14 with no year",
    ),
    TemporalRule(
        "T-DATE-DMON", "d_month", _B + r"([0-9]{1,2})" + _ORD + r"[ ]+(?:of[ ]+)?(" + RULE_MONTH + r")" + _E, check="not_unit_follower",
        note="14 March with no year",
    ),
)

AGE_RULES: tuple[TemporalRule, ...] = (
    TemporalRule("T-AGE-Y", "years", _AGE_L + r"([0-9]{1,3})[ ]?-?[ ]?(?:y\.o\.|yo|y)(?![A-Za-z0-9_])", note="7 y, 7y, 7 yo"),
    TemporalRule(
        "T-AGE-YEARS-OLD", "years", _AGE_L + r"([0-9]{1,3})[ ]?-?[ ]?(?:years?|yrs?\.?)" + _OLD + _E, flags="i", note="7 years old, 7-year-old",
    ),
    TemporalRule(
        "T-AGE-MONTHS-OLD", "months", _AGE_L + r"([0-9]{1,4})[ ]?-?[ ]?(?:months?|mos?\.?)" + _OLD + _E, flags="i", note="18 months old",
    ),
    TemporalRule(
        "T-AGE-DAYS-OLD", "days", _AGE_L + r"([0-9]{1,4})[ ]?-?[ ]?(?:weeks?|wks?\.?|days?)" + _OLD + _E, flags="i", note="3 weeks old, 5 days old",
    ),
    TemporalRule(
        "T-AGE-CONTEXT", "context",
        _B + r"(?:aged?[ ]*:?[ ]*|(?:at|by|until|around|about|approximately)[ ]+)(?:about[ ]+|around[ ]+|approximately[ ]+)?"
        + r"([0-9]{1,3}[ ]?(?:years?|yrs?|months?|mos?))" + _E,
        flags="i", group=1, note="at 3 years, aged 12 months: the span is the number and unit",
    ),
    TemporalRule(
        "T-AGE-BARE", "bare", _B + r"aged?[ ]*:?[ ]*(?:of[ ]+)?([0-9]{1,3})(?![0-9]|\.[0-9]|-[0-9]|\+|[ ]?(?:" + _AGE_UNITS + r"))",
        flags="i", group=1, note="age 7, aged: 7 (years assumed); the span is the number",
    ),
)
_COMPILED: dict[str, "re.Pattern[str]"] = {}


def _compile(rule: TemporalRule) -> "re.Pattern[str]":
    pattern = _COMPILED.get(rule.id)
    if pattern is None:
        pattern = _COMPILED[rule.id] = re.compile(rule.pattern, re.IGNORECASE if "i" in rule.flags else 0)
    return pattern


def month_number(name: str) -> int:
    return MONTHS[name.lower()[:3]]


def _two_digit_year(yy: int) -> int:
    return 2000 + yy if yy <= TWO_DIGIT_YEAR_PIVOT else 1900 + yy


def _numeric(a: int, b: int, year: int) -> tuple[str, Any]:
    """Day/month order for a numeric date: ('date', date), ('year', year) when both orders are possible and differ, or ('invalid', None)."""
    options: list[dt.date] = []
    for month, day in ((b, a), (a, b)):  # a/b read as d/m, then as m/d
        try:
            options.append(dt.date(year, month, day))
        except ValueError:
            continue
    if not options:
        return ("invalid", None)
    if len(options) == 1 or options[0] == options[1]:
        return ("date", options[0])
    return ("year", year)


def _parse(rule: TemporalRule, match: "re.Match[str]") -> tuple[str, Any]:
    g = match.groups()
    kind = rule.kind
    try:
        if kind == "iso":
            return ("date", dt.date(int(g[0]), int(g[1]), int(g[2])))
        if kind == "dmy4":
            return _numeric(int(g[0]), int(g[1]), int(g[2]))
        if kind == "dmy2":
            return _numeric(int(g[0]), int(g[1]), _two_digit_year(int(g[2])))
        if kind == "month_d_y":
            return ("date", dt.date(int(g[2]), month_number(g[0]), int(g[1])))
        if kind == "d_month_y":
            return ("date", dt.date(int(g[2]), month_number(g[1]), int(g[0])))
        if kind == "month_y":
            return ("year", int(g[1]))
        if kind == "month_d":
            dt.date(2000, month_number(g[0]), int(g[1]))  # validates the day against the month (leap day allowed)
            return ("none", None)
        if kind == "d_month":
            dt.date(2000, month_number(g[1]), int(g[0]))
            return ("none", None)
    except (ValueError, KeyError):
        return ("invalid", None)
    return ("invalid", None)


def find_dates(text: str) -> list[Hit]:
    """Date hits. A parsed full date has action `offset`, a year-only or no-year date `replace`, an unparseable one is UNRESOLVED with action `review`."""
    hits: list[Hit] = []
    for rule in DATE_RULES:
        for match in _compile(rule).finditer(text):
            start, end = match.span(rule.group)
            if rule.check and not CHECKS[rule.check](text[start:end], text, end):
                continue
            kind, value = _parse(rule, match)
            if kind == "invalid":
                hits.append(Hit(start, end, "UNRESOLVED", "rule", "review", rule.id + "-invalid"))
            elif kind == "date":
                hits.append(Hit(start, end, "DATE", "rule", "offset", rule.id, ("date", value)))
            else:
                hits.append(Hit(start, end, "DATE", "rule", "replace", rule.id, (kind, value)))
    return hits


def band_text(years: int) -> str:
    """`5-9 y` for 7; `90+ y` for 90 and above."""
    if years >= AGE_TOP_FROM:
        return f"{AGE_TOP_FROM}+ y"
    low = (years // AGE_BAND_WIDTH) * AGE_BAND_WIDTH
    return f"{low}-{low + AGE_BAND_WIDTH - 1} y"


def _years_of(rule: TemporalRule, match: "re.Match[str]") -> Optional[int]:
    captured = match.group(rule.group) if rule.group else match.group(1)
    number = int(re.match(r"[0-9]+", captured).group(0))  # type: ignore[union-attr]
    kind = rule.kind
    if kind in ("years", "bare"):
        years = number
    elif kind == "months":
        years = number // 12
    elif kind == "days":
        years = 0
    else:  # context: the captured text carries its own unit
        years = number // 12 if re.search(r"mo", captured, re.IGNORECASE) else number
    return years if 0 <= years <= 125 else None


def find_ages(text: str) -> list[Hit]:
    """Age hits with action `band`; the hit value is the age in whole years."""
    hits: list[Hit] = []
    for rule in AGE_RULES:
        for match in _compile(rule).finditer(text):
            years = _years_of(rule, match)
            if years is None:
                continue
            start, end = match.span(rule.group)
            hits.append(Hit(start, end, "AGE", "rule", "band", rule.id, ("age", years)))
    return hits


def temporal_manifest() -> dict[str, Any]:
    def row(r: TemporalRule) -> dict[str, Any]:
        return {"id": r.id, "kind": r.kind, "pattern": r.pattern, "flags": r.flags, "group": r.group, "check": r.check, "note": r.note}

    return {
        "format": "genoarch-privacy-temporal/1",
        "date_rules": [row(r) for r in DATE_RULES],
        "age_rules": [row(r) for r in AGE_RULES],
        "months": MONTHS,
        "two_digit_year_pivot": TWO_DIGIT_YEAR_PIVOT,
        "age_band_width": AGE_BAND_WIDTH,
        "age_top_from": AGE_TOP_FROM,
    }
