"""genoarch_svcnv: S20 structural variant and copy-number analysis, offline and deterministic (research use only).

Calls are imported, never made: the package parses call tables (VCF-SV-like text and BED-like or TSV copy-number tables), merges calls from several callers,
finds gene and
exon overlap against an injected gene table, joins injected dosage, frequency and recurrent-region replay tables, scores the published rubric at the nominal
call and the
breakpoint corners, abstains when the class is not stable, lists per-call evidence, and ships a synthetic evaluation harness skeleton. Every shipped table
and example is
SYNTHETIC. See the README for what is built, what is not and what is UNVERIFIED.
"""

from ._version import __version__
from .abstain import make_abstention, to_platform
from .bins import class_bin, direction, size_bin, stratum
from .constants import CODE_REASONS, LABEL, RULESET, RUO_NOTICE
from .dosage import (
    AsOfRefused,
    DosageSnapshot,
    RecurrentTable,
    SnapshotRef,
    TableError,
    dosage_flags,
    load_dosage_snapshot,
    resolve_snapshot,
)
from .freq import ReplayFrequencySource, frequency_state
from .genes import GeneTable, GeneTableError, gene_part
from .inputs import InputError, S02Sex, S20Input
from .licence import licence_gate
from .merge import event_id, merge_calls
from .models import Event, ParseResult, SvCall
from .parse_cnv import parse_cnv_table
from .parse_vcf import parse_sv_vcf
from .pipeline import analyse, event_score, sv_ingest
from .rubric import points_to, score, score_event, tier

__all__ = [
    "CODE_REASONS",
    "LABEL",
    "RULESET",
    "RUO_NOTICE",
    "AsOfRefused",
    "DosageSnapshot",
    "Event",
    "GeneTable",
    "GeneTableError",
    "InputError",
    "ParseResult",
    "RecurrentTable",
    "ReplayFrequencySource",
    "S02Sex",
    "S20Input",
    "SnapshotRef",
    "SvCall",
    "TableError",
    "__version__",
    "analyse",
    "class_bin",
    "direction",
    "dosage_flags",
    "event_id",
    "event_score",
    "frequency_state",
    "gene_part",
    "licence_gate",
    "load_dosage_snapshot",
    "make_abstention",
    "merge_calls",
    "parse_cnv_table",
    "parse_sv_vcf",
    "points_to",
    "resolve_snapshot",
    "score",
    "score_event",
    "size_bin",
    "stratum",
    "sv_ingest",
    "tier",
    "to_platform",
]
