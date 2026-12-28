"""Golden-case comparison (SL10 section 4.1): canonical-JSON hash first, then per-field rules; and the explicit update record.

Rules of the three field comparisons (every one also stated in the README):

* `exact`: the canonical JSON of the actual value equals that of the expected value (so 1 and 1.0 are equal, `true` and 1 are not).
* `abs_tol`: both are finite numbers (a bool is not a number) and `abs(actual - expected) <= abs_tol`, computed in binary floating point with no
  epsilon: the boundary is inclusive but a value that is one ulp over fails. A number too large to compare fails instead of raising.
* `rank_set`: the actual value is a list whose items are the same set as the expected items, in any order; a repeated item or a missing item fails.
A path that is absent in the actual output fails every rule. An output that cannot be hashed (NaN, a set) is a changed case.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_schema.canonical import canonical_json, sha256_hex

from . import rules
from .engine import Measurement
from .models import FieldRule, GoldenCase, GoldenDiff, GoldenManifest
from .paths import get_path


@dataclass(frozen=True)
class FieldResult:
    """The outcome of one field rule."""

    path: str
    rule: str
    ok: bool
    reason: str = ""


@dataclass(frozen=True)
class CaseResult:
    """The outcome of one golden case. `identical` is true when the hash matches or every field rule passes."""

    case_id: str
    identical: bool
    hash_match: Optional[bool]
    fields: tuple[FieldResult, ...] = ()
    actual_hash: str = ""
    note: str = ""

    @property
    def within_tolerance_only(self) -> bool:
        """True when the bytes differ from the stored hash but every field rule passes."""
        return self.identical and self.hash_match is False


def _bare(hash_ref: str) -> str:
    return hash_ref[7:] if hash_ref.startswith("sha256:") else hash_ref


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _canon(value: Any) -> Optional[str]:
    try:
        return canonical_json(value)
    except (ValueError, TypeError, RecursionError):
        return None


def values_match(kind: str, expected: Any, abs_tol: Optional[float], actual: Any) -> tuple[bool, str]:
    """Apply one comparison kind (`exact`, `abs_tol`, `rank_set`) to an expected and an actual value. Returns (ok, reason); the reason is empty when ok."""
    if kind == "exact":
        left, right = _canon(actual), _canon(expected)
        ok = left is not None and left == right
        return ok, "" if ok else "value differs"
    if kind == "abs_tol":
        try:
            if not _is_number(actual) or not (isinstance(actual, int) or math.isfinite(actual)):
                return False, "actual is not a finite number"
            if not _is_number(expected) or abs_tol is None:
                return False, "the rule needs a number and an abs_tol"
            ok = abs(actual - expected) <= abs_tol
        except OverflowError:
            return False, "numbers too large to compare"
        return bool(ok), "" if ok else "outside the tolerance"
    if kind == "rank_set":
        if not isinstance(actual, list) or not isinstance(expected, list):
            return False, "actual is not a list"
        items, wanted = [_canon(item) for item in actual], [_canon(item) for item in expected]
        ok = None not in items and len(set(items)) == len(items) and set(items) == set(wanted)
        return ok, "" if ok else "the set of items differs"
    return False, "unknown rule"


def check_field(rule: FieldRule, actual: Any) -> FieldResult:
    """Apply one field rule to the actual output."""
    found, value = get_path(actual, rule.path)
    if not found:
        return FieldResult(rule.path, rule.rule, False, "path absent in the actual output")
    ok, reason = values_match(rule.rule, rule.value, rule.abs_tol, value)
    return FieldResult(rule.path, rule.rule, ok, reason)


def compare_case(case: GoldenCase, actual: Any) -> CaseResult:
    """Compare an actual output with a golden case: hash first, then the per-field rules (SL10 section 4.1)."""
    try:
        actual_hash = sha256_hex(actual)
    except (ValueError, TypeError, RecursionError):
        actual_hash = ""
    expected_hash = case.expected.output_hash
    hash_match: Optional[bool] = None if expected_hash is None else (actual_hash != "" and _bare(expected_hash) == actual_hash)
    if hash_match:
        return CaseResult(case.case_id, True, True, (), actual_hash)
    if not case.expected.fields:
        note = "the output cannot be hashed" if actual_hash == "" else "hash differs and the case has no field rules"
        return CaseResult(case.case_id, False, hash_match, (), actual_hash, note)
    results = tuple(check_field(rule, actual) for rule in case.expected.fields)
    return CaseResult(case.case_id, all(r.ok for r in results), hash_match, results, actual_hash)


def compare_manifest(manifest: GoldenManifest, actuals: Mapping[str, Any]) -> list[CaseResult]:
    """Compare every case of a manifest with the actual outputs by case id. A case with no actual output is changed."""
    out: list[CaseResult] = []
    for case in manifest.cases:
        if case.case_id not in actuals:
            out.append(CaseResult(case.case_id, False, None, (), "", "no actual output for this case"))
        else:
            out.append(compare_case(case, actuals[case.case_id]))
    return out


def golden_diff(results: Sequence[CaseResult], attributions: Optional[Mapping[str, str]] = None) -> GoldenDiff:
    """Count identical, attributed and unattributed cases. A changed case counts as attributed only when `attributions` gives it a cause other than
    "unattributable"."""
    identical = changed_attributed = changed_unattributed = 0
    for result in results:
        if result.identical:
            identical += 1
        elif (attributions or {}).get(result.case_id, "unattributable") != "unattributable":
            changed_attributed += 1
        else:
            changed_unattributed += 1
    return GoldenDiff(identical=identical, changed_attributed=changed_attributed, changed_unattributed=changed_unattributed)


def golden_measurement(diff: GoldenDiff, suite_ran: bool, changes_approved: bool, pins: Optional[Mapping[str, str]] = None) -> Measurement:
    """The `SL10-GOLDEN` measurement: not run, unattributed changes (FAIL, so HOLD), changed snapshots no second approver has signed (NOT_RUN,
    SNAPSHOT_UNAPPROVED), or green."""
    pins_out = dict(pins) if pins is not None else None
    if not suite_ran:
        return Measurement(criterion_id="SL10-GOLDEN", status="NOT_RUN", reason_code="NOT_RUN", note="the golden suite did not run", pins=pins_out)
    if diff.changed_unattributed:
        return Measurement(criterion_id="SL10-GOLDEN", status="FAIL", measured=f"{diff.changed_unattributed} unattributed change(s)", pins=pins_out)
    if diff.changed_attributed and not changes_approved:
        return Measurement(criterion_id="SL10-GOLDEN", status="NOT_RUN", reason_code="SNAPSHOT_UNAPPROVED",
                           note=f"{diff.changed_attributed} attributed change(s) wait for a second approver", pins=pins_out)
    return Measurement(criterion_id="SL10-GOLDEN", status="PASS", pins=pins_out,
                       measured=f"identical {diff.identical}, attributed {diff.changed_attributed} (approved), unattributed 0")


def update_refusals(old_hash: str, new_hash: str, approvers: Sequence[str], reason: str, update_commit: str, code_commit: str,
                    min_approvers: int = 1, unchanged: Optional[bool] = None) -> list[str]:
    """Why an update of an expected value must be refused (D-SL10-3): an empty approver or reason, too few distinct approvers, an unchanged value, or the
    update made in the commit under test. Empty means the update may be recorded. `min_approvers` is the owner's decision, not a constant of the spec.
    `unchanged` overrides the comparison of the two hashes (used when only field rules change)."""
    problems: list[str] = []
    named = {a.strip() for a in approvers if a and a.strip()}
    if len(named) < max(1, min_approvers):
        problems.append(f"needs {max(1, min_approvers)} distinct named approver(s)")
    if not reason or not reason.strip():
        problems.append("needs a reason")
    if (_bare(old_hash) == _bare(new_hash)) if unchanged is None else unchanged:
        problems.append("the expected value is unchanged")
    if not update_commit or not code_commit or update_commit == code_commit:
        problems.append("the update must be a commit apart from the code under test")
    return problems


def apply_update(case: GoldenCase, new_hash: Optional[str], new_fields: Optional[Sequence[FieldRule]], approvers: Sequence[str], reason: str,
                 approved_on: str, update_commit: str, code_commit: str, min_approvers: int = 1) -> GoldenCase:
    """A copy of `case` with new expected values, after the refusals above are clear. The old case is not changed (models are frozen)."""
    old_hash = case.expected.output_hash or ""
    hash_same = new_hash is None or _bare(new_hash) == _bare(old_hash)
    fields_same = new_fields is None or list(new_fields) == list(case.expected.fields)
    problems = update_refusals(old_hash, new_hash or old_hash, approvers, reason, update_commit, code_commit, min_approvers,
                               unchanged=hash_same and fields_same)
    if new_hash is None and new_fields is None:
        problems.append("nothing to update")
    if problems:
        raise ValueError("update refused: " + "; ".join(problems))
    expected = case.expected.model_copy(update={"output_hash": new_hash if new_hash is not None else case.expected.output_hash,
                                                "fields": list(new_fields) if new_fields is not None else case.expected.fields})
    return GoldenCase.model_validate({**case.model_dump(by_alias=True, mode="json"), "expected": expected.model_dump(mode="json"),
                                      "approved_by": sorted({a.strip() for a in approvers}), "approved_on": approved_on})


__all__ = ["CaseResult", "FieldResult", "apply_update", "check_field", "compare_case", "compare_manifest", "golden_diff", "golden_measurement", "rules",
           "update_refusals", "values_match"]
