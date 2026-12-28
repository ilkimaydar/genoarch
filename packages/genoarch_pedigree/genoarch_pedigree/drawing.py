"""Drawing data for the case board (no graphics): nodes, couples and edges as plain JSON that a front end can render.

SI1 gives the case board a pedigree table (id, father, mother, sex, affected; states empty, rows, inconsistent) and no drawing format, so the shape below
is this package's own (UNVERIFIED against any front end). Positions are integers: `generation` is the row (founders 0, partners aligned to the later of
the two) and `order` the place within the row, so the front end decides pixels. Symbols follow the usual pedigree convention (square male, circle
female, diamond unknown),
written from memory and UNVERIFIED against a nomenclature paper. Genotype labels are added only when the caller passes them, because they are relatives'
genetic data (S16 section 12). Research use only.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional

from .model import Check, Pedigree
from .validate import ancestors

SCHEMA_DRAW = "udp.s16.draw/1"  # package pick
SYMBOL = {"M": "square", "F": "circle", "U": "diamond"}
AFFECTED = {"A": "affected", "N": "unaffected", "?": "unknown"}
SEX = {"M": "M", "F": "F", "U": "unknown"}  # the CaseSpec Member vocabulary, so the table view and the drawing share names


def _generations(pedigree: Pedigree) -> tuple[dict[str, int], bool]:
    """Generation of each person: one more than the later parent, partners lifted to the same row. The bool is False when the rows did not settle (a cycle)."""
    by = pedigree.by_id()
    gen = {p.id: 0 for p in pedigree.persons}
    for _ in range(len(gen) + 2):
        changed = False
        for p in pedigree.persons:
            parents = [x for x in (p.father, p.mother) if x in by]
            if parents:
                want = max(gen[x] for x in parents) + 1
                if gen[p.id] < want:
                    gen[p.id], changed = want, True
            if p.father in by and p.mother in by:
                top = max(gen[p.father], gen[p.mother])  # type: ignore[index]
                for x in (p.father, p.mother):
                    if gen[x] < top:  # type: ignore[index]
                        gen[x], changed = top, True  # type: ignore[index]
        if not changed:
            return gen, True
    return gen, False


def pedigree_drawing(
    pedigree: Pedigree, genotypes: Optional[Mapping[str, str]] = None, *, checks: Sequence[Check] = (), synthetic: bool = False
) -> dict[str, Any]:
    """Nodes, couples and edges of one pedigree. `checks` (from the validator) decide the table state: empty, rows, or inconsistent when any is an error."""
    by = pedigree.by_id()
    gen, settled = _generations(pedigree)
    order: dict[str, int] = {}
    for level in sorted(set(gen.values())):
        members = [p for p in pedigree.persons if gen[p.id] == level]
        members.sort(key=lambda p: (min((order.get(x, -1) for x in (p.father, p.mother) if x in by), default=-1), pedigree.ids().index(p.id)))
        for place, p in enumerate(members):
            order[p.id] = place
    couple_keys = sorted({(p.father, p.mother) for p in pedigree.persons if p.father or p.mother}, key=lambda k: (k[0] or "", k[1] or ""))
    couples, edges = [], []
    for number, (father, mother) in enumerate(couple_keys, 1):
        cid = f"C{number}"
        consanguineous = bool(father in by and mother in by and (ancestors(by, father) | {father}) & (ancestors(by, mother) | {mother}))  # type: ignore[arg-type]
        children = [p.id for p in pedigree.persons if (p.father, p.mother) == (father, mother)]
        couples.append({"id": cid, "father": father, "mother": mother, "children": children, "consanguineous": consanguineous})
        if father and mother:
            edges.append({"kind": "partner", "from": father, "to": mother, "couple": cid})
        edges += [{"kind": "child", "from": cid, "to": child} for child in children]
    twins = sorted({tuple(sorted((p.id, p.mz_twin_of))) for p in pedigree.persons if p.mz_twin_of in by})  # type: ignore[type-var]
    edges += [{"kind": "mz_twin", "from": a, "to": b} for a, b in twins]
    nodes = []
    for p in pedigree.persons:
        node: dict[str, Any] = {"id": p.id, "sex": SEX[p.sex], "symbol": SYMBOL[p.sex], "affected": AFFECTED[p.status], "proband": p.id == pedigree.proband,
                                "generation": gen[p.id], "order": order[p.id], "x": order[p.id], "y": gen[p.id]}
        if genotypes is not None and p.id in genotypes:
            node["genotype"] = genotypes[p.id]
        nodes.append(node)
    table = [{"id": p.id, "father": p.father, "mother": p.mother, "sex": SEX[p.sex], "affected": AFFECTED[p.status]} for p in pedigree.persons]
    state = "empty" if not pedigree.persons else ("inconsistent" if not settled or any(c.severity == "error" for c in checks) else "rows")
    return {"schema": SCHEMA_DRAW, "research_use_only": True, "synthetic": synthetic, "state": state, "family_id": pedigree.family_id, "nodes": nodes,
            "couples": couples, "edges": edges, "table": table}


__all__ = ["SCHEMA_DRAW", "pedigree_drawing"]
