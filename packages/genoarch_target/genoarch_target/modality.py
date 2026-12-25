"""The modality-fit table and its engine (S09 section 4, backlog B2; ported from `S09_examples/modality_fit.py`, written here from the spec).

A row is offered only if every class in the mechanism set indicates it, blocked if any class blocks it, and the engine refuses to run when the set
spans opposite directions. Conditions are three-valued: True, False, or None for unknown; unknown keeps a row conditional and never turns it into
"not applicable". Besides the lists the specification asks for, the engine returns an `audit` list, one line per table row, so that every outcome can
be traced to the table cells and condition values that produced it.

The table is a draft for expert sign-off (owner task O1). Nothing here names a compound, a sequence or a dose.
"""

from __future__ import annotations

from itertools import combinations
from typing import Any, Iterable, Iterator, Mapping

from .vocab import CLASSES, CONDITIONS, ROWS, SIGN, TABLE


class SetSpansDirections(ValueError):
    """Raised by `fit` for a set whose classes point in opposite directions (the caller must abstain)."""


def direction_of(mech_set: Iterable[str]) -> str:
    """ "increase", "decrease" or "undetermined" (empty set, or classes with opposite signs)."""
    signs = {SIGN[c] for c in mech_set}
    return next(iter(signs)) if len(signs) == 1 else "undetermined"


def spans_opposite_directions(mech_set: Iterable[str]) -> bool:
    """True when the set holds classes with opposite signs (LoF with GoF or DN)."""
    return len({SIGN[c] for c in mech_set}) > 1


def row_outcome(row: str, mech_set: Iterable[str], facts: Mapping[str, bool | None]) -> dict[str, Any]:
    """Outcome of one table row for a set: `{row, cells, outcome, blocked_by, conditions, unmet}` (the audit line)."""
    classes = sorted(set(mech_set), key=CLASSES.index)
    cells = {c: TABLE[row][c] for c in classes}
    syms = set(cells.values())
    names = CONDITIONS[row]
    values = [facts.get(name) for name in names]
    line: dict[str, Any] = {
        "row": row,
        "cells": cells,
        "blocked_by": sorted(c for c, s in cells.items() if s == "x"),
        "conditions": dict(zip(names, values)),
        "unmet": [],
    }
    if "x" in syms:
        line["outcome"] = "blocked"
    elif syms == {"+"}:
        if any(v is False for v in values):
            line["outcome"] = "not_applicable"
        elif all(v is True for v in values):
            line["outcome"] = "supported"
        else:
            line["outcome"] = "conditional"
            line["unmet"] = [name for name, v in zip(names, values) if v is not True]
    else:
        line["outcome"] = "not_offered"
    return line


def fit(mech_set: Iterable[str], facts: Mapping[str, bool | None] | None = None) -> dict[str, Any]:
    """Apply the table. Empty set: abstain (MECHANISM_UNKNOWN). Opposite directions: abstain (MECHANISM_CONFLICT).

    Otherwise returns `direction`, the five row lists (`supported`, `conditional` as `{id, unmet}`, `not_applicable`, `blocked`, `not_offered`),
    `decision` ("proceed" when a row is supported or conditional, else "no_modality_fit" - a positive finding) and `audit`.
    """
    facts = facts or {}
    chosen = set(mech_set)
    unknown = chosen - set(CLASSES)
    if unknown:
        raise ValueError(f"unknown mechanism class: {sorted(unknown)}")
    if not chosen:
        return {"decision": "abstain", "code": "MECHANISM_UNKNOWN"}
    if spans_opposite_directions(chosen):
        return {"decision": "abstain", "code": "MECHANISM_CONFLICT"}
    out: dict[str, Any] = {
        "direction": direction_of(chosen),
        "supported": [],
        "conditional": [],
        "not_applicable": [],
        "blocked": [],
        "not_offered": [],
        "audit": [],
    }
    for row in ROWS:
        line = row_outcome(row, chosen, facts)
        out["audit"].append(line)
        if line["outcome"] == "conditional":
            out["conditional"].append({"id": row, "unmet": line["unmet"]})
        else:
            out[line["outcome"]].append(row)
    out["decision"] = "proceed" if (out["supported"] or out["conditional"]) else "no_modality_fit"
    return out


def considered_rows(mech_set: Iterable[str]) -> list[str]:
    """Rows that every class in the set indicates (before any condition): the rows 9b may build reach cells for."""
    chosen = set(mech_set)
    return [row for row in ROWS if chosen and {TABLE[row][c] for c in chosen} == {"+"}]


def all_sets() -> Iterator[frozenset[str]]:
    """All 8 subsets of the three classes, the empty set first."""
    for size in range(len(CLASSES) + 1):
        for combo in combinations(CLASSES, size):
            yield frozenset(combo)


def check_invariants() -> int:
    """S09 acceptance test AT1 (part): the safety invariants over all 8 subsets with every condition true. Returns the number of subsets checked.

    I1 no offered row is blocked; I2 a LoF-only set blocks both reduction rows and offers neither; I3 a GoF or DN only set blocks both
    augmentation rows and offers neither; I4 a set with LoF and another class abstains; I5 adding a class never unblocks a row and never adds
    a supported row (monotonicity).
    """
    every_true = {name: True for names in CONDITIONS.values() for name in names}
    results = {chosen: fit(chosen, every_true) for chosen in all_sets()}
    for chosen, res in results.items():
        if not chosen:
            assert res["code"] == "MECHANISM_UNKNOWN"
        elif "LoF" in chosen and chosen & {"GoF", "DN"}:
            assert res["decision"] == "abstain" and res["code"] == "MECHANISM_CONFLICT", chosen
        else:
            offered = set(res["supported"]) | {c["id"] for c in res["conditional"]}
            assert not offered & set(res["blocked"]), chosen
            if chosen == {"LoF"}:
                assert {"allele_selective_reduction", "total_reduction"} <= set(res["blocked"]), chosen
                assert not offered & {"allele_selective_reduction", "total_reduction"}, chosen
            if chosen <= {"GoF", "DN"}:
                assert {"augment_or_replace", "potentiate_correct_readthrough"} <= set(res["blocked"]), chosen
                assert not offered & {"augment_or_replace", "potentiate_correct_readthrough"}, chosen
    for small in results:
        for big in results:
            if small and big and small <= big and results[small]["decision"] != "abstain" and results[big]["decision"] != "abstain":
                assert set(results[small]["blocked"]) <= set(results[big]["blocked"]), (small, big)
                assert set(results[big]["supported"]) <= set(results[small]["supported"]), (small, big)
    return len(results)
