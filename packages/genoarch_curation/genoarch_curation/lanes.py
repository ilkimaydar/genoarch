"""The 4b licence lanes and the lane table (tasks SB4-03 gate and SB4-05 table).

A restricted splice source is admitted only when S04's `licence_mode` and S06's `operator_profile` both allow it (decision SB4-D2, default (a)).
The default sources follow SB4 section 3 and the reference fixture: SpliceAI is the only calibrated source (Walker's cut-offs, taken unchanged);
Pangolin is class C and outside `open_only` (conflict 2); AlphaGenome is a BLOCKER row in the licence register and enters in `byo` only.
`open_only` therefore admits no computational splice source, which is the published gap of decision SB4-D3 (a). The classes come from
`genoarch_resources.LicenceClass`; `check_against_register` compares them with the rows of a loaded register, so a change in the register is caught.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_resources import LicenceClass

from .vocab import LICENCE_MODES, OPERATOR_PROFILES


@dataclass(frozen=True)
class SourceSpec:
    """One splice-score source and the lane it may enter."""

    source: str
    resource_ids: Tuple[str, ...]  # rows of the licence register that describe it (L02B)
    licence_class: LicenceClass
    verdict: str  # the register verdict word: RESTRICTED, SHARE_ALIKE or BLOCKER
    calibrated: bool
    modes: Tuple[str, ...]  # S04 `licence_mode` values that admit it
    operator_profiles: Tuple[str, ...]  # S06 `operator_profile` values that admit it

    @property
    def platform_class(self) -> str:
        return self.licence_class.platform_class


DEFAULT_SOURCES: Mapping[str, SourceSpec] = {
    "spliceai": SourceSpec("spliceai", ("L02B-004",), LicenceClass.NONCOMMERCIAL_ONLY, "RESTRICTED", True, ("academic_nc", "byo"), ("non_commercial_org",)),
    "pangolin": SourceSpec("pangolin", ("L02B-006",), LicenceClass.OPEN_SHAREALIKE, "SHARE_ALIKE", False, ("academic_nc", "byo"), ("non_commercial_org",)),
    "alphagenome": SourceSpec("alphagenome", ("L02B-007", "L02B-008"), LicenceClass.NONCOMMERCIAL_ONLY, "BLOCKER", False, ("byo",), ("non_commercial_org",)),
}


def refusal_reason(spec: SourceSpec, licence_mode: str, operator_profile: str) -> Optional[str]:
    """None when the source is admitted, else `licence_mode` or `operator_profile` (the first gate that refuses it). Unknown values refuse."""
    if licence_mode not in LICENCE_MODES or licence_mode not in spec.modes:
        return "licence_mode"
    if operator_profile not in OPERATOR_PROFILES or operator_profile not in spec.operator_profiles:
        return "operator_profile"
    return None


def admitted_sources(sources: Mapping[str, SourceSpec], licence_mode: str, operator_profile: str) -> List[str]:
    """Sorted names of the sources admitted for a mode and an operator profile."""
    return sorted(name for name, spec in sources.items() if refusal_reason(spec, licence_mode, operator_profile) is None)


def lane_table(sources: Mapping[str, SourceSpec], operator_profile: str, *, run_mode: Optional[str] = None) -> Dict[str, Any]:
    """The lane table of a run: for each licence mode, the admitted and the refused sources (with the gate that refused each) and the licence classes.

    It lists all three modes, so a reader sees what a change of mode would admit; `run_mode` marks the mode of this run.
    """
    rows = []
    for mode in LICENCE_MODES:
        refused = []
        for name in sorted(sources):
            why = refusal_reason(sources[name], mode, operator_profile)
            if why is not None:
                refused.append({"source": name, "gate": why})
        rows.append({"licence_mode": mode, "admitted": admitted_sources(sources, mode, operator_profile), "refused": refused})
    return {
        "operator_profile": operator_profile,
        "run_mode": run_mode,
        "rows": rows,
        "sources": [
            {
                "source": n,
                "licence_class": sources[n].platform_class,
                "verdict": sources[n].verdict,
                "calibrated": sources[n].calibrated,
                "resource_ids": list(sources[n].resource_ids),
            }
            for n in sorted(sources)
        ],
    }


def check_against_register(register: Any, sources: Mapping[str, SourceSpec] = DEFAULT_SOURCES) -> List[str]:
    """Differences between the lane sources and the rows of a `genoarch_resources.Register`: one line per difference, an empty list when none.

    A row that the register lacks, or whose platform class letter differs from the class of the lane source, is reported. For a source with several
    rows the strictest letter (D, then C, then B, then A) must equal the lane's class. Nothing is changed.
    """
    order = {"A": 0, "B": 1, "C": 2, "D": 3, "U": 4}
    problems: List[str] = []
    for name in sorted(sources):
        spec = sources[name]
        letters = []
        for rid in spec.resource_ids:
            row = register.get(rid)
            if row is None:
                problems.append(f"{name}: register row {rid} is missing")
            else:
                letters.append(row.platform_class)
        if letters and max(letters, key=lambda x: order[x]) != spec.platform_class:
            problems.append(f"{name}: lane class {spec.platform_class} differs from the register ({','.join(letters)})")
    return problems
