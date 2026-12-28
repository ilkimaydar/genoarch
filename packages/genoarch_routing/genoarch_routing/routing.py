"""Routing rules for an unsolved case: from the state of the case to the next routes the specifications list (S08 sections 1, 4 and 5, SB7 section 4).

The routes are the re-analysis watch, the consent-gated export files for matchmaking, the informal novel-gene inventory, the next-evidence requests
(additional data types), the registry deposit draft (8d), cohort-level discovery (8e), the match triage worksheet with follow-up drafts for
collaborating groups (8g), the outcome counts (8f) and the trigger registry (8h). A route is a PROPOSAL for a person: `proposed`, `blocked` (with the
closed reason that blocks it and what would resolve it), `deferred` (a later release), `not_requested` or `not_applicable`. Nothing is run, sent or
submitted by this module, and no route is ranked by a score: the order is the fixed order of the rules, each of which names its source section.

Thresholds come from the specifications only: the 30-family floor and the 5-cell floor are SB7 "my pick" values (UNVERIFIED), the three-term floor for
re-phenotyping is the S19 triage default in `genoarch_schema.TriageConfig` (also a "my pick" of S19), and the look budget is `alpha_case / horizon_looks`
(S08 section 5). The input is an integration shim: the case state that S05, S06 and the S08 dossier would supply, as counts and flags, with no free text.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from genoarch_schema import TriageConfig
from pydantic import BaseModel, ConfigDict, Field

from .common import RoutingError, envelope, seal
from .contract import CATEGORIES, GeneSymbol
from .watch import per_look_alpha

MIN_FAMILIES = 30  # SB7 section 5 (cohort_too_small), "my pick"
MIN_PRESENT_TERMS = TriageConfig().min_present_terms  # S19 default, "my pick" there; used for the re-phenotyping route
RULE_IDS = (
    "R01",
    "R02",
    "R03",
    "R04",
    "R05",
    "R06",
    "R07",
    "R08",
    "R09",
    "R10",
    "R11",
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class CandidateState(_Strict):
    gene_symbol: GeneSymbol
    s06_verdict: Literal["plausible", "implausible", "unassessable"]
    n_case_level_items: int = Field(0, ge=0)


class ConsentState(_Strict):
    """What the case's attestations say today, as flags a person-written record produced. This module never decides consent."""

    level2_live: bool = False
    deposit_live: bool = False
    withdrawn: bool = False


class RoutingState(_Strict):
    cascade_status: Literal["ABSTAINED", "ANSWERED"]
    n_hpo_present: int = Field(0, ge=0)
    candidates: List[CandidateState] = []
    evidence_counts: Dict[str, int] = {}
    share_targets: List[Literal["phenopacket", "mme", "genematcher"]] = []
    share_scope: Literal["level1_terms", "level2_phenotype_variant"] = "level1_terms"
    watch_mode: Literal["off", "local", "hosted"] = "off"
    alpha_case: float = Field(0.05, gt=0, lt=1)
    horizon_looks: int = Field(36, ge=1, le=120)
    looks_used: int = Field(0, ge=0)
    consent: ConsentState = ConsentState()
    has_baseline_run: bool = False
    signed_off_items: int = Field(0, ge=0)
    cohort_families: Optional[int] = Field(None, ge=0)
    matches_pasted: int = Field(0, ge=0)
    outcome_entered: bool = False


def _route(rule: str, kind: str, state: str, spec: str, why: str, **extra: Any) -> Dict[str, Any]:
    out = {"rule": rule, "kind": kind, "state": state, "spec": spec, "why": why}
    out.update(extra)
    return out


def _counts(state: RoutingState) -> Dict[str, int]:
    unknown = sorted(set(state.evidence_counts) - set(CATEGORIES))
    if unknown:
        raise RoutingError("evidence_counts has a category outside the contract list")
    return {category: int(state.evidence_counts.get(category, 0)) for category in CATEGORIES}


def route_case(state: RoutingState) -> Dict[str, Any]:
    """Apply the eleven rules in order and return the sealed routing plan: `routes`, a count by state, and the research-use-only notice."""
    counts = _counts(state)
    plausible = [c for c in state.candidates if c.s06_verdict == "plausible"]
    nominated = [c for c in state.candidates if c.s06_verdict != "implausible" and c.n_case_level_items >= 1]
    gene = nominated[0].gene_symbol if nominated else (plausible[0].gene_symbol if plausible else None)
    abstained = state.cascade_status == "ABSTAINED"
    routes: List[Dict[str, Any]] = []

    # R01 (S08 section 2, worked example): an answered cascade returns to reporting; the dossier retires.
    if not abstained:
        routes.append(
            _route(
                "R01",
                "return_to_s05_reporting",
                "proposed",
                "S08 section 2",
                "The cascade answers, so the case returns to S05 reporting and the dossier retires.",
            )
        )

    # R02 (S08 sections 4.1 and 5 (i)): consent-gated export files, one route per requested target.
    for target in state.share_targets if abstained else []:
        if state.consent.withdrawn:
            routes.append(
                _route(
                    "R02",
                    "export_" + target,
                    "blocked",
                    "S08 section 4.1 (6)",
                    "Consent was withdrawn.",
                    blocked_by="consent_withdrawn",
                    resolves_with="new_attestation",
                )
            )
        elif state.share_scope == "level2_phenotype_variant" and not state.consent.level2_live:
            routes.append(
                _route(
                    "R02",
                    "export_" + target,
                    "blocked",
                    "S08 section 5 (i)",
                    "Level-2 content needs a live consent attestation.",
                    blocked_by="consent_missing",
                    resolves_with="new_attestation",
                )
            )
        elif state.n_hpo_present == 0 and not plausible:
            routes.append(
                _route(
                    "R02",
                    "export_" + target,
                    "blocked",
                    "S08 section 5 (i)",
                    "The payload would hold no HPO term and no gene.",
                    blocked_by="payload_below_minimum",
                    resolves_with="add_phenotype_or_gene",
                )
            )
        else:
            routes.append(
                _route(
                    "R02",
                    "export_" + target,
                    "proposed",
                    "S08 section 4.1",
                    "A file for a person to review and submit in the node's own page; nothing is sent.",
                    level=2 if state.share_scope == "level2_phenotype_variant" else 1,
                )
            )

    # R03 (S08 section 5 (ii)): the informal inventory needs a nominated candidate.
    if abstained:
        if nominated:
            routes.append(
                _route(
                    "R03",
                    "novel_gene_dossier",
                    "proposed",
                    "S08 section 4.5",
                    "At least one candidate has a case-level item and a mechanism verdict other than implausible.",
                    gene=nominated[0].gene_symbol,
                )
            )
        else:
            routes.append(
                _route(
                    "R03",
                    "novel_gene_dossier",
                    "blocked",
                    "S08 section 5 (ii)",
                    "No candidate has a case-level item with a verdict other than implausible.",
                    blocked_by="no_nominated_candidate",
                    resolves_with="more_case_data",
                )
            )

    # R04 (S08 sections 4.3, 4.6 and 5): the re-analysis watch and its look budget.
    if state.watch_mode == "off":
        routes.append(_route("R04", "watch_reanalysis", "not_requested", "S08 section 4.3", "The watch is off."))
    elif state.watch_mode == "hosted":
        routes.append(
            _route("R04", "watch_reanalysis", "blocked", "S08 section 4.3", "A hosted watch keeps the case on a server.", blocked_by="owner_decision_D-S08-2")
        )
    elif state.looks_used >= state.horizon_looks:
        routes.append(
            _route("R04", "watch_reanalysis", "blocked", "S08 section 5 (iii)", "The look budget is spent: watch paused.", blocked_by="look_budget_spent")
        )
    else:
        routes.append(
            _route(
                "R04",
                "watch_reanalysis",
                "proposed",
                "S08 sections 4.6 and 5",
                "A local watch re-runs the case when a release changes the evidence.",
                per_look_alpha=per_look_alpha(state.alpha_case, state.horizon_looks),
                looks_remaining=state.horizon_looks - state.looks_used,
            )
        )

    # R05 (S08 section 5, "would resolve it"): additional data types, as {evidence_type, gene, expected_effect}.
    if abstained:
        if counts["segregation"] == 0:
            routes.append(
                _route(
                    "R05",
                    "next_evidence",
                    "proposed",
                    "S08 section 5",
                    "No segregation item is on record.",
                    evidence_type="parental_sequencing",
                    gene=gene,
                    expected_effect="adds_segregation_or_de_novo_status",
                )
            )
        if counts["case_level"] < 2:
            routes.append(
                _route(
                    "R05",
                    "next_evidence",
                    "proposed",
                    "S08 section 5",
                    "Fewer than two case-level items; only a person can submit a matchmaking query.",
                    evidence_type="second_unrelated_proband",
                    gene=gene,
                    expected_effect="adds_second_case_level_item",
                )
            )
        if state.n_hpo_present < MIN_PRESENT_TERMS:
            routes.append(
                _route(
                    "R05",
                    "next_evidence",
                    "proposed",
                    "S08 section 5; S19 R04",
                    "Fewer present HPO terms than the S19 floor.",
                    evidence_type="re_phenotyping",
                    gene=None,
                    expected_effect="adds_phenotype_terms",
                )
            )
        if counts["function"] + counts["functional_alteration"] == 0 and plausible:
            routes.append(
                _route(
                    "R05",
                    "next_evidence",
                    "proposed",
                    "S08 section 5",
                    "No functional item for a plausible candidate.",
                    evidence_type="rna_or_functional_assay",
                    gene=gene,
                    expected_effect="fills_function_gap",
                )
            )

    # R06 (S08 sections 3 and 4.1 (4)): matchmaking options and their costs, listed for the person.
    if abstained and state.share_targets:
        for target, note in (
            ("mme", "A query implies a deposit at that node; becoming a node is an owner decision."),
            ("genematcher", "Needs the owner's account and a read EULA (OWNER, LICENCE)."),
        ):
            if target in state.share_targets:
                routes.append(_route("R06", "matchmaking_" + target, "proposed", "S08 section 3", note))

    # R07 (SB7 section 4 8d): registry deposit drafts; ClinVar table at R1, the controlled-access archives at R2.
    if state.consent.withdrawn:
        routes.append(
            _route(
                "R07",
                "deposit_clinvar_table",
                "blocked",
                "SB7 section 5",
                "Consent was withdrawn.",
                blocked_by="consent_withdrawn",
                resolves_with="new_attestation",
            )
        )
    elif not state.consent.deposit_live:
        routes.append(
            _route(
                "R07",
                "deposit_clinvar_table",
                "blocked",
                "SB7 section 5",
                "No live deposit attestation.",
                blocked_by="consent_missing",
                resolves_with="new_attestation",
            )
        )
    elif state.signed_off_items == 0:
        routes.append(
            _route(
                "R07",
                "deposit_clinvar_table",
                "blocked",
                "SB7 section 5",
                "No item has an active human sign-off.",
                blocked_by="signoff_missing",
                resolves_with="person_signoff",
            )
        )
    else:
        routes.append(
            _route(
                "R07",
                "deposit_clinvar_table",
                "proposed",
                "SB7 section 4 8d",
                "A draft table from signed-off classes; a person submits.",
                items=state.signed_off_items,
            )
        )
    for archive in ("ega_metadata", "dbgap_metadata", "decipher_checklist"):
        routes.append(
            _route("R07", "deposit_" + archive, "deferred", "SB7 section 10 (SB7-06, SB7-D1)", "R2 target; a person reads each archive's terms first.")
        )

    # R08 (SB7 section 5): cohort-level discovery needs enough consented families.
    if state.cohort_families is None:
        routes.append(_route("R08", "cohort_discovery", "not_applicable", "SB7 section 4 8e", "No local cohort is attached."))
    elif state.cohort_families < MIN_FAMILIES:
        routes.append(
            _route(
                "R08",
                "cohort_discovery",
                "blocked",
                "SB7 section 5",
                "Under the family floor after the consent filter.",
                blocked_by="cohort_too_small",
                resolves_with="more_families",
                families=state.cohort_families,
                min_families=MIN_FAMILIES,
            )
        )
    else:
        routes.append(
            _route(
                "R08", "cohort_discovery", "proposed", "SB7 section 4 8e", "Enough consented families for the gene-level test.", families=state.cohort_families
            )
        )

    # R09 (SB7 section 4 8g): pasted match replies go to the triage worksheet; follow-ups to collaborating groups are drafts for a person to send.
    if state.matches_pasted > 0:
        routes.append(
            _route(
                "R09",
                "match_triage",
                "proposed",
                "SB7 section 4 8g",
                "Rank the pasted replies and draft follow-ups from fixed templates.",
                matches=state.matches_pasted,
            )
        )
    else:
        routes.append(_route("R09", "match_triage", "not_applicable", "SB7 section 4 8g", "No match reply was pasted."))

    # R10 (SB7 section 4 8f): outcome counts; an unentered outcome stays "not reported".
    routes.append(
        _route(
            "R10",
            "yield_tracking",
            "proposed",
            "SB7 section 4 8f",
            "Enter the outcome when it is known." if not state.outcome_entered else "An outcome is on record; counts update.",
        )
    )

    # R11 (SB7 section 5): the trigger registry needs an earlier run and live consent.
    if state.consent.withdrawn:
        routes.append(
            _route(
                "R11", "trigger_registry", "blocked", "SB7 section 5", "Consent was withdrawn.", blocked_by="consent_withdrawn", resolves_with="new_attestation"
            )
        )
    elif not state.has_baseline_run:
        routes.append(
            _route(
                "R11",
                "trigger_registry",
                "blocked",
                "SB7 section 5",
                "No earlier run to compare with.",
                blocked_by="no_baseline_run",
                resolves_with="first_run",
            )
        )
    else:
        routes.append(_route("R11", "trigger_registry", "proposed", "SB7 section 4 8h", "Log what could change the answer and rank re-runs for a person."))

    summary: Dict[str, int] = {}
    for route in routes:
        summary[route["state"]] = summary.get(route["state"], 0) + 1
    out = envelope("ANSWERED", cascade_status=state.cascade_status, routes=routes, route_counts=dict(sorted(summary.items())), rules_applied=list(RULE_IDS))
    return seal(out)
