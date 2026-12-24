"""Owner decisions D-SF1-1 to D-SF1-8 (SF1 section 10) as named configuration constants.

The owner has not decided any of them. Each constant carries the options the spec lists, the spec's recommended default, the value the code
reads, and the place that reads it. The value is the recommended default; it is stated here once and never written inline elsewhere, so a
changed decision is a visible change to this file (or to the `DeploymentProfile` the caller passes), not a silent edit of a rule.

A decision with `consumer` "none in this package" has no behaviour in the gate: the spec defines no gate code for it, so it is exposed for the
module that does consume it (named in `consumer`) and is listed in the report.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NamedTuple

STATUS_NOT_DECIDED = "RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED"
ALL_CLASSES: tuple[str, ...] = ("C0", "C1", "C2", "C3")


class OperatorStatus(NamedTuple):
    """D-SF1-1 value: the deployment-level operator status (V01 F03)."""

    operator_profile: str
    charged: bool


@dataclass(frozen=True)
class OwnerDecision:
    """One owner decision: its id, options (key, text), the recommended key, the value the code reads, and where it is read."""

    decision_id: str
    topic: str
    options: tuple[tuple[str, str], ...]
    recommended: str
    value: Any
    consumer: str
    status: str = STATUS_NOT_DECIDED

    def option_keys(self) -> tuple[str, ...]:
        return tuple(key for key, _ in self.options)


D_SF1_1 = OwnerDecision(
    "D-SF1-1",
    "Operator status (V01 F03)",
    (("a", "non_commercial_org with no charging"), ("b", "commercial from day one"), ("c", "two deployments")),
    "a",
    OperatorStatus("non_commercial_org", False),
    "operator.default_operator_profile (the value a new signed operator profile starts from); the gate reads the record's own operator block "
    "and, when a verified profile is attached to the DeploymentProfile, the stricter of the two",
)

# Option keys the code implements for D-SF1-2. SF1 gives option (c) only as the words "A10 tiers as written", which is not enough to implement
# without guessing (UNVERIFIED reading), so a profile that asks for it is refused at construction instead of being treated as (a).
RETENTION_MODELS_IMPLEMENTED: tuple[str, ...] = ("a", "b")
RETENTION_MODEL_B_MAX_DAYS = 30  # SF1 section 10 D-SF1-2 option (b): "A9 only, 30 days for all"

D_SF1_2 = OwnerDecision(
    "D-SF1-2",
    "Retention (V01 F04)",
    (("a", "R0 to R3 as in section 4 with the A10 tiers as caps"), ("b", "A9 only, 30 days for all"), ("c", "A10 tiers as written")),
    "a",
    "a",
    "DeploymentProfile.retention_model, read by the persistence action (effective days = least of the record, the tier cap and, under (b), 30)",
)

# D-SF1-3 values. The spec lists three options and recommends "never until a protocol is approved" (A9); that refinement of "never" is the default.
SUBMISSION_USE_VALUES: tuple[str, ...] = ("never_until_protocol_approved", "never", "per_case_opt_in", "aggregate_counts_only")

D_SF1_3 = OwnerDecision(
    "D-SF1-3",
    "Operator use of submissions for improvement, benchmarking or papers",
    (("never", "never"), ("per_case_opt_in", "per-case opt-in under the operator's protocol"), ("aggregate_counts_only", "aggregate counts only")),
    "never",
    "never_until_protocol_approved",
    "DeploymentProfile.operator_submission_use, read by the purpose action for method_development on a non-public case "
    "(the record side is INV-15 in genoarch_schema)",
)

D_SF1_4 = OwnerDecision(
    "D-SF1-4",
    "Classes the hosted prototype may store or compute on server-side",
    (("c0_only", "C0 only"), ("c0_c1", "C0 and C1"), ("all", "all four")),
    "c0_c1",
    frozenset({"C0", "C1"}),
    "DeploymentProfile.server_side_classes, read by egress at E2 or above, hosted model calls and server persistence",
)

D_SF1_5 = OwnerDecision(
    "D-SF1-5",
    "Who attests and who reviews the wording",
    (
        ("researcher_alone", "the researcher alone"),
        ("researcher_plus_contact", "researcher plus named institutional contact"),
        ("institution_verified", "institution-verified accounts only"),
    ),
    "researcher_alone",
    "researcher_interactive_session",
    "none in this package: the attestation service (SF1 task 6) is not built here; the record side is `session_kind: interactive_human` in genoarch_schema",
)

D_SF1_6 = OwnerDecision(
    "D-SF1-6",
    "Controlled-access data",
    (
        ("refuse", "refuse"),
        ("local_or_institution_only", "local or institution-hosted only"),
        ("hosted_under_agreement", "hosted under an institutional agreement"),
    ),
    "refuse",
    "refuse_hosted_local_only_no_hosted_generative_models",
    "the controlled-access rules of the gate (E0 only, local generative model only, never exported, every register entry active today) "
    "and INV-10 in genoarch_schema (not a hosted public deployment)",
)

D_SF1_7 = OwnerDecision(
    "D-SF1-7",
    "Jurisdictions at launch",
    (("us_only", "US only"), ("add_uk_eu", "add UK or EU after a DPIA, an Art. 27 representative and a transfer mechanism"), ("unrestricted", "unrestricted")),
    "us_only",
    frozenset({"US"}),
    "none in this package: SF1 defines no gate code for jurisdiction; the launch check (SF1 task 16) is the consumer",
)

D_SF1_8 = OwnerDecision(
    "D-SF1-8",
    "Release of the IRB pack",
    (
        ("cc_by_after_review", "CC BY 4.0 after research-office and counsel review"),
        ("internal_only", "internal only"),
        ("tailored", "tailored per institution"),
    ),
    "cc_by_after_review",
    "cc_by_4_0_after_review",
    "none in this package: the F1a pack (SF1 task 14) is not built here",
)

ALL_DECISIONS: tuple[OwnerDecision, ...] = (D_SF1_1, D_SF1_2, D_SF1_3, D_SF1_4, D_SF1_5, D_SF1_6, D_SF1_7, D_SF1_8)


def decision_table() -> list[dict[str, Any]]:
    """The eight decisions as plain rows (id, topic, recommended key, value as text, consumer, status), for the report and the README."""
    rows = []
    for item in ALL_DECISIONS:
        value = item.value
        if isinstance(value, frozenset):
            value = sorted(value)
        elif isinstance(value, OperatorStatus):
            value = value._asdict()
        rows.append(
            {
                "decision_id": item.decision_id,
                "topic": item.topic,
                "recommended": item.recommended,
                "value": value,
                "consumer": item.consumer,
                "status": item.status,
            }
        )
    return rows
