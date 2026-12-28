"""genoarch_translation_ext: SB13 sub-steps 15h to 15m (and 15n) of the Step 15 translation package.

Builds the individualised-therapy pathway map (15h), the plausible-mechanism gap map (15i), trial-record normalisation (15j), prior-trial outcome and
stop-reason mining (15k), the dossier claim-traceability audit (15l), the tabular export adapters (15m) and the aggregate registry-extract intake (15n).
Offline, deterministic, synthetic examples only. Research use only: nothing here recommends a treatment; maps show documents and routes, not advice.
"""

from . import vocab
from .claims import AuditEnv, Citation, build_15l, epmc_to_citation, format_number, gate_audit, make_claim_record
from .contract import (
    BLOCKS,
    ClaimRecord,
    ExportRequest,
    S15hOutput,
    S15iOutput,
    S15jOutput,
    S15kOutput,
    S15lOutput,
    S15mOutput,
    S15nOutput,
)
from .export import DICT_VERSION, DICTIONARY, TABLES, ParquetUnavailable, export, parquet_available, read_tsv
from .extract import ExtractSchema, intake_extract
from .messages import ABSTENTIONS, FIXED, REFUSALS, RUO_NOTICE, abstention, refusal
from .pathways import RegisterError, build_15h, build_15i, gate_unsigned, route_person_question
from .pipeline import build_all, load_case, load_claims
from .shared import Refused, append_block_event, append_refusal, build_outbound, item_key, lint_block, mentions_variant, outbound_guard, prose_findings
from .shims import CaseView, DocRegister, RegTable, TrialSnapshot, Upstream, dossier_slots
from .trials import DEFAULT_LEXICONS, FetchFailed, Lexicons, TransientFetchError, TrialFetchCache, build_15j, build_15k, classify_reason, snapshot_from_cache

__version__ = "0.1.0"

__all__ = [
    "ABSTENTIONS", "AuditEnv", "BLOCKS", "CaseView", "Citation", "ClaimRecord", "DEFAULT_LEXICONS", "DICTIONARY", "DICT_VERSION", "DocRegister",
    "ExportRequest",
    "ExtractSchema", "FIXED", "FetchFailed", "Lexicons", "ParquetUnavailable", "REFUSALS", "RUO_NOTICE", "RegTable", "RegisterError", "Refused", "S15hOutput",
    "S15iOutput", "S15jOutput", "S15kOutput", "S15lOutput", "S15mOutput", "S15nOutput", "TABLES", "TransientFetchError", "TrialFetchCache", "TrialSnapshot",
    "Upstream", "__version__", "abstention", "append_block_event", "append_refusal", "build_15h", "build_15i", "build_15j", "build_15k", "build_15l",
    "build_all",
    "build_outbound", "classify_reason", "dossier_slots", "epmc_to_citation", "export", "format_number", "gate_audit", "gate_unsigned", "intake_extract",
    "item_key", "lint_block", "load_case", "load_claims", "make_claim_record", "mentions_variant", "outbound_guard", "parquet_available", "prose_findings",
    "read_tsv", "refusal", "route_person_question", "snapshot_from_cache", "vocab",
]  # fmt: skip
