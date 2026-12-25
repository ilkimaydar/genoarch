"""Geometry on C-alpha tables: spatial windows, window-mean pLDDT and lDDT-C-alpha (backlog task 5), pure functions, SYNTHETIC coordinates only.

Window (spec section 5, C1): the residue's spatial neighbourhood, 10 angstrom by default and tunable. The calibrator artefact states the radius it was
fitted with and the pipeline uses that one.

lDDT-C-alpha: the superposition-free local distance difference test. The definition below is the published one as the author remembers it (inclusion
radius 15 angstrom, tolerance thresholds 0.5, 1, 2 and 4 angstrom, the score of a residue is the fraction of its reference neighbours whose distance
is kept, averaged over the four thresholds). The original paper was not read in this session, so the exact parameters and the treatment of missing
residues are UNVERIFIED; a residue or neighbour missing from the model counts as a distance not kept. Scores are fractions between 0 and 1, so the
spec's "at least 70" is tau = 0.7.
"""

import math
from collections.abc import Iterable, Sequence
from datetime import date

from .contract import Base
from .evidence import CaAtom, CaTable

LDDT_INCLUSION_RADIUS = 15.0
LDDT_THRESHOLDS = (0.5, 1.0, 2.0, 4.0)


def distance(a: CaAtom, b: CaAtom) -> float:
    """Euclidean distance between two C-alpha atoms."""
    return math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2)


def window_positions(table: CaTable, position: int, radius: float) -> list[int]:
    """Positions whose C-alpha lies within `radius` of the C-alpha at `position`, the position itself included, ascending. Empty when absent."""
    centre = table.by_position().get(position)
    if centre is None:
        return []
    return [a.position for a in table.atoms if distance(centre, a) <= radius]


def window_mean_plddt(table: CaTable, position: int, radius: float) -> float | None:
    """Mean pLDDT over the window; None when the position is absent or any atom of the window has no pLDDT (fail closed)."""
    members = window_positions(table, position, radius)
    if not members:
        return None
    by_pos = table.by_position()
    values = [by_pos[p].plddt for p in members]
    if any(v is None for v in values):
        return None
    return math.fsum(v for v in values if v is not None) / len(values)


def lddt_ca(
    reference: CaTable,
    model: CaTable,
    positions: Iterable[int] | None = None,
    *,
    inclusion_radius: float = LDDT_INCLUSION_RADIUS,
    thresholds: Sequence[float] = LDDT_THRESHOLDS,
) -> dict[int, float]:
    """Per-residue lDDT-C-alpha of `model` against `reference` for the reference positions in `positions` (default: all of them).

    A reference residue with no reference neighbour inside the radius has no defined score and is left out of the result.
    """
    ref = reference.atoms
    mod = model.by_position()
    wanted = set(positions) if positions is not None else None
    out: dict[int, float] = {}
    for i in ref:
        if wanted is not None and i.position not in wanted:
            continue
        neighbours = [j for j in ref if j.position != i.position and distance(i, j) <= inclusion_radius]
        if not neighbours:
            continue
        mi = mod.get(i.position)
        kept = 0
        for j in neighbours:
            mj = mod.get(j.position)
            if mi is None or mj is None:
                continue
            diff = abs(distance(i, j) - distance(mi, mj))
            kept += sum(1 for t in thresholds if diff < t)
        out[i.position] = kept / (len(thresholds) * len(neighbours))
    return out


class PairResidue(Base):
    """One residue of a model-against-experiment pair, the row a calibration set is built from."""

    position: int
    window_plddt: float
    lddt: float
    y: int  # 1 when the per-residue lDDT-C-alpha is at least tau


class PairRecord(Base):
    """A model-against-experiment pair with the dates that decide the loose and the strict set (spec section 5, C1)."""

    pair_id: str
    pdb_released: date
    model_created: date
    residues: list[PairResidue]


def build_pair(pair_id: str, reference: CaTable, model: CaTable, pdb_released: date, model_created: date, *, tau: float, radius: float) -> PairRecord:
    """Pair an experimental C-alpha table with a model table: per residue, the model's window-mean pLDDT and whether lDDT-C-alpha reaches `tau`.

    Residues without a reference score or without a window-mean pLDDT are skipped. Numbering must already agree (a mapping step comes first).
    """
    scores = lddt_ca(reference, model)
    rows = []
    for position in sorted(scores):
        wm = window_mean_plddt(model, position, radius)
        if wm is None:
            continue
        rows.append(PairResidue(position=position, window_plddt=wm, lddt=scores[position], y=1 if scores[position] >= tau else 0))
    return PairRecord(pair_id=pair_id, pdb_released=pdb_released, model_created=model_created, residues=rows)


def split_loose_strict(pairs: Sequence[PairRecord], training_cutoff: date) -> tuple[list[PairRecord], list[PairRecord]]:
    """The loose set (experimental entry released after the predictor's training cutoff) and the strict set (released after the model was created).

    The strict set is contained in the loose one only when the model was created after the cutoff, which holds for every model made after training.
    The gap between the two estimates leakage (spec section 5).
    """
    loose = [p for p in pairs if p.pdb_released > training_cutoff]
    strict = [p for p in pairs if p.pdb_released > p.model_created]
    return loose, strict
