"""Release-note generator skeleton: the "Numbers that moved" section (SL10 section 4.2).

From two golden manifests and a register of the numbers already quoted, one plain sentence per moved number: old value, new value, as-of label, cause, and
whether the old number may still be quoted. The text is byte-stable: entries are sorted, no clock is read, values are rendered by one rule.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_schema.canonical import canonical_float, canonical_json
from pydantic import Field

from ._base import Ident, ShortText, StrictModel, Text
from .constants import CAUSES
from .engine import Measurement
from .golden import values_match
from .models import FieldPath, FieldRule, GoldenCase, GoldenManifest


class RegisterEntry(StrictModel):
    """One number already quoted somewhere: what it is, which golden case and field it is read from, where it is quoted, and its as-of label."""

    number_id: Ident
    description: ShortText
    case_id: Ident
    path: FieldPath
    quoted_in: list[ShortText] = Field(min_length=1, max_length=20)
    as_of_label: ShortText


class NumbersRegister(StrictModel):
    """The register of quoted numbers (seeded from Genoarch `docs/evaluation/summary.json` in the real gate; here synthetic)."""

    label: Text
    entries: list[RegisterEntry] = Field(min_length=1, max_length=2000)


@dataclass(frozen=True)
class MovedNumber:
    """A register number whose expected value differs between the two manifests."""

    number_id: str
    description: str
    old: Any
    new: Any
    as_of_label: str
    cause: str
    may_quote_old: str  # "yes (same under the rule)", "only with its as-of label" or "no"
    rule: str


def render_value(value: Any) -> str:
    """One rendering rule for values in sentences: text as is, numbers in canonical form, lists joined by commas, anything else canonical JSON."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool) or value is None:
        return canonical_json(value)
    if isinstance(value, float):
        return canonical_float(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return ", ".join(render_value(v) for v in value)
    return canonical_json(value)


def _expected(case: Optional[GoldenCase], path: str) -> tuple[bool, Any, Optional[FieldRule]]:
    if case is None:
        return False, None, None
    for rule in case.expected.fields:
        if rule.path == path:
            return True, rule.value, rule
    return False, None, None


def moved_numbers(old: GoldenManifest, new: GoldenManifest, register: NumbersRegister, causes: Optional[Mapping[str, str]] = None) -> list[MovedNumber]:
    """Register numbers whose expected value changed between the manifests, sorted by description then id. A number missing from either manifest is skipped
    (see `register_gaps`). `causes` maps a case id to one of SL10's causes; anything not given is unattributable."""
    old_cases = {c.case_id: c for c in old.cases}
    new_cases = {c.case_id: c for c in new.cases}
    moved: list[MovedNumber] = []
    for entry in register.entries:
        found_old, old_value, _ = _expected(old_cases.get(entry.case_id), entry.path)
        found_new, new_value, rule = _expected(new_cases.get(entry.case_id), entry.path)
        if not (found_old and found_new) or rule is None:
            continue
        if canonical_json(old_value) == canonical_json(new_value):
            continue
        cause = (causes or {}).get(entry.case_id, "unattributable")
        if cause not in CAUSES:
            raise ValueError("a cause is one of: " + ", ".join(CAUSES))
        same_under_rule = values_match(rule.rule, old_value, rule.abs_tol, new_value)[0]
        if same_under_rule:
            may = "yes (same under the rule)"
        elif cause == "data pin":
            may = "only with its as-of label"
        else:
            may = "no"
        moved.append(MovedNumber(entry.number_id, entry.description, old_value, new_value, entry.as_of_label, cause, may, rule.rule))
    return sorted(moved, key=lambda m: (m.description, m.number_id))


def register_gaps(old: GoldenManifest, new: GoldenManifest, register: NumbersRegister) -> list[str]:
    """Register ids that cannot be compared because the case or field is missing from one manifest, sorted."""
    old_cases = {c.case_id: c for c in old.cases}
    new_cases = {c.case_id: c for c in new.cases}
    return sorted(e.number_id for e in register.entries
                  if not (_expected(old_cases.get(e.case_id), e.path)[0] and _expected(new_cases.get(e.case_id), e.path)[0]))


def sentence(m: MovedNumber) -> str:
    """The one sentence for a moved number."""
    if m.may_quote_old.startswith("yes"):
        quote = f"the old number may still be quoted because it is the same under rule {m.rule}"
    elif m.may_quote_old.startswith("only"):
        quote = f"the old number may be quoted only with its as-of label ({m.as_of_label})"
    else:
        quote = "the old number may not be quoted"
    return f"{m.description} moved from {render_value(m.old)} to {render_value(m.new)} (as-of label: {m.as_of_label}; cause: {m.cause}); {quote}."


def render_numbers_moved(old: GoldenManifest, new: GoldenManifest, register: NumbersRegister, causes: Optional[Mapping[str, str]] = None) -> str:
    """The "Numbers that moved" section as Markdown, one bullet per moved number, with a trailing newline."""
    moved = moved_numbers(old, new, register, causes)
    lines = ["## Numbers that moved", ""]
    lines += [f"- {sentence(m)}" for m in moved] if moved else ["- None."]
    return "\n".join(lines) + "\n"


def notes_measurement(section: Optional[str], pins: Optional[Mapping[str, str]] = None) -> Measurement:
    """The `SL10-NOTES` measurement from a rendered section: NOT_RUN when none was generated, else PASS with the sentence count."""
    pins_out = dict(pins) if pins is not None else None
    if section is None:
        return Measurement(criterion_id="SL10-NOTES", status="NOT_RUN", reason_code="NOT_RUN", note="no release notes were generated", pins=pins_out)
    count = sum(1 for line in section.splitlines() if line.startswith("- ") and line != "- None.")
    return Measurement(criterion_id="SL10-NOTES", status="PASS", measured=f"{count} moved number(s) written", pins=pins_out)


__all__ = ["MovedNumber", "NumbersRegister", "RegisterEntry", "moved_numbers", "notes_measurement", "register_gaps", "render_numbers_moved", "render_value",
           "sentence"]
