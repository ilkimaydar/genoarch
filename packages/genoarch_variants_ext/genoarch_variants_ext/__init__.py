"""genoarch_variants_ext: the ingestion leftovers of Step 2 (R13-11), built on `genoarch_variants` by import.

Tasks and where they live (IDs are the plan's): SB1-01 `amend`, SB1-06 `registry`, SB1-09 `ingest`, SB1-10 `lens`, SB1-11 `exon_pin`, SB1-15 `consumers`,
S02 T-04 `panel`, T-07 `liftover`, T-13 `sealed`, T-15 `companion`. SB1-07 (pointer handles, drop test) was built in R12 in `genoarch_variants` and
is not repeated.

Every output built under a choice that the owner has not yet made carries `DEFAULT_ASSUMED:<decision id>`; see `assumptions`. Research use only;
synthetic inputs only.
"""

from __future__ import annotations

from ._common import IngestError, dump, norm_contig, normalise_build_label, s02_build_label
from ._version import __version__
from .amend import CallableHandle, amend_report, apply_denovo, attach_callable, denovo_mapping, exon_pin_resource_row
from .assumptions import DECISIONS, DEFAULT_ASSUMED, DEFAULTS, SYNTHETIC_NOTICE, Assumptions, label
from .companion import check_isolation, docker_run_argv, route, run_job
from .consumers import feeds_s02_from_ledger, next_evidence_from_lenses, s17_coverage_rows, s17_coverage_source, s19_request_code
from .exon_pin import PinnedExonTable, lens_from_named_counts, pin_exon_table, published_bed
from .ingest import SeenMap, ingest
from .ledger import ledger_as_of, link_source, to_prior_test, validate_thin_ledger
from .lens import abstentions_from_feeds, gene_level_lenses
from .liftover import flip_gt, lift_one, lift_variants, parse_chains, select_chain
from .liftover import policy as lift_policy
from .panel import build_panel_report, choose_eps0, discriminating_sites, hits_per_assay, simulate_valid_files
from .registry import attach_recommendations, load_registry, recommend
from .sealed import intersect_with_feed, open_sealed, seal

__all__ = [
    "DECISIONS",
    "DEFAULTS",
    "DEFAULT_ASSUMED",
    "SYNTHETIC_NOTICE",
    "Assumptions",
    "CallableHandle",
    "IngestError",
    "PinnedExonTable",
    "SeenMap",
    "__version__",
    "abstentions_from_feeds",
    "amend_report",
    "apply_denovo",
    "attach_callable",
    "attach_recommendations",
    "build_panel_report",
    "check_isolation",
    "choose_eps0",
    "denovo_mapping",
    "discriminating_sites",
    "docker_run_argv",
    "dump",
    "exon_pin_resource_row",
    "feeds_s02_from_ledger",
    "flip_gt",
    "gene_level_lenses",
    "hits_per_assay",
    "ingest",
    "intersect_with_feed",
    "label",
    "ledger_as_of",
    "lens_from_named_counts",
    "lift_one",
    "lift_policy",
    "lift_variants",
    "link_source",
    "load_registry",
    "next_evidence_from_lenses",
    "norm_contig",
    "normalise_build_label",
    "open_sealed",
    "parse_chains",
    "pin_exon_table",
    "published_bed",
    "recommend",
    "route",
    "run_job",
    "s02_build_label",
    "s17_coverage_rows",
    "s17_coverage_source",
    "s19_request_code",
    "seal",
    "select_chain",
    "simulate_valid_files",
    "to_prior_test",
    "validate_thin_ledger",
]
