"""Pattern rules: email, phone, URL, IP address, record and account numbers, postal codes, street addresses and organisation names.

The patterns use only constructs that ECMAScript also has: explicit `[0-9]` classes, ASCII word-boundary look-arounds with a fixed length, no
named groups, no inline flags (the flags are listed beside each pattern) and no atomic groups. `rules_manifest()` exports the list so that the
browser Worker can run the same patterns; a golden file pins it. Checks that a regular expression cannot express are named functions, also
listed in the manifest and described in docs/js_port_notes.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

from .hits import Hit
from .textutil import LEFT, RIGHT

UNIT_FOLLOWERS = (
    "mg", "mcg", "ug", "ml", "kg", "g", "cm", "mm", "m", "iu", "u", "unit", "units", "bpm", "ms", "hz", "mmhg", "mmol", "x", "%",
    "day", "days", "week", "weeks", "wk", "wks", "month", "months", "mo", "mos", "year", "years", "yr", "yrs", "y", "hour", "hours", "hr", "hrs", "h", "min",
)
_UNIT_AFTER = re.compile("^[ ]?(?:" + "|".join(re.escape(u) for u in UNIT_FOLLOWERS) + ")(?![A-Za-z])", re.IGNORECASE)
_TAIL_PUNCT = ".,;:!?"
US_STATES = (
    "AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY"
)
_NUM_LABEL = r"(?:[ ]?(?:number|no\.?|#))"
_ID_LABELS = (
    r"(?:MRN|medical[ ]record" + _NUM_LABEL + r"?|record" + _NUM_LABEL + r"|patient[ ](?:id|number|no\.?|#)|pt[ ](?:id|no\.?|#)|account" + _NUM_LABEL
    + r"|acct" + _NUM_LABEL + r"?|case" + _NUM_LABEL + r"|chart" + _NUM_LABEL + r"|file" + _NUM_LABEL + r"|NHS" + _NUM_LABEL + r"?|SSN|social[ ]security"
    + _NUM_LABEL + r"?|health[ ]card" + _NUM_LABEL + r"?|insurance[ ](?:id|number|no\.?|#)|policy" + _NUM_LABEL + r"|member[ ](?:id|number|no\.?|#)"
    + r"|passport" + _NUM_LABEL + r"?|driver.?s[ ]licen[sc]e" + _NUM_LABEL + r"?|NPI|visit[ ](?:id|number|no\.?|#)|study[ ](?:id|number|no\.?|#)"
    + r"|subject[ ](?:id|number|no\.?|#)|participant[ ](?:id|number|no\.?|#)|sample[ ](?:id|number|no\.?|#)|specimen[ ](?:id|number|no\.?|#)|barcode)"
)
_MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_URL_TAIL = r"""[^\s<>"'`\]\[(){}|\\^]*"""
_TLDS = "com|org|net|edu|gov|mil|int|info|biz|io|health|clinic|hospital|uk|ca|au|de|fr|nl|eu"
_ORG_SUFFIX = (
    r"(?:Hospitals?|Clinics?|Medical[ ]Cent(?:er|re)|Health[ ]Cent(?:er|re)|Health[ ]System|Healthcare|Institute|University|College|Foundation"
    r"|Laborator(?:y|ies)|Pharmacy|Hospice|Surgery)"
)
_CAP_WORD = r"(?:[A-Z][A-Za-z'\u2019-]*|St\.|Mt\.)"


@dataclass(frozen=True)
class Rule:
    """One pattern rule. `group` is the capture group that becomes the span (0 is the whole match); `check` names a post-match test."""

    id: str
    cls: str
    pattern: str
    flags: str = ""  # "" or "i"
    group: int = 0
    check: str = ""
    note: str = ""


RULES: tuple[Rule, ...] = (
    Rule("R-EMAIL", "CONTACT", LEFT + r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}" + RIGHT, note="address with a dotted domain"),
    Rule(
        "R-PHONE-US", "CONTACT",
        r"(?<![A-Za-z0-9_.+-])(?:\+?1[ .-]?)?(?:\([0-9]{3}\)[ .-]?|[0-9]{3}[ .-])[0-9]{3}[ .-][0-9]{4}(?![A-Za-z0-9_-])",
        note="ten digits in 3-3-4 groups, optional +1",
    ),
    Rule(
        "R-PHONE-7", "CONTACT", r"(?<![A-Za-z0-9_.+-])[0-9]{3}-[0-9]{4}(?![A-Za-z0-9_-]|\.[0-9])", check="not_unit_follower",
        note="seven digits as 3-4; not before a unit such as mg or years",
    ),
    Rule(
        "R-PHONE-INTL", "CONTACT", r"(?<![A-Za-z0-9_.+])\+[0-9]{1,3}(?:[ .-]?\(?[0-9]{1,4}\)?){2,5}(?![A-Za-z0-9_])", check="digits_8_15",
        note="leading plus and 8 to 15 digits",
    ),
    Rule(
        "R-PHONE-LABEL", "CONTACT",
        LEFT + r"(?:phone|tel|telephone|mobile|mob|cell|fax|call)(?:[ ]?(?:number|no\.?|#))?\.?[ ]?:?[ ]*([+(]?[0-9][0-9 ().-]{5,19}[0-9])",
        flags="i", group=1, check="digits_7_15", note="a number after a phone word",
    ),
    Rule("R-URL-SCHEME", "URL_IP", LEFT + r"(?:https?|ftp|sftp|ssh|file)://" + _URL_TAIL, flags="i", check="trim_tail", note="scheme URL"),
    Rule(
        "R-URL-WWW", "URL_IP", r"(?<![A-Za-z0-9_.@-])www\.[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*(?::[0-9]{2,5})?(?:/" + _URL_TAIL + r")?",
        flags="i", check="trim_tail", note="www host",
    ),
    Rule(
        "R-URL-BARE", "URL_IP",
        r"(?<![A-Za-z0-9_.@/-])[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.(?:" + _TLDS + r")(?::[0-9]{2,5})?(?:/"
        + _URL_TAIL + r")?(?![A-Za-z0-9_@-])",
        flags="i", check="trim_tail", note="bare domain with one of a short list of top-level domains",
    ),
    Rule(
        "R-IPV4", "URL_IP",
        r"(?<![0-9.])(?:(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])\.){3}(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])(?![0-9]|\.[0-9])", note="dotted quad",
    ),
    Rule(
        "R-IPV6", "URL_IP", r"(?<![A-Za-z0-9_:.])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?![A-Za-z0-9_:])",
        check="ipv6_valid", note="colon-hex groups with :: or 8 groups",
    ),
    Rule(
        "R-ID-LABEL", "ID",
        LEFT + _ID_LABELS + r"[ ]*[:#=]?[ ]*(?:[0-9]{2,4}(?:[ -][0-9]{2,5}){1,4}|[A-Za-z0-9][A-Za-z0-9_-]{2,})", flags="i", check="has_digit",
        note="a record-number label with its value; the span includes the label",
    ),
    Rule("R-ID-SSN", "ID", r"(?<![0-9-])[0-9]{3}-[0-9]{2}-[0-9]{4}(?![0-9-])", note="3-2-4 digit groups"),
    Rule("R-ID-LONG", "ID", r"(?<![0-9A-Za-z_.-])[0-9]{9,}(?![0-9A-Za-z_]|\.[0-9])", note="run of nine or more digits"),
    Rule(
        "R-POSTAL-LABEL", "PLACE",
        LEFT + r"(?:zip(?:[ ]?code)?|postal[ ]?code|post[ ]?code|postcode)[ ]*[:#]?[ ]*"
        r"([0-9]{5}(?:-[0-9]{4})?|[A-Za-z]{1,2}[0-9][A-Za-z0-9]?[ ]?[0-9][A-Za-z]{2}|[A-Za-z][0-9][A-Za-z][ ]?[0-9][A-Za-z][0-9])" + RIGHT,
        flags="i", group=1, note="a postal code after its label (US, UK or Canada shape)",
    ),
    Rule(
        "R-POSTAL-STATE", "PLACE", LEFT + r"(?:" + US_STATES + r")[ ,]+([0-9]{5}(?:-[0-9]{4})?)(?![0-9A-Za-z_-])",
        group=1, note="US state abbreviation then ZIP",
    ),
    Rule("R-POSTAL-UK", "PLACE", LEFT + r"[A-Z]{1,2}[0-9][A-Z0-9]?[ ]?[0-9][A-Z]{2}" + RIGHT, note="UK postcode shape"),
    Rule(
        "R-POSTAL-CA", "PLACE", LEFT + r"[ABCEGHJ-NPRSTVXY][0-9][ABCEGHJ-NPRSTV-Z][ ]?[0-9][ABCEGHJ-NPRSTV-Z][0-9]" + RIGHT, note="Canadian postal code shape",
    ),
    Rule(
        "R-ADDR-STREET", "PLACE",
        LEFT + r"[0-9]{1,6}(?:[ ]+[A-Z][A-Za-z'\u2019]*){1,3}[ ]+(?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Dr|Boulevard|Blvd|Court|Ct|Way|Place|Pl|Terrace"
        r"|Close|Crescent|Highway|Hwy|Parkway|Pkwy)" + RIGHT, note="number, capitalised words, street word",
    ),
    Rule("R-ADDR-POBOX", "PLACE", LEFT + r"P\.?[ ]?O\.?[ ]?Box[ ]+[0-9]+" + RIGHT, flags="i", note="post office box"),
    Rule("R-ORG-SUFFIX", "ORG", LEFT + r"(?:" + _CAP_WORD + r"[ ]+){1,4}" + _ORG_SUFFIX + RIGHT, note="capitalised words then an organisation noun"),
    Rule(
        "R-ORG-OF", "ORG", LEFT + r"(?:University|College|Institute|Hospital)[ ]+of[ ]+[A-Z][A-Za-z'\u2019-]*(?:[ ]+[A-Z][A-Za-z'\u2019-]*){0,3}" + RIGHT,
        note="University of X and the like",
    ),
)

RULE_MONTH = _MONTH  # shared with temporal.py so that the month names have one definition


def _has_digit(value: str, text: str, end: int) -> bool:
    return any(c.isdigit() for c in value)


def _digits_between(low: int, high: int) -> Callable[[str, str, int], bool]:
    def check(value: str, text: str, end: int) -> bool:
        count = sum(c.isdigit() for c in value)
        return low <= count <= high

    return check


def _not_unit_follower(value: str, text: str, end: int) -> bool:
    return _UNIT_AFTER.match(text[end:end + 12]) is None


def _ipv6_valid(value: str, text: str, end: int) -> bool:
    if "::" not in value and value.count(":") != 7:
        return False
    if value.count("::") > 1 or ":::" in value:
        return False
    groups = [g for g in value.split(":") if g != ""]
    return 1 <= len(groups) <= 8 and all(len(g) <= 4 for g in groups) and any(c.isalnum() for c in value)


CHECKS: dict[str, Callable[[str, str, int], bool]] = {
    "has_digit": _has_digit,
    "digits_7_15": _digits_between(7, 15),
    "digits_8_15": _digits_between(8, 15),
    "not_unit_follower": _not_unit_follower,
    "ipv6_valid": _ipv6_valid,
}
_COMPILED: dict[str, "re.Pattern[str]"] = {}


def _compiled(rule: Rule) -> "re.Pattern[str]":
    pattern = _COMPILED.get(rule.id)
    if pattern is None:
        pattern = _COMPILED[rule.id] = re.compile(rule.pattern, re.IGNORECASE if "i" in rule.flags else 0)
    return pattern


def _trim_tail(text: str, start: int, end: int) -> int:
    """End offset of a URL with trailing sentence punctuation removed."""
    while end > start and text[end - 1] in _TAIL_PUNCT:
        end -= 1
    return end


def find_rule_hits(text: str, rules: tuple[Rule, ...] = RULES) -> list[Hit]:
    """All rule hits in one text, unresolved (overlaps are settled by the caller). Offsets are Unicode code points."""
    hits: list[Hit] = []
    for rule in rules:
        for match in _compiled(rule).finditer(text):
            start, end = match.span(rule.group)
            if start < 0:
                continue
            if rule.check == "trim_tail":
                end = _trim_tail(text, start, end)
                if end <= start:
                    continue
            elif rule.check and not CHECKS[rule.check](text[start:end], text, end):
                continue
            hits.append(Hit(start, end, rule.cls, "rule", "replace", rule.id))
    return hits


def rules_manifest() -> dict[str, Any]:
    """The rule list as data, for the port and for the golden file. Pattern strings are exactly those the Python detector compiles."""
    return {
        "format": "genoarch-privacy-rules/1",
        "regex_subset": "ECMAScript-compatible: explicit [0-9] classes, fixed-length look-behind, no named groups, flags listed per rule",
        "rules": [
            {"id": r.id, "cls": r.cls, "pattern": r.pattern, "flags": r.flags, "group": r.group, "check": r.check, "note": r.note} for r in RULES
        ],
        "checks": sorted(CHECKS) + ["trim_tail"],
        "unit_followers": list(UNIT_FOLLOWERS),
    }


def rule_by_id(rule_id: str) -> Optional[Rule]:
    return next((r for r in RULES if r.id == rule_id), None)
