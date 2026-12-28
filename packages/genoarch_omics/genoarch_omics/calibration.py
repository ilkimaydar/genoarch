"""Injected calibration tables for S07 (research use only).

S07 section 5: cells are lane x mechanism x tissue (x S04 bin for splicing). Two quantities per cell are calibrated here, as counts that give
one-sided 90% Clopper-Pearson bounds: `p_sig` (known-causal pairs showing the signature, `xs` of `ns`) and `f` (hits among non-causal
variant-bearing candidates, `xf` of `nf`). A third map takes model power to a lower bound of calibrated power (injected-effect calibration).

This module holds the shapes and the rules that use them. It ships no real calibration: at release no cell is calibrated (S07 section 5), so
the default table is empty and the engine corroborates only. The tables used in the tests and the example are SYNTHETIC and say so.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .rules import N_MIN

Prob = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class PowerStep(_Strict):
    """One step of the model-power to calibrated-power map: model power at or above `min_model_power` has the calibrated lower bound."""

    min_model_power: Prob
    calibrated_lower: Prob


class CalibrationCell(_Strict):
    """Counts for one cell. `sources_published_at` is the latest publication date among the source cohorts (S07 section 6); None means undatable."""

    cell_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_|.-]{3,96}$")]
    xs: Annotated[int, Field(ge=0)]
    ns: Annotated[int, Field(ge=1)]
    xf: Annotated[int, Field(ge=0)]
    nf: Annotated[int, Field(ge=1)]
    sources_published_at: Optional[date] = None
    # SYNTHETIC stand-in for lanes that have no closed-form power model in S07 section 4 (splicing, protein, metabolite): the worked example
    # fixes the calibrated power of its splicing hit at 0.93 ("junction coverage adequate").
    power_cal_lo_fixed: Optional[Prob] = None

    @model_validator(mode="after")
    def _counts_consistent(self) -> "CalibrationCell":
        if self.xs > self.ns or self.xf > self.nf:
            raise ValueError("a count exceeds its total")
        return self


class CalibrationTable(_Strict):
    """A versioned set of cells, the model-power map, and the release flag. `released=False` means no cell counts as calibrated."""

    version: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,64}$")]
    released: bool
    power_steps: list[PowerStep] = Field(default_factory=list)
    cells: list[CalibrationCell] = Field(default_factory=list)
    n_min: Annotated[int, Field(ge=1)] = N_MIN

    @model_validator(mode="after")
    def _unique_cells(self) -> "CalibrationTable":
        ids = [cell.cell_id for cell in self.cells]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate cell ids")
        return self

    @classmethod
    def empty(cls) -> "CalibrationTable":
        """The state at release (S07 section 5): no cell, no power map, nothing calibrated."""
        return cls(version="none", released=False)

    def cell(self, cell_id: str) -> Optional[CalibrationCell]:
        for cell in self.cells:
            if cell.cell_id == cell_id:
                return cell
        return None

    def power_cal_lo(self, model_power: float) -> Optional[float]:
        """The calibrated lower bound of power for a model power, or None when the table has no power map."""
        if not self.power_steps:
            return None
        for step in sorted(self.power_steps, key=lambda s: -s.min_model_power):
            if model_power >= step.min_model_power:
                return step.calibrated_lower
        return 0.0

    def assess(self, cell_id: str, asof: date) -> "CellAssessment":
        """Whether a cell exists, whether its counts may be used as of the date, and whether it counts as calibrated (S07 sections 5 and 6)."""
        cell = self.cell(cell_id)
        if cell is None:
            return CellAssessment(None, False, False, "no_cell")
        if cell.sources_published_at is None:
            return CellAssessment(cell, False, False, "cell_sources_undatable")
        if cell.sources_published_at > asof:
            return CellAssessment(cell, False, False, "cell_sources_after_asof")
        if not self.released:
            return CellAssessment(cell, True, False, "release_flag_off")
        if cell.ns < self.n_min or cell.nf < self.n_min:
            return CellAssessment(cell, True, False, "cell_below_n_min")
        return CellAssessment(cell, True, True, "calibrated")


@dataclass(frozen=True)
class CellAssessment:
    """`counts_available`: the cell's counts may be used (it exists and its sources are dated on or before the as-of date)."""

    cell: Optional[CalibrationCell]
    counts_available: bool
    calibrated: bool
    why: str
