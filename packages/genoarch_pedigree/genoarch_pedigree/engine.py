"""Exact pedigree likelihood by variable elimination (S16 section 4.2, task S16-05; the Python engine, the TypeScript port is not built here).

Each person (or each monozygotic twin pair, one node, so a co-twin adds no meiosis) is a variable with three states: 0, 1 or 2 copies of the candidate
allele. Founders get a Hardy-Weinberg prior from the allele frequency q (a hemizygous male X-linked founder has two states), a person with one listed
parent gets a phantom founder for the other, a child gets a transmission table that allows a de novo allele with probability mu, and evidence is a unary
table: the penetrance row of the person's liability class (f0, f1, f2 by copies; by sex for X-linked) for an affected or unaffected phenotype, and an
indicator for a typed genotype. Loops are handled exactly because elimination works on the interaction graph, not on the tree.

The method is the full-likelihood family of Thompson, Easton and Goldgar 2003 (S16 reference [TEG03], read as a page summary there); this module was
written from the section 4.2 description and checked against the known answers in the spec's example folder, not copied from any package. Research use
only; every pedigree in the tests is synthetic. Pure standard library, no randomness, no clock.
"""
from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Optional

from .genotype import STATE
from .model import EngineLimitError, Pedigree, Person, S16InputError

MAX_ELIMINATION_SCOPE = 9  # package pick: the widest factor (in variables) the in-process engine will build; wider pedigrees go to the worker fallback (S16-08)
DEFAULT_PEN: dict[str, dict[str, Any]] = {  # "my pick, shown" (S16 section 2 and D-S16-5): generic rows with a banner; not curated for any gene
    "AD": {"adult": (0.01, 0.9, 0.9)},
    "AR": {"adult": (0.01, 0.01, 0.9)},
    "XL": {"adult": {"M": (0.01, 0.9, 0.9), "F": (0.01, 0.05, 0.9)}},
}
DEFAULT_Q = 1e-4
DEFAULT_MU = 1e-8

Factor = tuple[tuple[int, ...], list[float]]


@dataclass(frozen=True)
class Model:
    """Transmission and penetrance model: `mode` (AD, AR or XL), allele frequency `q`, de novo allele probability `mu` and penetrance rows
    `pen` (liability class -> (f0, f1, f2), or class -> {"M": (...), "F": (...)} for X-linked)."""

    mode: str = "AD"
    q: float = DEFAULT_Q
    mu: float = DEFAULT_MU
    pen: Mapping[str, Any] = field(default_factory=lambda: dict(DEFAULT_PEN["AD"]))


def check_model(model: Model) -> None:
    """Refuse a model whose numbers are not probabilities (`S16InputError`, code E_MODEL, with the key path and never the value)."""
    if model.mode not in DEFAULT_PEN:
        raise S16InputError("E_MODEL", "mode")
    if not (isinstance(model.q, (int, float)) and 0.0 < model.q < 1.0):
        raise S16InputError("E_MODEL", "q")
    if not (isinstance(model.mu, (int, float)) and 0.0 <= model.mu < 1.0):
        raise S16InputError("E_MODEL", "mu")
    if not model.pen or not isinstance(model.pen, Mapping):
        raise S16InputError("E_MODEL", "pen")
    for label, row in model.pen.items():
        rows = [row] if model.mode != "XL" else ([row.get("M"), row.get("F")] if isinstance(row, Mapping) else [None])
        for triple in rows:
            if (not isinstance(triple, (list, tuple)) or len(triple) != 3
                    or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0.0 <= x <= 1.0 for x in triple)):
                raise S16InputError("E_MODEL", f"pen.{label}")


def _transmission(mode: str, mu: float, child_sex: str) -> list[float]:
    """Flat table T[father][mother][child] (index f*9 + m*3 + c) for one child."""
    table = [0.0] * 27
    p = (mu, 0.5, 1.0 - mu)  # probability that a parent with 0, 1 or 2 copies passes the allele on
    for f in range(3):
        for m in range(3):
            if mode == "XL" and child_sex == "M":  # a son takes his X from his mother alone
                table[f * 9 + m * 3 + 1] = p[m]
                table[f * 9 + m * 3 + 0] = 1.0 - p[m]
            elif mode == "XL":  # a daughter: the father's single X plus one of the mother's
                a = mu if f == 0 else 1.0 - mu
                b = p[m]
                table[f * 9 + m * 3 + 0] = (1 - a) * (1 - b)
                table[f * 9 + m * 3 + 1] = a * (1 - b) + (1 - a) * b
                table[f * 9 + m * 3 + 2] = a * b
            else:
                a, b = p[f], p[m]
                table[f * 9 + m * 3 + 0] = (1 - a) * (1 - b)
                table[f * 9 + m * 3 + 1] = a * (1 - b) + (1 - a) * b
                table[f * 9 + m * 3 + 2] = a * b
    return table


def _prior(mode: str, q: float, sex: str) -> list[float]:
    if mode == "XL" and sex == "M":
        return [1.0 - q, q, 0.0]
    return [(1.0 - q) ** 2, 2.0 * q * (1.0 - q), q * q]


def _combine(involved: Sequence[Factor], eliminate: int) -> Factor:
    """Multiply the factors that mention one variable and sum that variable out."""
    union = sorted({u for scope, _ in involved for u in scope})
    out_vars = tuple(u for u in union if u != eliminate)
    pos = {u: i for i, u in enumerate(union)}
    specs = [(tuple((pos[s], 3 ** (len(scope) - 1 - i)) for i, s in enumerate(scope)), table) for scope, table in involved]
    out_terms = tuple((pos[u], 3 ** (len(out_vars) - 1 - i)) for i, u in enumerate(out_vars))
    out = [0.0] * (3 ** len(out_vars))
    for assign in itertools.product((0, 1, 2), repeat=len(union)):
        product = 1.0
        for terms, table in specs:
            index = 0
            for place, stride in terms:
                index += assign[place] * stride
            product *= table[index]
            if product == 0.0:
                break
        if product:
            target = 0
            for place, stride in out_terms:
                target += assign[place] * stride
            out[target] += product
    return out_vars, out


def _sum_product(factors: list[Factor], order: Sequence[int]) -> float:
    for variable in order:
        involved = [f for f in factors if variable in f[0]]
        if not involved:
            continue
        factors = [f for f in factors if variable not in f[0]]
        factors.append(_combine(involved, variable))
    total = 1.0
    for _, table in factors:
        total *= table[0]
    return total


def _twin_representatives(persons: Sequence[Person]) -> dict[str, str]:
    """Map every person to the smallest id of the monozygotic twin group they belong to (themselves when they have no twin)."""
    parent = {p.id: p.id for p in persons}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for p in persons:
        if p.mz_twin_of in parent:
            a, b = find(p.id), find(p.mz_twin_of)  # type: ignore[arg-type]
            if a != b:
                parent[max(a, b)] = min(a, b)
    return {p.id: find(p.id) for p in persons}


class LikelihoodEngine:
    """The likelihood of genotypes and phenotypes of one pedigree under one model. Build it once, call `likelihood` many times: the elimination order
    depends on the structure only. Raises `EngineLimitError` when the pedigree is too wide for the in-process engine."""

    def __init__(self, pedigree: Pedigree, model: Model):
        check_model(model)
        self.pedigree, self.model = pedigree, model
        persons = pedigree.persons
        by = pedigree.by_id()
        self._rep = _twin_representatives(persons)
        self._var: dict[str, int] = {}
        structure: list[Factor] = []
        phantom = 0

        def variable(name: str) -> int:
            name = self._rep.get(name, name)
            if name not in self._var:
                self._var[name] = len(self._var)
            return self._var[name]

        for p in persons:
            if self._rep[p.id] != p.id:
                continue  # a twin shares the node of the representative: no meiosis of its own
            if model.mode == "XL" and p.sex == "U":
                raise S16InputError("E_SEX_REQUIRED_XL", "persons")
            if p.father is None and p.mother is None:
                structure.append(((variable(p.id),), _prior(model.mode, model.q, p.sex)))
                continue
            father, mother = p.father, p.mother
            if father is None or father not in by:
                phantom += 1
                father = father or f"_ph{phantom}"
                structure.append(((variable(father),), _prior(model.mode, model.q, "M")))
            if mother is None or mother not in by:
                phantom += 1
                mother = mother or f"_ph{phantom}"
                structure.append(((variable(mother),), _prior(model.mode, model.q, "F")))
            structure.append(((variable(father), variable(mother), variable(p.id)), _transmission(model.mode, model.mu, p.sex)))
        self._structure = structure
        for p in persons:
            variable(p.id)
        self._order = self._elimination_order(structure, len(self._var))

    @staticmethod
    def _elimination_order(structure: Sequence[Factor], n_vars: int) -> list[int]:
        adjacency: dict[int, set[int]] = {v: set() for v in range(n_vars)}
        for scope, _ in structure:
            for a in scope:
                adjacency[a] |= set(scope) - {a}
        order: list[int] = []
        remaining = set(adjacency)
        while remaining:
            v = min(remaining, key=lambda x: (len(adjacency[x]), x))
            neighbours = adjacency[v]
            if len(neighbours) + 1 > MAX_ELIMINATION_SCOPE:
                raise EngineLimitError("the pedigree is too wide for the in-process likelihood engine")
            for a in neighbours:
                adjacency[a] |= neighbours - {a}
                adjacency[a].discard(v)
            order.append(v)
            remaining.discard(v)
        return order

    def _penetrance(self, person: Person) -> tuple[float, float, float]:
        row = self.model.pen.get(person.liability_class, self.model.pen.get("adult"))
        if row is None:
            raise S16InputError("E_MODEL", "pen.adult")
        if isinstance(row, Mapping):
            if person.sex not in row:
                raise S16InputError("E_SEX_REQUIRED_XL", "persons")
            row = row[person.sex]
        return (float(row[0]), float(row[1]), float(row[2]))

    def likelihood(self, genotypes: Mapping[str, str], *, phenotypes: bool = True, status: Optional[Mapping[str, str]] = None) -> float:
        """P(typed genotypes, and phenotypes when `phenotypes` is True). `status` overrides the affected status of some persons (a hypothetical phenotype)."""
        factors: list[Factor] = list(self._structure)
        for p in self.pedigree.persons:
            evidence = [1.0, 1.0, 1.0]
            current = (status or {}).get(p.id, p.status)
            if phenotypes and current in ("A", "N"):
                triple = self._penetrance(p)
                evidence = list(triple) if current == "A" else [1.0 - x for x in triple]
            call = genotypes.get(p.id)
            if call is not None:
                mask = [0.0, 0.0, 0.0]
                mask[STATE[call]] = 1.0
                evidence = [a * b for a, b in zip(evidence, mask)]
            if evidence != [1.0, 1.0, 1.0]:
                factors.append(((self._var[self._rep[p.id]],), evidence))
        return _sum_product(factors, self._order)


def brute_force_likelihood(pedigree: Pedigree, model: Model, genotypes: Mapping[str, str], *, phenotypes: bool = True) -> float:
    """Test oracle: the same probability by summing over every assignment of every variable (feasible for about ten people)."""
    engine = LikelihoodEngine(pedigree, model)
    factors: list[Factor] = list(engine._structure)  # noqa: SLF001 (the oracle shares the engine's own factors on purpose)
    for p in pedigree.persons:
        evidence = [1.0, 1.0, 1.0]
        if phenotypes and p.status in ("A", "N"):
            triple = engine._penetrance(p)  # noqa: SLF001
            evidence = list(triple) if p.status == "A" else [1.0 - x for x in triple]
        call = genotypes.get(p.id)
        if call is not None:
            mask = [0.0, 0.0, 0.0]
            mask[STATE[call]] = 1.0
            evidence = [a * b for a, b in zip(evidence, mask)]
        factors.append(((engine._var[engine._rep[p.id]],), evidence))  # noqa: SLF001
    n_vars = len(engine._var)  # noqa: SLF001
    total = 0.0
    for assign in itertools.product(range(3), repeat=n_vars):
        product = 1.0
        for scope, table in factors:
            index = 0
            for v in scope:
                index = index * 3 + assign[v]
            product *= table[index]
            if product == 0.0:
                break
        total += product
    return total


__all__ = [
    "DEFAULT_MU", "DEFAULT_PEN", "DEFAULT_Q", "MAX_ELIMINATION_SCOPE", "LikelihoodEngine", "Model", "brute_force_likelihood", "check_model",
]
