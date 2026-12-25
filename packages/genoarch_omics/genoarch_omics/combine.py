"""Combination of lane results, the posterior update, ranks and expected information gain (S07 sections 4 and 5; backlog task 12 and 13).

Combination rule (S07 section 4): within a candidate, hits multiply across lanes and the product is capped at `lr_cap` (18.7); no-hits use the
single strongest contradiction, floored at 1 / lr_cap and not multiplied, because lanes share failure causes; untestable lanes contribute 1; a
hit together with a contradiction is `discordant`, for human review. The posterior is pi_j' proportional to pi_j x LR_j with the none-of-the-above
mass fixed at LR 1. The net LR of a candidate is clipped to [1 / lr_cap, lr_cap], the admissibility region of S07 section 5.

UNVERIFIED picks: the net LR of a discordant candidate is the clipped product lr_pos x lr_neg (S07 gives the label, not the number); a hit that
would come out below 1 is raised to 1 at lane level (a hit never counts against a candidate).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .outputs import LaneVerdict
from .rules import SUPPORTING_FOR_ODDS, strength_s07
from .stats import entropy_bits


@dataclass(frozen=True)
class Combination:
    lr_pos: float
    lr_neg: float
    lr: float
    strength: str
    label: str


def combine_lanes(verdicts: Sequence[LaneVerdict], lr_cap: float) -> Combination:
    """Fold the lane verdicts of one candidate into lr_pos, lr_neg, the net LR, its strength word and the candidate label."""
    hits = [v for v in verdicts if v.outcome == "hit"]
    contradictions = [v for v in verdicts if v.outcome == "no_hit" and v.label in ("contradicted", "weakly_against")]
    lr_pos = 1.0
    for verdict in hits:
        lr_pos *= verdict.lr
    lr_pos = min(lr_pos, lr_cap)
    lr_neg = max(min((v.lr for v in contradictions), default=1.0), 1.0 / lr_cap)
    net = min(max(lr_pos * lr_neg, 1.0 / lr_cap), lr_cap)
    if hits and contradictions and lr_pos > 1.0:
        label = "discordant"
    elif contradictions:
        label = "contradicted" if any(v.label == "contradicted" for v in contradictions) else "weakly_against"
    elif hits and lr_pos >= SUPPORTING_FOR_ODDS:
        label = "corroborated"
    else:
        label = "uninformative"
    return Combination(round(lr_pos, 4), round(lr_neg, 4), round(net, 4), strength_s07(net), label)


def update_posterior(priors: Mapping[str, float], nota_prior: float, lrs: Mapping[str, float]) -> tuple[dict[str, float], float]:
    """pi_j' = pi_j x LR_j / Z over the candidates and the none-of-the-above mass (LR 1). Z is the sum of the numerators."""
    numerators = {key: priors[key] * lrs.get(key, 1.0) for key in priors}
    total = sum(numerators.values()) + nota_prior
    if total <= 0.0:
        raise ValueError("the priors and the none-of-the-above mass sum to zero")
    return {key: value / total for key, value in numerators.items()}, nota_prior / total


def rank_order(values: Mapping[str, float]) -> dict[str, int]:
    """1-based ranks by value, largest first; ties are broken by id so that the order is deterministic."""
    ordered = sorted(values, key=lambda key: (-values[key], key))
    return {key: position + 1 for position, key in enumerate(ordered)}


def expected_information_gain(posterior: Mapping[str, float], nota_posterior: float, target: str, p_hit_target: float, p_hit_other: float) -> float:
    """EIG = H(pi) - sum over outcomes of P(o) H(pi | o), in bits, on point estimates (S07 section 5).

    The new assay has two outcomes. The target candidate shows a hit with probability `p_hit_target` (point sensitivity times model power at the
    new depth), every other candidate and the none-of-the-above mass with `p_hit_other` (the cell's point noise-hit rate), as in the S07 worked example.
    """
    state = dict(posterior)
    state["__nota__"] = nota_posterior
    base = entropy_bits(state.values())
    expected_after = 0.0
    for outcome in ("hit", "no_hit"):
        likelihood = {}
        for key in state:
            hit = p_hit_target if key == target else p_hit_other
            likelihood[key] = hit if outcome == "hit" else 1.0 - hit
        mass = sum(state[key] * likelihood[key] for key in state)
        if mass <= 0.0:
            continue
        expected_after += mass * entropy_bits(state[key] * likelihood[key] / mass for key in state)
    return max(base - expected_after, 0.0)
