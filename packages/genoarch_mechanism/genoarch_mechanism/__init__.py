"""genoarch_mechanism: Step 6 of the Undiagnosed Disease Platform, mechanism and functional evidence (S06), research use only.

    from genoarch_mechanism import S06Input, RunContext, run_s06

The package builds the S06 contract (section 2), four evidence families (expression, network, organism, variant effect) read through injected replay
fixtures, per-family log-likelihood ratios from calibration tables, the verdict rules of section 4.6, and abstention with a reason and a way to resolve it
(section 5). It reads no network and no clock of its own. Nothing here is a diagnosis, a clinical classification or advice.
"""

from __future__ import annotations

from ._version import __version__
from .affected import AffectedSet, map_affected
from .calibration import CalibrationTables, ModuleTable, conformal_threshold, fit_bin_table
from .engine import CalibrationNotAdmissible, output_digest, run_s06
from .models import S06Input, S06Output, to_jsonable
from .modules import RunContext
from .reference import ReferenceBundle, load_bundle

__all__ = [
    "AffectedSet",
    "CalibrationNotAdmissible",
    "CalibrationTables",
    "ModuleTable",
    "ReferenceBundle",
    "RunContext",
    "S06Input",
    "S06Output",
    "__version__",
    "conformal_threshold",
    "fit_bin_table",
    "load_bundle",
    "map_affected",
    "output_digest",
    "run_s06",
    "to_jsonable",
]
