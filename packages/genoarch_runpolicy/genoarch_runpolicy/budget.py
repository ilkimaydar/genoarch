"""F6a, the budget binding registry and the alpha floor (SX1 section 4, task SX1-13).

A budget binds only where a stage has a calibrated gate: `none` (the page says "budget not applicable"), `conformal` (an error budget alpha is allowed
when alpha is at least 1/(n+1) for n past solved calibration cases in the group, SX1 section 4 citing UDL-01663) or `ltt_grid` (only the listed values).
Presets only (OD-142 option a): 0.05, 0.10, 0.20 or the stage default; any other value is refused unless the owner enables free alpha (option b).

The test is exact: alpha and 1/(n+1) are compared as fractions, never as floats. The floor text prints 1/(n+1) to three decimals, rounded to the nearest
(0.077 at n=12 and 0.024 at n=40, the figures of SX1 section 8). At n=40 the printed 0.024 is below the exact floor 0.02439, so a budget of exactly 0.024
would still be refused; the structured result carries the exact fraction (`floor_exact`) for that reason. Rounding up would print 0.025: an owner decision
(see the README).

How "groups under 100 merge" (SX1 section 4, UDL-01826) is applied belongs to the stage that calibrates (S01); this module reads the group sizes it is
given. The five alpha names the stages use today (`alpha`, `alpha_qc`, `alpha6`, `alpha_case`, `alpha13`, SX1 conflicts table) are not mapped here: the
`field` of a binding names the stage's own parameter and nothing reads it.
"""
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Literal, Mapping, Optional, Tuple, Union

from pydantic import field_validator, model_validator

from ._base import Closed
from .policy import ALPHA_PRESETS, STAGE_DEFAULT, RunPolicy
from .texts import render

ANY_ABOVE_FLOOR = "any_above_floor"
RESOLVES_BUDGET = ("choose_looser_budget",)


class Binding(Closed):
    """How one stage takes an error budget: `none`, `conformal` (supported is `any_above_floor`) or `ltt_grid` (supported is the list of values)."""

    kind: Literal["none", "conformal", "ltt_grid"]
    field: Optional[str] = None
    supported: Union[str, Tuple[str, ...], None] = None

    @field_validator("supported")
    @classmethod
    def _decimals(cls, value: Union[str, Tuple[str, ...], None]) -> Union[str, Tuple[str, ...], None]:
        if isinstance(value, tuple):
            for item in value:
                Fraction(item)  # a value that is not a decimal raises ValueError
        return value

    @model_validator(mode="after")
    def _shape(self) -> "Binding":
        if self.kind == "none" and self.supported is not None:
            raise ValueError("a binding of kind none lists no supported values")
        if self.kind == "conformal" and self.supported != ANY_ABOVE_FLOOR:
            raise ValueError("a conformal binding is supported as any_above_floor")
        if self.kind == "ltt_grid" and not (isinstance(self.supported, tuple) and self.supported):
            raise ValueError("an ltt_grid binding lists the supported values")
        return self


@dataclass(frozen=True)
class BudgetResult:
    """Outcome of one budget check. `code` and `text` are set when the budget is refused; `floor_exact` is `1/(n+1)` as a fraction string (floor refusals)."""

    ok: bool
    stage: str
    code: Optional[str] = None
    text: Optional[str] = None
    floor_exact: Optional[str] = None
    resolves_with: Tuple[str, ...] = ()
    not_applicable: bool = False


def alpha_floor(n: int) -> Fraction:
    """The smallest error budget a conformal gate with `n` calibration cases can certify: exactly 1/(n+1)."""
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise ValueError("n is a count of calibration cases")
    return Fraction(1, n + 1)


def floor_text(floor: Fraction) -> str:
    """The floor as printed in the refusal text: three decimals, nearest (SX1 section 8 shows 0.077 and 0.024). A value that is not a number is a
    ValueError with a fixed text: it does not repeat the value (VER15-27)."""
    try:
        return "%.3f" % float(floor)
    except (TypeError, ValueError):
        raise ValueError("the floor must be a number") from None


def _refuse(stage_id: str, code: str, floor_exact: Optional[str] = None, **slots: Any) -> BudgetResult:
    return BudgetResult(False, stage_id, code=code, text=render(code, **slots), floor_exact=floor_exact, resolves_with=RESOLVES_BUDGET)


def check_alpha(
    policy: RunPolicy,
    stage: str,
    bindings: Mapping[str, Binding],
    calibration_sets: Mapping[str, Mapping[str, int]],
    stratum: Optional[str],
    free_alpha: bool = False,
) -> BudgetResult:
    """Can this stage take the policy's error budget? The stage default always can. A stage with no binding is `none`. A conformal stage needs a
    calibration group (`calibration_sets[stage][stratum]`); with no such group there is no threshold table and the budget is refused fail-closed."""
    alpha = policy.alpha
    if alpha == STAGE_DEFAULT:
        return BudgetResult(True, stage)
    if not free_alpha and alpha not in ALPHA_PRESETS:
        return _refuse(stage, "POLICY_ALPHA_NOT_PRESET")
    binding = bindings.get(stage)
    if binding is None or binding.kind == "none":
        return BudgetResult(True, stage, not_applicable=True)
    if binding.kind == "conformal":
        n = calibration_sets.get(stage, {}).get(stratum) if stratum is not None else None
        if n is None:
            return _refuse(stage, "POLICY_ALPHA_UNAVAILABLE", stage=stage, alpha=alpha)
        floor = alpha_floor(n)
        if Fraction(alpha) < floor:
            return _refuse(stage, "POLICY_ALPHA_FLOOR", floor_exact=f"{floor.numerator}/{floor.denominator}", alpha=alpha, n=n, floor=floor_text(floor))
        return BudgetResult(True, stage)
    supported = binding.supported if isinstance(binding.supported, tuple) else ()
    if Fraction(alpha) not in {Fraction(item) for item in supported}:
        return _refuse(stage, "POLICY_ALPHA_UNAVAILABLE", stage=stage, alpha=alpha)
    return BudgetResult(True, stage)


def parse_bindings(raw: Mapping[str, Any]) -> Mapping[str, Binding]:
    """Validate a binding table given as dictionaries (the SX1 example shape: `{"S01": {"field", "kind", "supported"}, ...}`)."""
    return {stage: (value if isinstance(value, Binding) else Binding.model_validate(value)) for stage, value in raw.items()}
