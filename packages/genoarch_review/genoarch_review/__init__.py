"""genoarch_review: layer L8 (SL08), collaboration and review records for the Undiagnosed Disease Platform. Research use only.

Offline and deterministic: the layer sends nothing and contacts no third party. It records versions of a dossier and the diff between runs, evidence
notes and decisions with coded reasons, second-read assignment and sign-off bound by hash, read-only shares, exports as notes, references or a
notebook, and an outward step as a draft plus one recorded human confirmation. Human judgement stays beside computed evidence and never inside it.
"""

from ._version import VERSION as __version__
from .audit import AuditChain, AuditRejected, verify_rows
from .bundle import import_response, make_second_read_request, make_second_read_response, verify_request, verify_response
from .exports import (
    Reference,
    build_review_crate,
    check_notebook,
    check_obsidian_links,
    evidence_tsv,
    export_bibtex,
    export_eln,
    export_notebook,
    export_obsidian,
    export_ris,
    safe_name,
    zip_bytes,
)
from .hashing import bound_sha256, decisions_sha256, item_hash, item_key, statement_sha256
from .licensing import CLASS_C_LABEL, attribution_lines, export_view
from .models import (
    Decision,
    DecisionRevision,
    DossierVersion,
    ExportRecord,
    ManifestEntry,
    Note,
    NoteTag,
    ReviewEvent,
    ReviewPolicy,
    S15Dossier,
    S15Item,
    SecondRead,
    Session,
    ShareGrant,
    Subject,
    build_version,
)
from .notes import L4HumanGap, NoteBook
from .outward import ActionToken, ExportLedger, release_message
from .permissions import ACTIONS, MATRIX, allowed, cell
from .phenopacket_map import STATUS_MAP, assert_no_causal_status, genomic_interpretations, interpretation_status
from .review import OUTCOME_CODES, Outcome, VersionReview, subject_key
from .screen import ScreenResult, screen_from_assess
from .shares import ShareRegistry, ShareView
from .versions import (
    CarriedDecision,
    CarriedNote,
    VersionDiff,
    VersionStore,
    apply_diff,
    carry_decisions,
    carry_notes,
    describe_diff,
    diff_versions,
    verify_diff,
)
from .vocab import MESSAGES, OWNER_DECISIONS, RUO_NOTICE

__all__ = [
    "ACTIONS",
    "ActionToken",
    "AuditChain",
    "AuditRejected",
    "CLASS_C_LABEL",
    "CarriedDecision",
    "CarriedNote",
    "Decision",
    "DecisionRevision",
    "DossierVersion",
    "ExportLedger",
    "ExportRecord",
    "L4HumanGap",
    "MATRIX",
    "MESSAGES",
    "ManifestEntry",
    "Note",
    "NoteBook",
    "NoteTag",
    "OUTCOME_CODES",
    "OWNER_DECISIONS",
    "Outcome",
    "RUO_NOTICE",
    "Reference",
    "ReviewEvent",
    "ReviewPolicy",
    "S15Dossier",
    "S15Item",
    "STATUS_MAP",
    "ScreenResult",
    "SecondRead",
    "Session",
    "ShareGrant",
    "ShareRegistry",
    "ShareView",
    "Subject",
    "VersionDiff",
    "VersionReview",
    "VersionStore",
    "__version__",
    "allowed",
    "apply_diff",
    "assert_no_causal_status",
    "attribution_lines",
    "bound_sha256",
    "build_review_crate",
    "build_version",
    "carry_decisions",
    "carry_notes",
    "cell",
    "check_notebook",
    "check_obsidian_links",
    "decisions_sha256",
    "describe_diff",
    "diff_versions",
    "evidence_tsv",
    "export_bibtex",
    "export_eln",
    "export_notebook",
    "export_obsidian",
    "export_ris",
    "export_view",
    "genomic_interpretations",
    "import_response",
    "interpretation_status",
    "item_hash",
    "item_key",
    "make_second_read_request",
    "make_second_read_response",
    "release_message",
    "safe_name",
    "screen_from_assess",
    "statement_sha256",
    "subject_key",
    "verify_diff",
    "verify_request",
    "verify_response",
    "verify_rows",
    "zip_bytes",
]
