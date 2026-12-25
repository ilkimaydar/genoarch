"""C1, structural confidence at the residues of interest (spec section 5), applied with a supplied calibrator artefact.

For each residue of interest: the window is its spatial neighbourhood in the model; the window-mean pLDDT picks a band and an isotonic estimate
`p`; the band, the predictor and the short-sequence flag pick a stratum whose conformal scores give the lower bound `p_lower` at the user's alpha.
Over several residues the report keeps the smallest `p` and the smallest `p_lower` (the gate must hold at every residue of interest; taking the
minimum is a package pick, and no correction for several residues is applied: UNVERIFIED, listed in the README).

PAE across the site is named in the spec's estimand but the spec gives no rule for using it, so it is not used.
If any residue lacks a window-mean pLDDT, a calibrator, a band or a stratum, `p` and `p_lower` are None and the gate stops: nothing is guessed.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from .calibration import Calibrator
from .config import S10Config
from .evidence import CaTable
from .geometry import window_mean_plddt, window_positions


def c1_stratum_key(predictor: str, band: str, short_sequence: bool) -> str:
    """The Mondrian stratum key of a C1 artefact: predictor, pLDDT band and the short-sequence flag."""
    return f"{predictor}|{band}|{'short' if short_sequence else 'long'}"


@dataclass(frozen=True)
class C1Residue:
    position: int
    window_size: int
    window_start: int | None
    window_end: int | None
    window_plddt: float | None
    band: str | None
    p: float | None
    p_lower: float | None

    def as_dict(self) -> dict:
        return {
            "position": self.position,
            "window_size": self.window_size,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "window_plddt": None if self.window_plddt is None else round(self.window_plddt, 4),
            "band": self.band,
            "p": None if self.p is None else round(self.p, 6),
            "p_lower": None if self.p_lower is None else round(self.p_lower, 6),
        }


@dataclass(frozen=True)
class C1Result:
    residues: tuple[C1Residue, ...]
    p: float | None
    p_lower: float | None
    calibration_id: str | None
    flags: tuple[str, ...]
    disordered: bool
    window_start: int | None
    window_end: int | None
    notes: tuple[str, ...] = field(default_factory=tuple)


def compute_c1(
    table: CaTable, positions: Sequence[int], calibrator: Calibrator | None, predictor: str, alpha: float, cfg: S10Config, sequence_length: int
) -> C1Result:
    """C1 over `positions` (UniProt numbering) in `table`; see the module note for what is None and why."""
    radius = calibrator.window_angstrom if calibrator is not None and calibrator.window_angstrom is not None else cfg.window_angstrom
    short = sequence_length < cfg.short_sequence_residues
    rows: list[C1Residue] = []
    notes: list[str] = []
    low_band = False
    disordered = False
    lo: int | None = None
    hi: int | None = None
    for position in sorted(set(positions)):
        members = window_positions(table, position, radius)
        wm = window_mean_plddt(table, position, radius)
        if members:
            lo = min(members) if lo is None else min(lo, min(members))
            hi = max(members) if hi is None else max(hi, max(members))
        band = None
        p = p_lo = None
        if wm is not None:
            if wm < cfg.disorder_plddt:
                disordered = True
            if calibrator is not None:
                found = calibrator.bin_of("plddt", wm)
                if found is not None:
                    band = found.name
                    low_band = low_band or found.low
                    p = calibrator.p_hat(predictor, wm)
                    if p is not None:
                        p_lo = calibrator.p_lower(c1_stratum_key(predictor, found.name, short), p, alpha)
                else:
                    notes.append(f"residue {position}: window-mean pLDDT {wm:.1f} lies outside the calibrator's bands")
        else:
            notes.append(f"residue {position}: no window-mean pLDDT (absent position or missing pLDDT in the window)")
        if calibrator is not None and p is not None and p_lo is None:
            notes.append(f"residue {position}: the calibrator has no stratum {c1_stratum_key(predictor, band or '?', short)}")
        rows.append(C1Residue(position, len(members), min(members) if members else None, max(members) if members else None, wm, band, p, p_lo))
    complete = bool(rows) and all(r.p is not None and r.p_lower is not None for r in rows)
    flags = []
    if short:
        flags.append("short_sequence")
    if low_band:
        flags.append("low_plddt_band")
    if disordered:
        flags.append("disordered_region")
    if calibrator is None:
        notes.append("no calibrator is registered for this predictor")
    return C1Result(
        residues=tuple(rows),
        p=min(r.p for r in rows if r.p is not None) if complete else None,
        p_lower=min(r.p_lower for r in rows if r.p_lower is not None) if complete else None,
        calibration_id=calibrator.calibration_id if calibrator is not None else None,
        flags=tuple(flags),
        disordered=disordered,
        window_start=lo,
        window_end=hi,
        notes=tuple(notes),
    )
