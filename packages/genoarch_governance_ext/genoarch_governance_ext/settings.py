"""The owner decisions this package reads, as one settings object (R13 brief item 9).

The owner has decided none of them. Each value below is the spec's recommended default and every output built from it is labelled DEFAULT_ASSUMED
with the decision id. The SF1 decisions D-SF1-1 to D-SF1-8 are not copied: they are imported from `genoarch_gov.decisions`, where the owner's
constants already live. The SF2 decisions are defined here with the options and the recommendation as SF2 section 4 and 10 state them.

A different value changes the output: tests/test_settings.py shows it for D-SF2-3 (retention model), D-SF2-2 (chain retention) and D-SF2-4 (PHI posture).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, get_args

import genoarch_gov as gov
from genoarch_gov.decisions import STATUS_NOT_DECIDED, OperatorStatus, OwnerDecision

from .constants import LABEL_DEFAULT_ASSUMED

D_SF2_1 = OwnerDecision(
    "D-SF2-1",
    "Teams, share links and break-glass (SF2 section 4.1)",
    (
        ("a", "owner-only plus single-user grants, no teams, break-glass by the owner alone"),
        ("b", "teams in R1"),
        ("c", "(a) now, teams at R2 with a named second reviewer"),
    ),
    "c",
    "teams_dormant",
    "none in this package: the access matrix has no teams, which is what the recommended default needs",
)
D_SF2_2 = OwnerDecision(
    "D-SF2-2",
    "Anchoring channel and chain retention (SF2 section 4.2)",
    (("a", "daily public git commit; chain kept 1, 3 or 7 years"), ("b", "(a) plus OpenTimestamps"), ("c", "RFC 3161 time-stamp authority")),
    "b",
    3,
    "classes.STORE_CLASSES (C4 keep days = years x 365); the anchoring channel is not read here (the anchor job is SF2 task 6, not built)",
)
D_SF2_3 = OwnerDecision(
    "D-SF2-3",
    "Case retention model (SF2 section 4.3)",
    (
        ("A", "strict discard, 30 days for everyone, the user keeps a sealed bundle"),
        ("B", "tiered 30 days, 1 year, 3 years now"),
        (
            "C",
            "hybrid: 30 days for real cases, the 1-year and 3-year classes built but disabled until a recorded IRB and counsel determination, "
            "synthetic and public-only cases unrestricted",
        ),
    ),
    "C",
    "C",
    "retention.RetentionRegistry",
)
D_SF2_4 = OwnerDecision(
    "D-SF2-4",
    "Operator status and PHI posture (SF2 section 4.3)",
    (
        ("a", "research tool on free tiers, US-only signup, identifiable data minimised, no-PHI notice"),
        ("b", "Supabase Pro plus a written DPA or BAA request"),
        ("c", "self-hosted database"),
    ),
    "a",
    "a",
    "classes.policy_markdown (only option a has wording in the spec; b and c are refused, not guessed)",
)
D_SF2_7 = OwnerDecision(
    "D-SF2-7",
    "Controlled-access data (SF2 section 4.7)",
    (("refuse", "refuse"), ("register_and_block", "register and block only"), ("host_with_attestation", "host with attestation")),
    "refuse",
    "refuse",
    "classes.check_store (a controlled-access case is not stored on the platform under the default)",
)

SF2_DECISIONS: tuple[OwnerDecision, ...] = (D_SF2_1, D_SF2_2, D_SF2_3, D_SF2_4, D_SF2_7)
CASE_RETENTION_MODELS = ("A", "B", "C")
OPERATOR_PROFILES: tuple[str, ...] = get_args(gov.OperatorProfile.model_fields["operator_profile"].annotation)  # the names a signed operator profile accepts
PHI_POSTURES_WITH_WORDING = ("a",)


class SettingsError(ValueError):
    """A settings value is not one of the options the spec lists."""


@dataclass(frozen=True)
class GovernanceSettings:
    """What the owner decides; defaults are the recommendations. Frozen: a changed decision is a visible change at the call site."""

    case_retention_model: str = D_SF2_3.value  # D-SF2-3
    phi_posture: str = D_SF2_4.value  # D-SF2-4
    controlled_access: str = D_SF2_7.value  # D-SF2-7
    chain_retention_years: int = D_SF2_2.value  # D-SF2-2
    operator_status: OperatorStatus = gov.D_SF1_1.value  # D-SF1-1 (imported); a label here: only `decision_rows` reads it
    who_attests: str = gov.D_SF1_5.value  # D-SF1-5 (imported); a value other than the default is refused by `make_attestation`

    def __post_init__(self) -> None:
        if self.case_retention_model not in CASE_RETENTION_MODELS:
            raise SettingsError("case_retention_model must be one of A, B, C (D-SF2-3)")
        if self.phi_posture not in D_SF2_4.option_keys():
            raise SettingsError("phi_posture must be one of a, b, c (D-SF2-4)")
        if self.controlled_access not in D_SF2_7.option_keys():
            raise SettingsError("controlled_access must be one of refuse, register_and_block, host_with_attestation (D-SF2-7)")
        if not isinstance(self.chain_retention_years, int) or isinstance(self.chain_retention_years, bool) or self.chain_retention_years not in (1, 3, 7):
            raise SettingsError("chain_retention_years must be 1, 3 or 7 (D-SF2-2)")
        status = self.operator_status
        if not isinstance(status, OperatorStatus) or status.operator_profile not in OPERATOR_PROFILES or not isinstance(status.charged, bool):
            raise SettingsError("operator_status must be an OperatorStatus of genoarch_gov with a known profile and a charged flag (D-SF1-1)")
        if not isinstance(self.who_attests, str) or not self.who_attests:
            raise SettingsError("who_attests must be a non-empty text label (D-SF1-5)")

    def with_changes(self, **changes: Any) -> "GovernanceSettings":
        """A copy with some decisions changed."""
        values = {name: getattr(self, name) for name in self.__dataclass_fields__}
        values.update(changes)
        return GovernanceSettings(**values)


DEFAULT_SETTINGS = GovernanceSettings()


def decision_rows(settings: GovernanceSettings = DEFAULT_SETTINGS) -> list[dict[str, str]]:
    """One row per decision this package reads: id, topic, the value in force, the status, the label for every output built on it."""
    rows = []
    for decision, value in (
        (gov.D_SF1_1, settings.operator_status),
        (gov.D_SF1_5, settings.who_attests),
        (D_SF2_1, D_SF2_1.value),
        (D_SF2_2, settings.chain_retention_years),
        (D_SF2_3, settings.case_retention_model),
        (D_SF2_4, settings.phi_posture),
        (D_SF2_7, settings.controlled_access),
    ):
        rows.append(
            {
                "decision_id": decision.decision_id,
                "topic": decision.topic,
                "value": str(value),
                "recommended": decision.recommended,
                "status": STATUS_NOT_DECIDED,
                "label": LABEL_DEFAULT_ASSUMED,
            }
        )
    return rows
