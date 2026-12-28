"""Genoarch Step 10: structure and binding site, offline logic on supplied evidence (research use only).

Retrieval-first structure selection (experimental before predicted), residue mapping from a supplied table, ranked binding-site tables from supplied
pocket records, a calibrated structural-confidence gate with a named stop and the evidence that would resolve it, and provenance. No prediction, no
service call and no real coordinates: every example is SYNTHETIC. A structural result is a hypothesis about geometry, never evidence of binding,
mechanism or diagnosis.
"""

from ._version import __version__
from .asof import afdb_asof_exact, pdb_released_by, pdb_revised_after_asof, predictor_postdates_asof, training_cutoff
from .calibration import Bin, Calibrator, CalibratorRegistry, Stratum, conformal_lower, fit_c1, fit_isotonic, interpolate
from .confidence import C1Result, compute_c1
from .config import DEFAULT_CONFIG, NOTICE, S10Config
from .contract import Gate, NextEvidence, Provenance, ResidueContext, ResidueQuery, S10Input, S10Output, Site, StructureRecord, Target, UserStructure, schemas
from .evidence import CaTable, NotSyntheticError, S10Evidence, format_ca_tsv, parse_ca_tsv
from .gate import make_gate, variant_label
from .geometry import build_pair, lddt_ca, split_loose_strict, window_mean_plddt, window_positions
from .harness import LoadedCase, golden_text, load_case, run_case, selfcheck
from .licence import consumer_denial, may_persist
from .lint import lint_message
from .pipeline import S10Result, run_s10
from .provenance import build_pins, build_provenance, record_events
from .select import Selection, select_structure
from .sites import rank_sites, reaches_threshold
from .stagebridge import to_stage_results

__all__ = [
    "NOTICE",
    "Bin",
    "C1Result",
    "CaTable",
    "Calibrator",
    "CalibratorRegistry",
    "DEFAULT_CONFIG",
    "Gate",
    "LoadedCase",
    "NextEvidence",
    "NotSyntheticError",
    "Provenance",
    "ResidueContext",
    "ResidueQuery",
    "S10Config",
    "S10Evidence",
    "S10Input",
    "S10Output",
    "S10Result",
    "Selection",
    "Site",
    "Stratum",
    "StructureRecord",
    "Target",
    "UserStructure",
    "__version__",
    "afdb_asof_exact",
    "build_pair",
    "build_pins",
    "build_provenance",
    "compute_c1",
    "conformal_lower",
    "consumer_denial",
    "fit_c1",
    "fit_isotonic",
    "format_ca_tsv",
    "golden_text",
    "interpolate",
    "lddt_ca",
    "lint_message",
    "load_case",
    "make_gate",
    "may_persist",
    "parse_ca_tsv",
    "pdb_released_by",
    "pdb_revised_after_asof",
    "predictor_postdates_asof",
    "rank_sites",
    "reaches_threshold",
    "record_events",
    "run_case",
    "run_s10",
    "schemas",
    "select_structure",
    "selfcheck",
    "split_loose_strict",
    "to_stage_results",
    "training_cutoff",
    "variant_label",
    "window_mean_plddt",
    "window_positions",
]
