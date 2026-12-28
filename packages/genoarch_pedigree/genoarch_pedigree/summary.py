"""Family-level segregation summaries: informative-meiosis counts, concordance and phase (lineage) consistency (spec section 4.3 vocabulary, package
definitions).

Three descriptive blocks that need no penetrance model. They are this package's definitions (the spec uses the phrase "informative meiosis" in section 4.3
and the identity BF = 2^m from [JB16] in section 8, and defines no summary block), so they are labelled package picks in the README.

* `informative_meioses`: transmissions from a typed heterozygous parent to a typed child (the parent could have passed either allele, so the child's call is
  informative); each is concordant when an affected child carries or an unaffected child does not, discordant in the opposite case, and unscored when the
  child's phenotype is unknown. A hemizygous father is not informative (he passes his X to every daughter).
* `log2_bf_idealised`: log2 of the Bayes factor under an idealised model (rare allele, no de novo allele, full penetrance, no phenocopies). For a dominant
  allele this equals the effective number of informative meioses by the identity BF = 2^m ([JB16], spec section 8); None when the pattern is impossible
  under full penetrance (an affected non-carrier or an unaffected carrier).
* `lineage`: typed carriers that can reach the proband through ancestors who are not typed non-carriers (the allele can only flow through those), and those
  that cannot, which signals independent origins or a genotype or pedigree error. A son's X-linked allele flows through his mother only.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, Optional

from .engine import LikelihoodEngine, Model
from .genotype import CARRIER
from .model import Pedigree, Person
from .segregation import bayes_factor

IDEALISED_Q = 1e-8  # package pick: "rare" for the identity
IDEALISED_PEN = {"AD": {"adult": (0.0, 1.0, 1.0)}, "AR": {"adult": (0.0, 0.0, 1.0)}, "XL": {"adult": {"M": (0.0, 1.0, 1.0), "F": (0.0, 0.0, 1.0)}}}


def _allele_parents(person: Person, mode: str) -> list[str]:
    parents = [x for x in (person.father, person.mother) if x]
    if mode == "XL" and person.sex == "M":
        return [person.mother] if person.mother else []
    return parents


def _reachable(pedigree: Pedigree, geno: Mapping[str, str], start: str, mode: str) -> set[str]:
    """`start` and every ancestor reachable through persons who are not typed non-carriers."""
    by = pedigree.by_id()
    seen = {start}
    stack = [start]
    while stack:
        for parent in _allele_parents(by[stack.pop()], mode):
            if parent in by and parent not in seen and geno.get(parent) != "ref":
                seen.add(parent)
                stack.append(parent)
    return seen


def family_summary(pedigree: Pedigree, geno: Mapping[str, str], proband: str, mode: str) -> dict[str, Any]:
    """The three blocks for one candidate (see the module docstring)."""
    by = pedigree.by_id()
    transmissions = []
    for child in pedigree.persons:
        if child.id not in geno:
            continue
        for parent_id in _allele_parents(child, mode):
            parent = by.get(parent_id)
            if parent is None or geno.get(parent_id) != "het":
                continue
            carries = geno[child.id] in CARRIER
            if child.status == "?":
                verdict = "unscored"
            else:
                verdict = "concordant" if (child.status == "A") == carries else "discordant"
            transmissions.append({"parent": parent_id, "child": child.id, "child_carries": carries, "result": verdict})

    def count(label: str) -> int:
        return sum(1 for t in transmissions if t["result"] == label)

    groups = ("affected_carrier", "affected_noncarrier", "unaffected_carrier", "unaffected_noncarrier", "unknown_status_carrier", "unknown_status_noncarrier")
    concordance: dict[str, list[str]] = {k: [] for k in groups}
    for p in pedigree.persons:
        if p.id == proband or p.id not in geno:
            continue
        side = "carrier" if geno[p.id] in CARRIER else "noncarrier"
        group = {"A": "affected", "N": "unaffected", "?": "unknown_status"}[p.status]
        concordance[f"{group}_{side}"].append(p.id)
    ideal: Optional[float] = None
    if geno.get(proband) is not None:
        model = Model(mode=mode, q=IDEALISED_Q, mu=0.0, pen=IDEALISED_PEN[mode])
        result = bayes_factor(LikelihoodEngine(pedigree, model), geno, proband)
        if result.bf is not None and result.bf > 0:
            ideal = math.log2(result.bf)
    connected: list[str] = []
    disconnected: list[str] = []
    if geno.get(proband) in CARRIER:
        base = _reachable(pedigree, geno, proband, mode)
        for p in pedigree.persons:
            if p.id != proband and geno.get(p.id) in CARRIER:
                (connected if base & _reachable(pedigree, geno, p.id, mode) else disconnected).append(p.id)
    return {
        "informative_meioses": {"n": len(transmissions), "concordant": count("concordant"), "discordant": count("discordant"), "unscored": count("unscored"),
                                "transmissions": transmissions},
        "log2_bf_idealised": ideal,
        "concordance": concordance,
        "lineage": {"carriers_connected_to_proband": connected, "carriers_not_connected": disconnected},
    }


__all__ = ["IDEALISED_PEN", "IDEALISED_Q", "family_summary"]
