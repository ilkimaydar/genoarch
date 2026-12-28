"""The one settings object and the register of assumed defaults.

Every task of this package that the specs flag OWNER or LICENCE is built under the spec's recommended default (R13 brief, item 9). The choice sits
in `ExtSettings`; every output that depends on a choice carries `default_assumed`, a list of `{label, decision_id, setting, value}` records made
by `assumed()`. The label is `DEFAULT_ASSUMED` while the value equals the default and `CALLER_SET` when a caller changed it.

Decision ids: SB5-D1 to SB5-D8 are the numbered owner decisions of "SB5 - Reconciliation and assay sub-steps 5a 5b 6a" (section "Owner decisions").
S05 carries no numbered decision, only the flags in the section 10 backlog table, so `S05-T1`, `S05-T2`, `S05-T8` and `S05-T10` are this package's own
labels for those flags (UNVERIFIED as ids). `TH21` and `TH01` are IFC04 themes (the interface decisions of 2026-12-25).

Nothing here is a person's decision: a sign-off, an attestation or an acceptance is a human act that no setting can stand in for.
"""

from __future__ import annotations

from typing import Any, Literal, Optional, Sequence

from ._base import Short, Strict

DEFAULT_LABEL = "DEFAULT_ASSUMED"
CALLER_LABEL = "CALLER_SET"
IeaPolicy = Literal["show_labelled", "exclude"]


class ExtSettings(Strict):
    """Every owner-flagged choice of this package, with the spec's recommended default as the field default."""

    # S05-T1 (S05 section 2 request R3: A10 "may add" the reason `inseparable_candidates`): list it in the registration proposal.
    propose_inseparable_reason: bool = True
    # S05-T8 (S05 sections 5 and 8): the plan as written in the spec. 200 resplits (A2), error budgets 0.05, 0.10, 0.20, delta 0.10, pooled risk bound
    # 0.12, at most 10% of
    # resplits above alpha.
    n_resplits: int = 200
    alphas: tuple[float, ...] = (0.05, 0.10, 0.20)
    delta: float = 0.10
    a2_pooled_risk_max: float = 0.12
    a2_exceed_share_max: float = 0.10
    # S05-T10 (S05 section 7 "No VCF": the phenotype-only message asks for a VCF): append the ask after the exact template.
    append_vcf_ask: bool = True
    # SB5-D1: IEA rows are shown labelled locally and left out of hosted or exported artefacts.
    iea_policy_local: IeaPolicy = "show_labelled"
    iea_policy_hosted: IeaPolicy = "exclude"
    # SB5-D2: the gain currency is bits under S05's rule; the producer's own number travels in `source_value` with its unit.
    gain_basis: Literal["s05_bits", "bayes_bits"] = "s05_bits"
    # SB5-D4: cost class then gain, no weights.
    ordering: Literal["cost_class_then_gain", "gain_per_cost"] = "cost_class_then_gain"
    # SB5-D5: a 6a result becomes an unconfirmed draft that a person accepts in row 4g; "none" returns assessments only.
    draft_lane: Literal["pending_unconfirmed", "none"] = "pending_unconfirmed"
    # SB5-D6: upload now; a MaveDB snapshot is read only when this is "snapshot".
    mavedb_path: Literal["upload", "snapshot"] = "upload"
    # SB5-D7: count re-runs in the ledger and warn; alpha-spending waits for a sourced calculus.
    looks_policy: Literal["count_and_warn", "off"] = "count_and_warn"


DEFAULT_SETTINGS = ExtSettings()


class Decision(Strict):
    """One owner-flagged choice: where it comes from, what the default is and what changes if it is not taken (own words)."""

    decision_id: str
    spec: str
    settings: tuple[str, ...]
    summary: Short
    consequence: Short
    switch_tested: bool  # False where the default is structural and has no second value to switch to


DECISIONS: tuple[Decision, ...] = (
    Decision(
        decision_id="S05-T1",
        spec="S05 section 10 T1 (flag OWNER, A10 change); section 2 requests R1 to R3",
        settings=("propose_inseparable_reason",),
        summary="The stage registration and the extra abstention reason stay a proposal text; A10 is not edited.",
        consequence="Nothing is registered until the owner applies the proposal.",
        switch_tested=True,
    ),
    Decision(
        decision_id="S05-T2",
        spec="S05 section 10 T2 (flag LICENCE); section 3",
        settings=(),
        summary=(
            "HPO, GenCC and MONDO files are pinned and hashed from bytes a caller passes in; licence status stays UNVERIFIED; OMIM content is never "
            "kept, only ids."
        ),
        consequence="No terms are read or accepted, nothing is downloaded.",
        switch_tested=False,
    ),
    Decision(
        decision_id="S05-T8",
        spec="S05 section 10 T8 (flag OWNER, plan sign-off); sections 5 and 8",
        settings=("n_resplits", "alphas", "delta", "a2_pooled_risk_max", "a2_exceed_share_max"),
        summary="The selection and abstention plan is the one the spec states; it stays unsigned until a person records a sign-off.",
        consequence="A different plan has a different digest; a gate with no signed plan is not shipped.",
        switch_tested=True,
    ),
    Decision(
        decision_id="S05-T10",
        spec="S05 section 10 T10 (flag OWNER, wording, A9 review); section 7",
        settings=("append_vcf_ask",),
        summary="The exact S05 template is kept; the no-VCF ask is appended after it; every message is registered as UNREVIEWED.",
        consequence="Wording review stays the owner's and A9's.",
        switch_tested=True,
    ),
    Decision(
        decision_id="SB5-D1",
        spec="SB5 owner decisions, D1",
        settings=("iea_policy_local", "iea_policy_hosted"),
        summary="IEA rows are shown labelled locally and left out of hosted or exported artefacts.",
        consequence="More diseases fall under the five-term floor in hosted copies.",
        switch_tested=True,
    ),
    Decision(
        decision_id="SB5-D2",
        spec="SB5 owner decisions, D2",
        settings=("gain_basis",),
        summary="Gain is bits under S05's rule, for likelihood items only; other producers' numbers stay in source_value with their unit.",
        consequence="Producers' units never mix.",
        switch_tested=True,
    ),
    Decision(
        decision_id="SB5-D3",
        spec="SB5 owner decisions, D3",
        settings=(),
        summary="5b is the Step 5 contract; assay design is not built here; MaveDB lookup stays inside 6a.",
        consequence="No protocol logic and no new register row.",
        switch_tested=False,
    ),
    Decision(
        decision_id="SB5-D4",
        spec="SB5 owner decisions, D4",
        settings=("ordering",),
        summary="Candidates are ordered by cost class, then gain, with no weights.",
        consequence="A costly high-gain test can rank last.",
        switch_tested=True,
    ),
    Decision(
        decision_id="SB5-D5",
        spec="SB5 owner decisions, D5",
        settings=("draft_lane",),
        summary="A 6a result is an unconfirmed draft; a person accepts it in row 4g.",
        consequence="No automated PS3 or BS3 points.",
        switch_tested=True,
    ),
    Decision(
        decision_id="SB5-D6",
        spec="SB5 owner decisions, D6",
        settings=("mavedb_path",),
        summary="Upload now; a snapshot is read only at the later stage, after the access checks.",
        consequence="No live lookup.",
        switch_tested=True,
    ),
    Decision(
        decision_id="SB5-D7",
        spec="SB5 owner decisions, D7",
        settings=("looks_policy",),
        summary="Re-runs are counted in the ledger and warned about; no alpha-spending.",
        consequence="S05's guarantee stays per run.",
        switch_tested=True,
    ),
    Decision(
        decision_id="SB5-D8",
        spec="SB5 owner decisions, D8",
        settings=(),
        summary="The annotation sidecar is a second artefact; the S01 index is untouched.",
        consequence="A second build artefact.",
        switch_tested=False,
    ),
)
DECISION_IDS = tuple(d.decision_id for d in DECISIONS)


def decision(decision_id: str) -> Decision:
    """The register entry of one decision id (KeyError for an id this package does not know)."""
    for d in DECISIONS:
        if d.decision_id == decision_id:
            return d
    raise KeyError("unknown decision id")


def assumed(decision_id: str, settings: Optional[ExtSettings] = None) -> list[dict[str, Any]]:
    """The label records of one decision for the settings in force: one record per setting (or one record with no setting for a structural default)."""
    s = settings or DEFAULT_SETTINGS
    d = decision(decision_id)
    if not d.settings:
        return [{"label": DEFAULT_LABEL, "decision_id": decision_id, "setting": None, "value": None}]
    records = []
    for name in d.settings:
        value = getattr(s, name)
        default = getattr(DEFAULT_SETTINGS, name)
        records.append(
            {
                "label": DEFAULT_LABEL if value == default else CALLER_LABEL,
                "decision_id": decision_id,
                "setting": name,
                "value": list(value) if isinstance(value, tuple) else value,
            }
        )
    return records


def assumed_all(decision_ids: Sequence[str], settings: Optional[ExtSettings] = None) -> list[dict[str, Any]]:
    """The label records of several decisions, in the order given."""
    return [r for i in decision_ids for r in assumed(i, settings)]


__all__ = ["CALLER_LABEL", "DECISIONS", "DECISION_IDS", "DEFAULT_LABEL", "DEFAULT_SETTINGS", "Decision", "ExtSettings", "assumed", "assumed_all", "decision"]
