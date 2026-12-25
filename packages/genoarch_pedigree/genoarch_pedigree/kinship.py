"""Relatedness sanity checks from supplied pairwise kinship values (S16 section 4.1 and task S16-04, mapping of the Step 2 `relatedness` rows).

Structure alone cannot expose a sample swap or a misattributed parent (section 4.1): identity needs genotype metrics such as kinship. Step 2 supplies rows
`{a, b, kinship, mendel_error_rate, state}` for pairs of pseudonymous samples (S02 section 2). This module computes the kinship coefficient the pedigree
predicts for each supplied pair (the textbook recursion over parents, with inbreeding) and compares degree classes. The class boundaries are the geometric
midpoints between adjacent expected values, 2^-(d+1.5), which gives 0.354, 0.177, 0.0884 and 0.0442; that rule is how this package remembers the KING
inference ranges and is UNVERIFIED (the spec says the KING cutoffs were not in the text it read, section 3), so the boundaries are a parameter. Kinship cannot
tell a parent-child pair from full siblings, and `mendel_error_rate` and `state` are carried through without a threshold (none is in the spec).
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from .model import Check, Pedigree, S16InputError
from .validate import make_check

DEFAULT_BOUNDARIES = tuple(2.0 ** -(d + 1.5) for d in range(4))  # 0.3536, 0.1768, 0.0884, 0.0442
CLASS_NAMES = ("duplicate_or_mz", "first_degree", "second_degree", "third_degree", "distant_or_unrelated")


def kinship_class(value: float, boundaries: Sequence[float] = DEFAULT_BOUNDARIES) -> str:
    """The degree class a kinship coefficient falls in (above the first boundary: duplicate or MZ twin; below the last: distant or unrelated)."""
    for name, boundary in zip(CLASS_NAMES, boundaries):
        if value >= boundary:
            return name
    return CLASS_NAMES[len(boundaries)]


def expected_kinship(pedigree: Pedigree) -> dict[tuple[str, str], float]:
    """Kinship coefficient the pedigree predicts for every pair of persons (key: the two ids in sorted order). Persons without a listed parent are
    unrelated founders; a monozygotic twin pair counts as one person. The pedigree must be free of cycles (the validator's error level)."""
    by = pedigree.by_id()
    rep = {p.id: p.id for p in pedigree.persons}
    for p in pedigree.persons:
        if p.mz_twin_of in by:
            rep[p.id] = min(rep[p.id], rep[p.mz_twin_of])  # type: ignore[index]
    rank: dict[str, int] = {}

    def depth(pid: str, stack: tuple[str, ...] = ()) -> int:
        if pid in rank:
            return rank[pid]
        person = by[pid]
        if pid in stack:
            raise ValueError("pedigree has a cycle")
        parents = [x for x in (person.father, person.mother) if x in by]
        rank[pid] = 1 + max((depth(x, stack + (pid,)) for x in parents), default=-1)
        return rank[pid]

    for p in pedigree.persons:
        depth(p.id)
    memo: dict[tuple[str, str], float] = {}

    def phi(a: Optional[str], b: Optional[str]) -> float:
        if a is None or b is None or a not in by or b not in by:
            return 0.0
        a, b = rep[a], rep[b]
        key = (a, b) if a <= b else (b, a)
        if key in memo:
            return memo[key]
        if a == b:
            person = by[a]
            value = 0.5 * (1.0 + phi(person.father, person.mother))
        else:
            younger, other = (a, b) if rank[a] >= rank[b] else (b, a)
            person = by[younger]
            value = 0.5 * (phi(person.father, other) + phi(person.mother, other))
        memo[key] = value
        return value

    ids = sorted(p.id for p in pedigree.persons)
    return {(a, b): phi(a, b) for i, a in enumerate(ids) for b in ids[i + 1:]}


@dataclass(frozen=True)
class RelatednessReport:
    """Rows compared, the findings, and whether identity was checked at all (at least one pair compared)."""

    rows: tuple[dict[str, Any], ...]
    checks: tuple[Check, ...]
    identity_checked: bool

    @property
    def mismatch_ids(self) -> list[str]:
        """Ids named by a mismatching pair, sorted."""
        return sorted({i for c in self.checks if c.code == "E_RELATEDNESS_MISMATCH" for i in c.ids})


def check_relatedness(
    pedigree: Pedigree, relatedness: Optional[Sequence[Mapping[str, Any]]], *, boundaries: Sequence[float] = DEFAULT_BOUNDARIES
) -> RelatednessReport:
    """Compare supplied rows with the pedigree. A row names two ids and a kinship number; a pair is consistent when its observed class equals the class
    of the expected value, else it is a mismatch (error level, which withholds segregation). A row naming an id that is not in the pedigree is skipped with a
    warning. Without any row the identity was not checked, and an info finding says so."""
    if not relatedness:
        return RelatednessReport((), (make_check("I_IDENTITY_NOT_CHECKED"),), False)
    if not isinstance(relatedness, Sequence) or isinstance(relatedness, (str, bytes)):
        raise S16InputError("E_RELATEDNESS_TYPE", "relatedness")
    known = {p.id for p in pedigree.persons}
    expected = expected_kinship(pedigree)
    rows: list[dict[str, Any]] = []
    mismatched: list[str] = []
    unknown: list[str] = []
    for index, row in enumerate(relatedness):
        if not isinstance(row, Mapping) or "a" not in row or "b" not in row or "kinship" not in row:
            raise S16InputError("E_RELATEDNESS_ROW", f"relatedness[{index}]")
        value = row["kinship"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not -1.0 <= float(value) <= 1.0:
            raise S16InputError("E_RELATEDNESS_ROW", f"relatedness[{index}].kinship")
        a, b = str(row["a"]), str(row["b"])
        if a not in known or b not in known or a == b:
            unknown += [i for i in (a, b) if i not in known]
            continue
        key = (a, b) if a <= b else (b, a)
        exp = expected[key]
        exp_class, obs_class = kinship_class(exp, boundaries), kinship_class(float(value), boundaries)
        status = "consistent" if exp_class == obs_class else "mismatch"
        if status == "mismatch":
            mismatched += [a, b]
        rows.append({"a": key[0], "b": key[1], "expected_kinship": exp, "observed_kinship": float(value), "expected_class": exp_class,
                     "observed_class": obs_class, "status": status, "mendel_error_rate": row.get("mendel_error_rate"), "state": row.get("state")})
    checks: list[Check] = []
    if mismatched:
        checks.append(make_check("E_RELATEDNESS_MISMATCH", mismatched))
    if unknown:
        checks.append(make_check("W_RELATEDNESS_UNKNOWN_SAMPLE", unknown))
    if not rows:
        checks.append(make_check("I_IDENTITY_NOT_CHECKED"))
    return RelatednessReport(tuple(rows), tuple(checks), bool(rows))


__all__ = ["CLASS_NAMES", "DEFAULT_BOUNDARIES", "RelatednessReport", "check_relatedness", "expected_kinship", "kinship_class"]
