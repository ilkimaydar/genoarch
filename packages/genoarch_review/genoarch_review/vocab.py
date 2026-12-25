"""Closed vocabularies, refusal texts, limits and the owner decisions of layer L8 (SL08). Research use only; nothing here is clinical.

Every list says where it comes from. A value marked "my pick" is a choice of this implementation that the specification leaves open or labels as
its own pick; it is UNVERIFIED as a requirement and is listed in the README so an owner or an integration step can change it in one place.
"""

from __future__ import annotations

from genoarch_prov import NOTICE as RUO_NOTICE

__all__ = [
    "ACTIONS_AUDIT",
    "OTHER_OUTCOME_CODES",
    "DECISIONS",
    "DESTINATIONS",
    "EXPORT_KINDS",
    "EXPORT_STATES",
    "LINK_GRANT_MAX_DAYS",
    "MESSAGES",
    "MOTIVATIONS",
    "NOTE_STATUSES",
    "ORIGINS",
    "OWNER_DECISIONS",
    "OWNER_DECISION_STATUS",
    "PROFILES",
    "REASON_CODE_PATTERN",
    "REVIEW_STATES",
    "ROLES",
    "RUO_NOTICE",
    "SCOPES",
    "SECOND_READ_VERDICTS",
    "SEED_REASON_CODES",
    "SESSION_KINDS",
    "SHARE_FLAGS",
    "SHARE_MAX_DAYS",
    "TAG_KINDS",
    "TOKEN_TTL_SECONDS",
]

# SL08 2.2 (data model). Closed lists copied from the type sketch.
ORIGINS = ("run", "reanalysis", "asof_replay", "reopen")
PROFILES = ("internal", "partner_share")  # S15 profiles named in SL08 2.1
MOTIVATIONS = ("commenting", "tagging", "assessing")  # W3C Web Annotation motivations (SL08 section 3)
SCOPES = ("private", "case")
TAG_KINDS = ("supports", "contradicts", "not_relevant", "needs_followup")
NOTE_STATUSES = ("open", "resolved")
DECISIONS = ("retain", "reject", "unresolved")
SECOND_READ_VERDICTS = ("agree", "disagree", "not_assessed")
EXPORT_STATES = ("prepared_not_sent", "user_says_sent", "user_says_withdrawn")
DESTINATIONS = ("self", "collaborator", "third_party_node")
# SL08 2.3 row "Local exports (md, bib, ris, ipynb, eln)" gives the five local kinds; `review_crate` is SL08 4.4's fourth export; `node_file` is
# the external export of 4.7. 2.2 gives no closed list for `kind`, so this tuple is my pick (UNVERIFIED).
EXPORT_KINDS = ("md", "bib", "ris", "ipynb", "eln", "review_crate", "node_file")

# SL08 2.4 review states.
REVIEW_STATES = ("DRAFT", "SUBMITTED", "SECOND_READ", "CHANGES_REQUESTED", "ENDORSED", "LOCKED", "WITHDRAWN")

# SL08 2.3 columns (roles). SL06 `viewer` is the Reader; the Auditor flag is one L8 asks SL06 for.
ROLES = ("owner", "analyst", "reviewer", "commenter", "reader", "auditor")

# F2 flag bundles named in SL08 2.1 and 2.3; `comment` and `decide` are the two flags L8 asks F2 for.
SHARE_FLAGS = ("see", "comment")
SESSION_KINDS = ("interactive_human", "api_key", "automation")  # `interactive_human` is the F1 attestation session kind seen in the governance examples

# SL08 4.1: expiry required, at most 90 days (my pick, as the spec says); a bearer link at most 30 days.
SHARE_MAX_DAYS = 90
LINK_GRANT_MAX_DAYS = 30
# SL08 4.7: the release action is single use and lasts 15 minutes (my pick, as the spec says).
TOKEN_TTL_SECONDS = 15 * 60

# SL08 2.2 gives `reason_code` without a list; the only code the spec names is `phenotype_mismatch` (2.5). The pattern keeps free text out of a coded
# field. A caller that has a closed registry passes it as `allowed_reason_codes`. The seed list is my pick (UNVERIFIED), kept short on purpose.
REASON_CODE_PATTERN = r"[a-z][a-z0-9_]{1,63}"
SEED_REASON_CODES = ("phenotype_mismatch", "inheritance_mismatch", "variant_not_supported", "evidence_insufficient", "duplicate_of_other_candidate")

# SL08 4.6: the audit actions L8 adds to F2's `gov.audit_action` (ids, hashes and codes only). The `share.*` and `export.permit` names are my picks
# for F2's own rows (UNVERIFIED): the spec names F2's grant and export_authorise rows without giving their action strings (`export.permit` is the row
# written when a human confirms a prepared export).
ACTIONS_AUDIT = (
    "note.create",
    "note.delete",
    "review.submit",
    "review.second_read",
    "review.endorse",
    "review.lock",
    "review.reopen",
    "review.withdraw",
    "share.view",
    "export.confirm_sent",
    "match.import",
    "match.triage",
    "panel.publish",
    "panel.terms_read",  # my pick (UNVERIFIED): the owner's statement that the terms of an imported panel were read (VER24-IMP81-003)
    # my picks for the F2-owned rows L8 also writes
    "share.grant",
    "share.revoke",
    "export.permit",
    "export.prepare",
    "export.withdraw",
    "review.recall",
    "review.request_changes",
    "review.return_to_draft",
    "note.resolve",
    "decision.record",
)

# Texts. The three refusals of SL08 section 5 are verbatim; `{a}` and `{b}` are the two hashes, `{node}` the destination.
MESSAGES = {
    "LOCK_REFUSED_HASH": (
        "Lock refused: the evidence or decisions changed after submission (bound hash {a}, now {b}). Return the version to draft and submit it again. "
        "Research use only."
    ),
    # SL08 section 7 says a mismatch at endorse or lock is refused with that message; the endorse wording below swaps the first word only.
    "ENDORSE_REFUSED_HASH": (
        "Endorsement refused: the evidence or decisions changed after submission (bound hash {a}, now {b}). Return the version to draft and submit it "
        "again. Research use only."
    ),
    "SECOND_READ_REFUSED_AUTHOR": "Second read refused: you recorded decisions in this version. Ask the owner to assign another reviewer.",
    "RELEASE_NOT_SENT": "Nothing was sent. This action covers one case, one version and one destination; confirm it for {node} to prepare the file.",
}

# SL08 "Owner decisions". Each default is the spec's own; none has been decided by the owner (status below says so).
OWNER_DECISIONS = {
    "D-SL08-1": {"topic": "hosted collaboration storage", "default": "mode_l_only", "built": "no database, no hosted mode"},
    "D-SL08-2": {"topic": "bearer-link sharing", "default": "off", "built": "link grants refused unless link_sharing=True is passed"},
    "D-SL08-3": {"topic": "self-addressed email digests", "default": "in_app_only", "built": "nothing is sent; no digest builder"},
    "D-SL08-4": {
        "topic": "sign-off wording, who locks, single-reader labs",
        "default": "owner_locks_single_reader_in_one_person_workspaces_labelled",
        "built": "policy flag single_reader_ok, default False",
    },
    "D-SL08-5": {"topic": "pseudonymous actor id in audit rows after account deletion", "default": "UNVERIFIED", "built": "not built"},
    "D-SL08-6": {"topic": "RO-Crate version for the .eln export", "default": "1.2", "built": "parameter ro_crate_version, default 1.2"},
    "D-SL08-7": {"topic": "imported panels private until terms are read", "default": "private", "built": "panels not built"},
}
OWNER_DECISION_STATUS = "RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED"


# Refusal codes of the note, share and outward-step modules. The review state machine's own codes are `genoarch_review.OUTCOME_CODES`; a test scans the
# package and fails when a module returns a code that is in neither list.
OTHER_OUTCOME_CODES: tuple[str, ...] = (
    "BAD_GRANT",
    "BAD_KIND",
    "BAD_NOTE",
    "BAD_PAYLOAD",
    "BAD_USER_REF",
    "CASE_MISMATCH",
    "EXPIRED",
    "EXPIRY_OUT_OF_RANGE",
    "GATE_DENIED",
    "ITEMS_DO_NOT_MATCH_VERSION",
    "LINK_SHARING_OFF",
    "NOT_THE_GRANTEE",
    "NOT_YET_VALID",
    "REVOKED",
    "SECRET_TOO_SHORT",
    "TOKEN_EXPIRED",
    "TOKEN_MISMATCH",
    "TOKEN_REQUIRED",
    "TOKEN_SESSION_MISMATCH",
    "TOKEN_UNKNOWN",
    "TOKEN_USED",
    "UNKNOWN_EXPORT",
    "UNKNOWN_GRANT",
    "VERSION_NOT_PINNED",
    "WRONG_DESTINATION",
    "WRONG_PROFILE",
)
