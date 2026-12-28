"""genoarch_annotate: Step 3 (S03) annotation and inheritance filtering, with sub-steps 3b (HGVS validation and local allele register) and 3c (virtual
gene-panel tiering).

Research use only. Nothing here is a diagnosis or clinical advice. Every example and fixture in this package is SYNTHETIC. No network, no clock, no randomness.
"""

from ._version import __version__
from .annotate import AnnotationField, is_pinned, stars_from_review_status
from .codes import (
    CHECK_STATUSES,
    EXCLUSION_REASONS,
    FREQ_STATES,
    HGVS_CODES,
    MODEL_NAMES,
    RUO_NOTICE,
    S03_ABSTENTION_CODES,
)
from .freq import (
    FreqResult,
    an_required,
    calibrate_stratum,
    choose_threshold,
    classify,
    controls_needed,
    crc_lambda_hat,
    crc_max_misses,
    lower_bound,
    max_credible_af,
    upper_bound,
)
from .hgvs3b import HgvsError, LaneNotBuilt, Reference, analyse, build_register, parse_hgvs, run_3b
from .inheritance import Call, ModelVariant, call_genotype, infer_models, unconfirmed_views
from .inputs import Params, S02Genotype, S02Variant, S03Input, S03InputError
from .panels3c import PanelInputError, case_from_s03, panel_from_four_c, run_3c, snapshot_digest, snapshot_gate
from .pedigree import Pedigree, Person, parse_pedigree
from .pipeline import Sources, run_s03
from .sources import ReplaySource, SourceUnavailable, load_fixture, resolve_release, vep_region_line, vep_request

__all__ = [
    "__version__",
    "AnnotationField",
    "CHECK_STATUSES",
    "Call",
    "EXCLUSION_REASONS",
    "FREQ_STATES",
    "FreqResult",
    "HgvsError",
    "HGVS_CODES",
    "LaneNotBuilt",
    "MODEL_NAMES",
    "ModelVariant",
    "PanelInputError",
    "Params",
    "Pedigree",
    "Person",
    "RUO_NOTICE",
    "Reference",
    "ReplaySource",
    "S02Genotype",
    "S02Variant",
    "S03Input",
    "S03InputError",
    "S03_ABSTENTION_CODES",
    "SourceUnavailable",
    "Sources",
    "an_required",
    "analyse",
    "build_register",
    "calibrate_stratum",
    "call_genotype",
    "case_from_s03",
    "choose_threshold",
    "classify",
    "controls_needed",
    "crc_lambda_hat",
    "crc_max_misses",
    "infer_models",
    "is_pinned",
    "load_fixture",
    "lower_bound",
    "max_credible_af",
    "panel_from_four_c",
    "parse_hgvs",
    "parse_pedigree",
    "resolve_release",
    "run_3b",
    "run_3c",
    "run_s03",
    "snapshot_digest",
    "snapshot_gate",
    "stars_from_review_status",
    "unconfirmed_views",
    "upper_bound",
    "vep_region_line",
    "vep_request",
]
