"""genoarch_collab_training_ext: leftovers of layers L8 (SL08) and L11 (SL11), built to the specs' recommended defaults. Research use only.

The package composes `genoarch_review` (IMP48) and `genoarch_training` (IMP49) by import. It adds the panels and reference sets, the matching file and the
inbound
match triage, the inbox, mail drafts and no-egress guard, the wording pack, the review and share defaults, the overlap check with ancestor closure, demo-case
kinds B and C as SYNTHETIC stand-ins and the gallery gate. Every output that depends on an owner decision carries a `DEFAULT_ASSUMED` label; the owner has
decided none.
It sends nothing, contacts no service and holds no real person's data.
"""

from ._version import __version__
from .gallery import COMPOSITION_KINDS, ROLES, TARGET_CASES, Admission, admit, gallery_gaps
from .inbox import DRAFT_KINDS, FORBIDDEN_CALLS, FORBIDDEN_IMPORTS, DraftLog, DraftLogEntry, Inbox, InboxMessage, build_digest, egress_findings, prepare_mailto
from .kinds import (
    TOY_CONTIG,
    TOY_GENE,
    KindBCase,
    ReviewRecord,
    build_kind_c,
    external_spiker_plan,
    lint_kind_c,
    load_kind_b_stand_in,
    run_external_validator,
    spike,
    toy_background_vcf,
)
from .matches import (
    MATCH_CODES,
    TRIAGE_MOVES,
    TRIAGE_STATES,
    VALIDATED_API_VERSIONS,
    MatchBook,
    MatchRecord,
    build_node_payload,
    parse_reply,
)
from .overlap import StoreFixture, ancestor_closure, closure_overlap, load_store_fixture, pin_label, pin_problems, threshold_study
from .panels import (
    LICENCE_STATUSES,
    PANEL_KINDS,
    SOURCE_TYPES,
    USES,
    CuratedInputStamp,
    PanelEntry,
    PanelFileError,
    PanelSource,
    PanelStore,
    PanelVersion,
    TermsReadRecord,
    content_hash,
    curated_input_stamp,
    panel_leaks,
    parse_panel_text,
)
from .policy import review_policy_for, share_registry_for
from .settings import DECISIONS, DEFAULT_ASSUMED, UNVERIFIED, DefaultLabel, ExtSettings
from .text import INBOX_LABELS, STATUS_DRAFT, WORDING, WordingItem, accessibility_claim, forbidden_hits, render, render_pack_markdown, share_notice

__all__ = [
    "COMPOSITION_KINDS",
    "DECISIONS",
    "DEFAULT_ASSUMED",
    "DRAFT_KINDS",
    "FORBIDDEN_CALLS",
    "FORBIDDEN_IMPORTS",
    "INBOX_LABELS",
    "LICENCE_STATUSES",
    "MATCH_CODES",
    "PANEL_KINDS",
    "ROLES",
    "SOURCE_TYPES",
    "STATUS_DRAFT",
    "TARGET_CASES",
    "TOY_CONTIG",
    "TOY_GENE",
    "TRIAGE_MOVES",
    "TRIAGE_STATES",
    "UNVERIFIED",
    "USES",
    "VALIDATED_API_VERSIONS",
    "WORDING",
    "Admission",
    "CuratedInputStamp",
    "DefaultLabel",
    "DraftLog",
    "DraftLogEntry",
    "ExtSettings",
    "Inbox",
    "InboxMessage",
    "KindBCase",
    "MatchBook",
    "MatchRecord",
    "PanelEntry",
    "PanelFileError",
    "PanelSource",
    "PanelStore",
    "PanelVersion",
    "ReviewRecord",
    "StoreFixture",
    "TermsReadRecord",
    "WordingItem",
    "__version__",
    "accessibility_claim",
    "admit",
    "ancestor_closure",
    "build_digest",
    "build_kind_c",
    "build_node_payload",
    "closure_overlap",
    "content_hash",
    "curated_input_stamp",
    "egress_findings",
    "external_spiker_plan",
    "forbidden_hits",
    "gallery_gaps",
    "lint_kind_c",
    "load_kind_b_stand_in",
    "load_store_fixture",
    "panel_leaks",
    "parse_panel_text",
    "parse_reply",
    "pin_label",
    "pin_problems",
    "prepare_mailto",
    "render",
    "render_pack_markdown",
    "review_policy_for",
    "run_external_validator",
    "share_notice",
    "share_registry_for",
    "spike",
    "threshold_study",
    "toy_background_vcf",
]
