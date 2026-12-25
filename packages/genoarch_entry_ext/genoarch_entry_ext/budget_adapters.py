"""The stage-id spelling, the S01 and S05 budget adapters and a gate that cannot be skipped by a spelling (task SX1-13; VER15-04; OD-142).

DEFAULT_ASSUMED OD-142(a): presets only (0.05, 0.10, 0.20 or the stage default), and presets bind at S01 and S05 only (SX1 section 'Conflicts', row
"S01 section 2, section 5; V01 F25"). Free alpha (option b) is a setting of ``genoarch_runpolicy.DispatchContext`` and is passed through unchanged.

**One spelling.** VER15-04 found that ``genoarch_runpolicy`` keys its budget bindings, calibration sets and strata by step number (S01, S05, ...) while the
``genoarch_dag`` runner hands its gate the stage token (``phenotype_rank``): one request was refused under one spelling and allowed under the other, so an
error budget that cannot be certified passed. This module takes the token as the machine id (the shipped dag and schema accept only tokens), keeps the
S-number as an alias, and accepts either spelling at its edge. ``StageAliases`` is the alias table. Only one pair is read from a source: ``phenotype_rank``
is S01 (A10 section on the eleven stages, row 1; VER15-04's repro). Every other pair is the caller's to supply: where no A10 token exists for an S-number
(S05 has none) the pair is UNVERIFIED and stays absent until the integration agent names it.

**Fail closed.** A stage that is in neither spelling of the table and is not on the explicit ``no_budget`` list is refused with ``POLICY_ALPHA_UNAVAILABLE``
when the policy sets a budget and bindings exist (the proposed fix of VER15-04). A policy at ``stage_default`` is never refused for a budget.

**The five alpha names** (``alpha``, ``alpha_qc``, ``alpha6``, ``alpha_case``, ``alpha13``) are read from the stage contracts: S01 and S05 ``alpha``, S02
``alpha_qc`` (default 0.05), S06 ``alpha6`` (0.05), S08 ``alpha_case`` (0.05), S13 ``alpha13`` (0.10); S05's own default is 0.10
and S01 states none (UNVERIFIED).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

from genoarch_dag import GateDecision, GateRequest, GovernanceGate
from genoarch_runpolicy import BudgetResult, DispatchContext, RunPolicy, check_alpha
from genoarch_runpolicy.budget import RESOLVES_BUDGET
from genoarch_runpolicy.gate import GATE_PREFIX, policy_gate
from genoarch_runpolicy.policy import STAGE_DEFAULT
from genoarch_runpolicy.texts import render

from .decisions import label

ALPHA_FIELDS: Mapping[str, str] = {"S01": "alpha", "S02": "alpha_qc", "S05": "alpha", "S06": "alpha6", "S08": "alpha_case", "S13": "alpha13"}
STAGE_OWN_DEFAULT: Mapping[str, str] = {"S02": "0.05", "S05": "0.10", "S06": "0.05", "S08": "0.05", "S13": "0.10"}
PRESET_STAGES: Tuple[str, ...] = ("S01", "S05")  # OD-142 (a): presets at S01 and S05 only
UNAVAILABLE = "POLICY_ALPHA_UNAVAILABLE"


class StageAliasError(ValueError):
    """A stage name that the alias table does not know, or a context key that has no alias."""


@dataclass(frozen=True)
class StageAliases:
    """Token to S-number pairs. The token is the machine id; either spelling is accepted."""

    pairs: Tuple[Tuple[str, str], ...] = ()

    @staticmethod
    def from_pairs(mapping: Mapping[str, str]) -> "StageAliases":
        return StageAliases(tuple(sorted(mapping.items())))

    def with_alias(self, token: str, s_id: str) -> "StageAliases":
        return StageAliases.from_pairs(dict(self.pairs, **{token: s_id}))

    def token_of(self, name: str) -> Optional[str]:
        for token, s_id in self.pairs:
            if name in (token, s_id):
                return token
        return None

    def sid_of(self, name: str) -> Optional[str]:
        for token, s_id in self.pairs:
            if name in (token, s_id):
                return s_id
        return None


DEFAULT_ALIASES = StageAliases((("phenotype_rank", "S01"),))  # the one pair a source states (A10 stage table row 1; VER15-04)


def rekey_context(context: DispatchContext, aliases: StageAliases) -> DispatchContext:
    """The same context with every stage-keyed table keyed by token. A key with no alias raises ``StageAliasError`` (nothing is dropped silently)."""

    def rekey(table: Mapping[str, Any]) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for key, value in table.items():
            token = aliases.token_of(key)
            if token is None:
                raise StageAliasError("a context key has no stage alias: %s" % key)
            out[token] = value
        return out

    return replace(
        context,
        bindings=rekey(context.bindings),
        calibration_sets=rekey(context.calibration_sets),
        strata=rekey(context.strata),
        stage_needs=rekey(context.stage_needs),
    )


def aliased_gate(policy: RunPolicy, context: DispatchContext, aliases: StageAliases, *, no_budget: Iterable[str] = ()) -> GovernanceGate:
    """A ``genoarch_dag`` gate that answers the same for both spellings of a stage and refuses a stage it cannot identify when a budget is set."""
    inner = policy_gate(policy, rekey_context(context, aliases))
    exempt = frozenset(no_budget)

    def gate(request: GateRequest) -> GateDecision:
        token = aliases.token_of(request.stage)
        if token is not None:
            return inner(replace(request, stage=token))
        if request.stage in exempt or policy.alpha == STAGE_DEFAULT or not context.bindings:
            return inner(request)
        text = render(UNAVAILABLE, stage=request.stage, alpha=policy.alpha)
        return GateDecision.deny(GATE_PREFIX + UNAVAILABLE, ",".join(RESOLVES_BUDGET), text)

    return gate


@dataclass(frozen=True)
class StageBudget:
    """What one stage receives for its error budget. ``alpha`` None means the stage keeps its own default."""

    stage: str
    s_id: Optional[str]
    alpha_field: Optional[str]
    alpha: Optional[str]
    source: str  # policy_preset | stage_default | not_wired | no_budget | unknown_stage
    refused: Optional[BudgetResult]
    labels: Tuple[str, ...]

    @property
    def params(self) -> Dict[str, str]:
        """``{field: alpha}`` for the stage's parameters, empty when the stage keeps its default."""
        return {self.alpha_field: self.alpha} if self.alpha_field and self.alpha is not None else {}


def stage_budget(policy: RunPolicy, stage: str, context: DispatchContext, aliases: StageAliases, *, no_budget: Iterable[str] = ()) -> StageBudget:
    """The S01 and S05 adapters and the refusal in one call. Presets reach S01 and S05; every other stage keeps its own default ("not_wired")."""
    marks = (label("OD-142"),)
    token, s_id = aliases.token_of(stage), aliases.sid_of(stage)
    name = token or stage
    if token is None:
        if stage in set(no_budget) or policy.alpha == STAGE_DEFAULT or not context.bindings:
            return StageBudget(name, None, None, None, "no_budget", None, marks)
        refusal = BudgetResult(False, stage, UNAVAILABLE, render(UNAVAILABLE, stage=stage, alpha=policy.alpha), resolves_with=RESOLVES_BUDGET)
        return StageBudget(name, None, None, None, "unknown_stage", refusal, marks)
    keyed = rekey_context(context, aliases)
    result = check_alpha(policy, token, keyed.bindings, keyed.calibration_sets, keyed.strata.get(token), keyed.free_alpha)
    field_name = ALPHA_FIELDS.get(s_id or "")
    if not result.ok:
        return StageBudget(name, s_id, field_name, None, "refused", result, marks)
    if s_id in PRESET_STAGES:
        if policy.alpha == STAGE_DEFAULT:
            return StageBudget(name, s_id, field_name, None, "stage_default", None, marks)
        return StageBudget(name, s_id, field_name, policy.alpha, "policy_preset", None, marks)
    return StageBudget(name, s_id, field_name, STAGE_OWN_DEFAULT.get(s_id or ""), "not_wired", None, marks)
