"""Numbers as Measured values and the stage-to-report word tables that need a pick (IFC02 adapter AD09; theme TH23; rows IF02-029, IF02-032).

S17 treats an unprovenanced number as a reason to stop assembly. A number from a stage is wrapped as `{value, unit, prov, label}` with provenance ids in the
report's own form (`prov_event:N`) and one of the five labels that the report and the dossier share. The label for an S05 posterior is `calibrated_marginal`,
and `uncalibrated` when the gate withheld the answer because the calibration was void (an IFC02 pick, DEFAULT_ASSUMED TH23).
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional, Union

from genoarch_dossier.constants import MEASURE_LABELS
from genoarch_report.model import Measured
from pydantic import ValidationError

from .codes import HandoffRefusal
from .picks import DEFAULT_PICKS, Picks, default_assumed
from .provenance import prov_seq


def measured(value: Optional[Union[int, float]], unit: str, prov: Iterable[Any], label: str) -> Measured:
    """A number wrapped for the report. Refused when the label is not one of the five, when no provenance id is given, or when the value is not a number."""
    seqs = [prov_seq(ref) for ref in prov]
    if label not in MEASURE_LABELS or not seqs:
        raise HandoffRefusal("HR-MEASURED")
    try:
        return Measured(value=value, unit=unit, prov=[f"prov_event:{seq}" for seq in seqs], label=label)
    except ValidationError:
        raise HandoffRefusal("HR-MEASURED") from None


@default_assumed("TH23")
def s05_posterior(hypothesis: Any, gate: Any, prov: Iterable[Any], picks: Picks = DEFAULT_PICKS) -> Measured:
    """The posterior of an S05 hypothesis as a Measured probability. DEFAULT_ASSUMED TH23."""
    value = hypothesis.get("posterior") if isinstance(hypothesis, Mapping) else getattr(hypothesis, "posterior", None)
    withheld = gate.get("withheld_because") if isinstance(gate, Mapping) else getattr(gate, "withheld_because", None)
    label = picks.measured_label_void if withheld == "calibration_void" else picks.measured_label_default
    return measured(value, "probability", prov, label)


__all__ = ["measured", "s05_posterior"]
