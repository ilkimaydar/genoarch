"""genoarch_omics: Step 7 multi-omics corroboration (S07) with sub-steps 7d (methylation episignatures) and 7e (long-read evidence), SB6.

Research use only. Nothing here gives clinical advice. A clean result counts against a candidate only when the assay had enough calibrated power;
otherwise the candidate keeps its evidence unchanged and the output says so. Every example is synthetic and says so.
"""

from ._version import __version__
from .calibration import CalibrationCell, CalibrationTable, CellAssessment, PowerStep
from .combine import Combination, combine_lanes, expected_information_gain, rank_order, update_posterior
from .engine import ASOF_CODE, POWER_CODE, REF_CODE, SWAP_CODE, EngineConfig, pin_id, run_s07
from .governance import PersistenceDecision, class_letter, effective_class, persistence_decision
from .longread import LongReadCase, phase_call, run_7e
from .longread import load_case as load_long_read_case
from .messages import lint_tree, lint_wording
from .methylation import (
    AsOfRefused,
    Methylation7dCase,
    RegistryError,
    Signature,
    SignatureRegistry,
    by_candidate,
    lane_verdict_from_7d,
    load_registry,
    run_7d,
)
from .methylation import load_case as load_methylation_case
from .models import BundleInvalid, Candidate, Lane, LaneRow, Reference, S07Input, SampleDescriptor, parse_model
from .outputs import AbstentionRecord, CandidateVerdict, LaneVerdict, NextEvidence, RiskLedger, S07Output
from .provenance import STAGE_NAME, emit_provenance
from .rules import make_cell_id, signature_status, strength_s07
from .shims import S05Hypothesis, S05Ranked, candidates_from_s05
from .stats import betainc, binom_cdf, binom_power_lower, cp_lower, cp_upper, entropy_bits, nb_cdf, nb_power_lower

__all__ = [
    "ASOF_CODE",
    "AbstentionRecord",
    "AsOfRefused",
    "BundleInvalid",
    "CalibrationCell",
    "CalibrationTable",
    "Candidate",
    "CandidateVerdict",
    "CellAssessment",
    "Combination",
    "EngineConfig",
    "Lane",
    "LaneRow",
    "LaneVerdict",
    "LongReadCase",
    "Methylation7dCase",
    "NextEvidence",
    "POWER_CODE",
    "PersistenceDecision",
    "PowerStep",
    "REF_CODE",
    "Reference",
    "RegistryError",
    "RiskLedger",
    "S05Hypothesis",
    "S05Ranked",
    "S07Input",
    "S07Output",
    "STAGE_NAME",
    "SWAP_CODE",
    "SampleDescriptor",
    "Signature",
    "SignatureRegistry",
    "__version__",
    "betainc",
    "binom_cdf",
    "binom_power_lower",
    "by_candidate",
    "candidates_from_s05",
    "class_letter",
    "combine_lanes",
    "cp_lower",
    "cp_upper",
    "effective_class",
    "emit_provenance",
    "entropy_bits",
    "expected_information_gain",
    "lane_verdict_from_7d",
    "lint_tree",
    "lint_wording",
    "load_long_read_case",
    "load_methylation_case",
    "load_registry",
    "make_cell_id",
    "nb_cdf",
    "nb_power_lower",
    "parse_model",
    "persistence_decision",
    "phase_call",
    "pin_id",
    "rank_order",
    "run_7d",
    "run_7e",
    "run_s07",
    "signature_status",
    "strength_s07",
    "update_posterior",
]
