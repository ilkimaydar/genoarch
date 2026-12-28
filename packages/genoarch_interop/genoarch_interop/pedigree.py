"""Pseudonymous pedigree building, shared by the Phenopacket Family importer and the PED reader (SF4 crosswalk X21).

A pedigree arrives as people with their own ids (`individualId`, a PED IID). The CaseSpec only holds the pseudonyms the importer assigns: the proband is
`P`, the proband's father `F` and mother `M`, everyone else `S1`, `S2` ... in the order of their original ids. The map from original ids to pseudonyms
(`id_map`) goes back to the caller and nowhere else: no report, error or case holds it. At most 12 people (the CaseSpec cap, and SF4's), and every
refusal is a code with a fixed message that holds no id.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Optional

MAX_PEDIGREE = 12  # the CaseSpec `pedigree` field limit; a test keeps the two equal

PEDIGREE_CODES: dict[str, str] = {
    "E_PEDIGREE": "the pedigree cannot be placed (the proband is missing, an id repeats, a parent is not a listed person, or the parents form a loop)",
    "E_CAP_PEDIGREE": "the pedigree has more than 12 people",
}


class PedigreeError(ValueError):
    """A pedigree refusal: `code` is a key of `PEDIGREE_CODES`, `reason` a short fixed label (`proband_missing`, `duplicate_id`, `parent_missing`, ...)."""

    def __init__(self, code: str, reason: str):
        super().__init__(f"{code}: {reason}")
        self.code = code
        self.reason = reason


@dataclass(frozen=True)
class Person:
    """One person of a pedigree under the original id. `father` and `mother` are original ids or None for a founder."""

    key: str
    father: Optional[str] = None
    mother: Optional[str] = None
    sex: str = "unknown"  # "M", "F" or "unknown"
    affected: str = "unknown"  # "affected", "unaffected" or "unknown"


@dataclass(frozen=True)
class Pedigree:
    """`members` are CaseSpec `Member` dicts sorted by pseudonym; `id_map` maps original ids to pseudonyms and is client-only."""

    members: list[dict]
    id_map: dict[str, str]


def _parents(person: Person):
    """The listed parents of one person. An empty slot is left out: the walk below uses `None` to mean that the parents are used up, so an empty
    father slot in front of a mother would end the walk before the mother."""
    return iter([key for key in (person.father, person.mother) if key is not None])


def _has_loop(by_key: dict[str, Person]) -> bool:
    state: dict[str, int] = {}
    for start in sorted(by_key):
        stack = [(start, _parents(by_key[start]))]
        if state.get(start):
            continue
        state[start] = 1
        while stack:
            node, parents = stack[-1]
            nxt = next(parents, None)
            if nxt is None:
                stack.pop()
                state[node] = 2
                continue
            if nxt not in by_key:
                continue
            if state.get(nxt) == 1:
                return True
            if not state.get(nxt):
                state[nxt] = 1
                stack.append((nxt, _parents(by_key[nxt])))
    return False


def build_pedigree(people: Sequence[Person], proband: str) -> Pedigree:
    """Check a pedigree and give everyone a pseudonym. Raises `PedigreeError` (never repeating an id) for any of the refusals in `PEDIGREE_CODES`."""
    if len(people) > MAX_PEDIGREE:
        raise PedigreeError("E_CAP_PEDIGREE", "too_many_people")
    keys = [p.key for p in people]
    if len(set(keys)) != len(keys):
        raise PedigreeError("E_PEDIGREE", "duplicate_id")
    by_key = {p.key: p for p in people}
    if proband not in by_key:
        raise PedigreeError("E_PEDIGREE", "proband_missing")
    for person in people:
        parents = [x for x in (person.father, person.mother) if x is not None]
        if any(x not in by_key for x in parents):
            raise PedigreeError("E_PEDIGREE", "parent_missing")
        if person.key in parents:
            raise PedigreeError("E_PEDIGREE", "own_parent")
        if person.father is not None and person.father == person.mother:
            raise PedigreeError("E_PEDIGREE", "same_father_and_mother")
    if _has_loop(by_key):
        raise PedigreeError("E_PEDIGREE", "parent_loop")
    id_map = {proband: "P"}
    for role, parent in (("F", by_key[proband].father), ("M", by_key[proband].mother)):
        if parent is not None:
            id_map[parent] = role
    for number, key in enumerate(sorted(k for k in by_key if k not in id_map), 1):
        id_map[key] = f"S{number}"
    members = [
        {
            "id": id_map[p.key], "father": id_map.get(p.father) if p.father is not None else None,
            "mother": id_map.get(p.mother) if p.mother is not None else None,
            "sex": p.sex, "affected": p.affected,
        }
        for p in people
    ]
    return Pedigree(members=sorted(members, key=lambda m: m["id"]), id_map=id_map)


__all__ = ["MAX_PEDIGREE", "PEDIGREE_CODES", "Pedigree", "PedigreeError", "Person", "build_pedigree"]
