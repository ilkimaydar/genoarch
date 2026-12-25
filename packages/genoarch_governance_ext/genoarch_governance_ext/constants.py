"""Shared labels and tokens. Strings that other modules print live here once, so one scan covers them (research use only).

Every label here is a fixed word of the project (the brief names them), not a fact about the world.
"""

from __future__ import annotations

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
RESEARCH_USE_NOTICE = (
    "Research use only. This software records statements and checks rules; it gives no legal advice and decides nothing about a person's care."
)
LABEL_DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
LABEL_UNVERIFIED = "UNVERIFIED"
AUTOMATED_NOTICE_PREFIX = "AUTOMATED NOTICE. Software wrote this text; no person has read it. It is a draft for human review and was not sent."
BACKUP_WINDOW_DAYS = 7  # SF1 section 4 (attestation): deletion within 7 days including backups (A9)
POLICY_VERSION = "ret-2026-12-draft"  # the policy_version string of sf2_governance.draft.sql (gov.retention_class); a draft label, not a release
A10_RETENTION_TIER_DAYS = (30, 365, 1095)  # SF1 section 4 and SF2 section 4.3: A10's three tiers (30 days, one year, three years) become caps
