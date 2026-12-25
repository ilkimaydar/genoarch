"""Knowledge-maturity stratum (task B8, spec 4.6): K0 to K4, rung flags, off-sequence and floor flags, and the sparse-stratum merge rule.

The rule table is the one in `S21_examples/s21_rules.py`: highest rung wins; K4 a disease-specific therapy recorded at M1 or M2, K3 a designation at M1 or M2,
K2 an interventional trial under the disease key, K1 at least 5 PubMed hits or an Orphanet gene association, K0 otherwise. The labels describe how
well a disease
is understood. They are not diagnostic certainty, not evidence for a person, and never rank or gate a disease (spec section 12).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping, Optional

from .vocab import COMPLETE_STATUSES, DEFAULT_ALPHA, PUBS_MIN, RUNGS, STRATA, STRATUM_RULES, THERAPY_KINDS


@dataclass(frozen=True)
class MaturityFacts:
    """The inputs of the stratum rules, taken from components and never from free text."""

    n_pubmed: int
    orphanet_gene_association: Optional[bool]
    interventional_trials_disease_key: int
    designations_m1m2: int
    therapy_m1m2: int
    component_statuses: tuple[str, ...]


def facts_from_output(output: Any) -> MaturityFacts:
    """Read the rule inputs from one succeeded landscape output (model or the same structure)."""
    designations = 0
    for part in (output.designations.us, output.designations.eu):
        if part.status == "ASSESSED":
            designations += part.match_level_counts.M1 + part.match_level_counts.M2
    trials = sum(key.n_interventional for key in output.trials.by_key if key.kind == "disease_terms")
    therapy = sum(1 for row in output.therapy_triage.rows if row.match_level in ("M1", "M2") and row.kind in THERAPY_KINDS)
    statuses = (output.literature.status, output.trials.status, output.designations.us.status, output.therapy_triage.status)
    return MaturityFacts(
        output.literature.n_pubmed_tiab or 0,
        output.maturity.inputs.orphanet_gene_association if output.maturity is not None else None,
        trials,
        designations,
        therapy,
        statuses,
    )


def rungs(facts: MaturityFacts) -> dict[str, bool]:
    """Which rungs are present (descriptive order pub, trial, designation, therapy)."""
    return {
        "pub": facts.n_pubmed >= PUBS_MIN or bool(facts.orphanet_gene_association),
        "trial": facts.interventional_trials_disease_key > 0,
        "designation": facts.designations_m1m2 > 0,
        "therapy": facts.therapy_m1m2 > 0,
    }


def assess(facts: MaturityFacts) -> dict[str, Any]:
    """Stratum, rule id, rungs, `off_sequence` and `floor_only`.

    `off_sequence`: a higher rung is present while a lower one is absent; such diseases are kept and flagged, not dropped (spec 4.6).
    `floor_only` (spec 4.6: "an unavailable source could only have raised the stratum"): any of the four components is not complete, or the Orphanet gene
    association is unknown, and the stratum is not K4. The first part is the reference rule `s21_rules.maturity`; the second part (unknown gene association) is
    added here because that source feeds K1 and the reference rule does not look at it. The EU designation part is left out on purpose: it is not queried in v1
    and the "US designations only" banner says so (the reference example also leaves it out).
    """
    present = rungs(facts)
    for stratum, rule_id in STRATUM_RULES:
        if {"K4": present["therapy"], "K3": present["designation"], "K2": present["trial"], "K1": present["pub"], "K0": True}[stratum]:
            break
    sequence = [present[name] for name in RUNGS]
    off_sequence = any(sequence[j] and not sequence[i] for j in range(len(sequence)) for i in range(j))
    incomplete = any(status not in COMPLETE_STATUSES for status in facts.component_statuses) or facts.orphanet_gene_association is None
    return {"stratum": stratum, "rule_id": rule_id, "off_sequence": off_sequence, "floor_only": bool(incomplete and stratum != "K4"), "rungs": present}


def min_cases(alpha: str = DEFAULT_ALPHA) -> int:
    """ceil(1 / alpha) - 1 calibration cases per stratum (spec section 5, S09's rule; 9 at alpha 0.10). Exact decimal arithmetic, no float rounding."""
    value = Decimal(str(alpha))
    if not (Decimal(0) < value < Decimal(1)):
        raise ValueError("alpha must lie strictly between 0 and 1")
    return math.ceil(Decimal(1) / value) - 1


@dataclass(frozen=True)
class MergePlan:
    """Where each stratum ends up after sparse strata are merged into the next lower one."""

    minimum: int
    into: dict[str, str]
    merged_counts: dict[str, int]
    below_minimum: tuple[str, ...]


def merge_sparse_strata(case_counts: Mapping[str, int], alpha: str = DEFAULT_ALPHA) -> MergePlan:
    """Merge every stratum that holds fewer than `min_cases(alpha)` calibration cases into the next lower one (spec section 5).

    The walk goes from K4 downwards, so a merged stratum that is still too small moves on. K0 has no lower stratum: it stays and is listed in
    `below_minimum` when it is too small (the spec does not say what then happens: UNVERIFIED, the downstream stage must decide). S21 itself only labels L1.
    """
    minimum = min_cases(alpha)
    counts = {name: int(case_counts.get(name, 0)) for name in STRATA}
    if any(value < 0 for value in counts.values()):
        raise ValueError("case counts cannot be negative")
    into = {name: name for name in STRATA}
    for position in range(len(STRATA) - 1, 0, -1):
        name, lower = STRATA[position], STRATA[position - 1]
        if counts[name] < minimum:
            into[name] = lower
            counts[lower] += counts[name]
            counts[name] = 0
    final = {}
    for name in STRATA:
        target = name
        while into[target] != target:
            target = into[target]
        final[name] = target
    below = tuple(name for name in STRATA if into[name] == name and counts[name] < minimum)
    return MergePlan(minimum, final, counts, below)
