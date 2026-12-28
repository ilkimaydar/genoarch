"""genoarch_svcnv_ext: leftovers of S20 (structural variants, copy number, repeats) and SX3 (case lookup, limits view, hypothesis ledger), offline and
deterministic.

Research use only. Every task here was left out of the first build by the task selection rule (it carries an OWNER or LICENCE flag), so each is built
under the spec's
recommended default and its output says so: the label `DEFAULT_ASSUMED` with the decision id (`decisions.DecisionSettings.stamp`). Nothing here opens
a connection, runs a
tool, accepts terms or records a decision. Every shipped table and example is synthetic. See the README for what is built, what is not and what is UNVERIFIED.
"""

from ._version import __version__
from .constants import DEFAULT_ASSUMED, LABEL, NON_DEFAULT_ASSUMED, RUO_NOTICE, SYNTHETIC_NOTICE
from .contract_edits import (
    EVENT_ID_PATTERN,
    admits_variant_id,
    event_verdict,
    exclusion_reason,
    gate_suggested_evidence,
    read_resolves_with,
    relabel_hemizygous,
    s06_variant_entry,
)
from .corpus_store import StoreRead, build_corpus, read_store_cases, write_derived_index
from .decisions import DECISION_SPECS, DEFAULT_SETTINGS, DecisionSettings, stamp_output
from .gene_models import GeneModelBundle, nmd_effect, overlap_report, protein_coding_count, read_gene_models, section3_points
from .gnomad_sv import GnomadSvRegion, PrefetchResult, prefetch_frequencies, replay_fixture
from .licence import LicenceDenied, RouteVerdict, annotsv_e3_plan, require_licence, tool_route
from .registry_worker import ConnectorStatusSource, CtgovStudy, OpenFdaApplication, suggest_from_registry
from .repeats import RepeatLocus, assess_repeats, load_loci, parse_repeat_calls, repeat_status, str_distribution
from .scope import scan_object, scan_text
from .shared import a10_entries, closed_resolves_with, resolves_with_members, si1_message_rows
from .snapshots import SnapshotIndex, SnapshotRecord, take_snapshot, thin_gnomad_sv_sites
from .withdrawal import RETENTION_CLASSES, apply_withdrawal, retained_view, withdrawal_plan

__all__ = [
    "DECISION_SPECS",
    "DEFAULT_ASSUMED",
    "DEFAULT_SETTINGS",
    "EVENT_ID_PATTERN",
    "LABEL",
    "NON_DEFAULT_ASSUMED",
    "RETENTION_CLASSES",
    "RUO_NOTICE",
    "SYNTHETIC_NOTICE",
    "ConnectorStatusSource",
    "CtgovStudy",
    "DecisionSettings",
    "GeneModelBundle",
    "GnomadSvRegion",
    "LicenceDenied",
    "OpenFdaApplication",
    "PrefetchResult",
    "RepeatLocus",
    "RouteVerdict",
    "SnapshotIndex",
    "SnapshotRecord",
    "StoreRead",
    "__version__",
    "a10_entries",
    "admits_variant_id",
    "annotsv_e3_plan",
    "apply_withdrawal",
    "assess_repeats",
    "build_corpus",
    "closed_resolves_with",
    "event_verdict",
    "exclusion_reason",
    "gate_suggested_evidence",
    "load_loci",
    "nmd_effect",
    "overlap_report",
    "parse_repeat_calls",
    "prefetch_frequencies",
    "protein_coding_count",
    "read_gene_models",
    "read_resolves_with",
    "read_store_cases",
    "relabel_hemizygous",
    "repeat_status",
    "replay_fixture",
    "require_licence",
    "resolves_with_members",
    "retained_view",
    "s06_variant_entry",
    "scan_object",
    "scan_text",
    "section3_points",
    "si1_message_rows",
    "stamp_output",
    "str_distribution",
    "suggest_from_registry",
    "take_snapshot",
    "thin_gnomad_sv_sites",
    "tool_route",
    "withdrawal_plan",
    "write_derived_index",
]
