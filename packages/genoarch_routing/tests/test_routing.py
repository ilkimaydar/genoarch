"""Routing rules R01 to R11: from the state of an unsolved case to the next routes (backlog "routing rules"; S08 sections 1, 4 and 5; SB7 sections 4 and 5)."""

from __future__ import annotations

import json

import pytest
from genoarch_routing import RoutingError, RoutingState, route_case, scope_lint, verify_hash
from genoarch_routing.routing import MIN_FAMILIES, MIN_PRESENT_TERMS, RULE_IDS


def make(**changes):
    base = dict(cascade_status="ABSTAINED", n_hpo_present=3)
    base.update(changes)
    return RoutingState.model_validate(base)


def plan(**changes):
    return route_case(make(**changes))


def routes_of(out, rule):
    return [r for r in out["routes"] if r["rule"] == rule]


def one(out, rule, kind=None):
    found = [r for r in routes_of(out, rule) if kind is None or r["kind"] == kind]
    assert len(found) == 1, (rule, kind, found)
    return found[0]


RICH = dict(
    candidates=[{"gene_symbol": "SYNTHG1", "s06_verdict": "plausible", "n_case_level_items": 1}, {"gene_symbol": "SYNTHG2", "s06_verdict": "unassessable"}],
    evidence_counts={"case_level": 1, "context": 1},
    share_targets=["phenopacket", "mme", "genematcher"],
    watch_mode="local",
)


def test_the_plan_is_sealed_deterministic_and_applies_every_rule_in_order():
    out = plan(**RICH)
    assert out["status"] == "ANSWERED" and verify_hash(out) and out["rules_applied"] == list(RULE_IDS) and out == plan(**RICH)
    assert [r["rule"] for r in out["routes"]] == sorted(r["rule"] for r in out["routes"])  # the order of the rules is the order of the routes
    assert sum(out["route_counts"].values()) == len(out["routes"]) and "notice" in out


def test_every_route_names_the_section_it_comes_from_and_a_reason():
    for route in plan(**RICH)["routes"]:
        assert route["spec"].startswith(("S08 section", "SB7 section", "S08 sections", "SB7 sections", "S08 section 5; S19 R04")) and route["why"]


# ---- R01: an answered cascade returns to reporting
def test_r01_an_answered_cascade_returns_to_reporting_and_no_unsolved_route_is_proposed():
    out = plan(cascade_status="ANSWERED", **RICH)
    assert one(out, "R01")["kind"] == "return_to_s05_reporting" and one(out, "R01")["state"] == "proposed"
    assert not routes_of(out, "R02") and not routes_of(out, "R03") and not routes_of(out, "R05") and not routes_of(out, "R06")
    assert not routes_of(plan(**RICH), "R01")


# ---- R02: one export route per target
def test_r02_each_requested_target_gets_one_proposed_level_one_route():
    out = plan(**RICH)
    assert [(r["kind"], r["state"], r["level"]) for r in routes_of(out, "R02")] == [
        ("export_phenopacket", "proposed", 1),
        ("export_mme", "proposed", 1),
        ("export_genematcher", "proposed", 1),
    ]


def test_r02_level_two_needs_a_live_attestation():
    blocked = plan(share_scope="level2_phenotype_variant", **RICH)
    assert {r["blocked_by"] for r in routes_of(blocked, "R02")} == {"consent_missing"} and all(
        r["resolves_with"] == "new_attestation" for r in routes_of(blocked, "R02")
    )
    live = plan(share_scope="level2_phenotype_variant", consent={"level2_live": True}, **RICH)
    assert {(r["state"], r["level"]) for r in routes_of(live, "R02")} == {("proposed", 2)}


def test_r02_a_withdrawal_blocks_every_export_even_with_a_live_attestation():
    out = plan(consent={"withdrawn": True, "level2_live": True, "deposit_live": True}, share_scope="level2_phenotype_variant", **RICH)
    assert {r["blocked_by"] for r in routes_of(out, "R02")} == {"consent_withdrawn"}


def test_r02_an_empty_payload_is_blocked_and_one_plausible_gene_is_enough():
    empty = plan(n_hpo_present=0, share_targets=["mme"])
    assert one(empty, "R02")["blocked_by"] == "payload_below_minimum"
    gene_only = plan(n_hpo_present=0, share_targets=["mme"], candidates=[{"gene_symbol": "G", "s06_verdict": "plausible"}])
    assert one(gene_only, "R02")["state"] == "proposed"
    assert not routes_of(plan(), "R02")  # no target asked for


# ---- R03: the dossier
def test_r03_the_dossier_needs_a_nominated_candidate_and_names_the_gene():
    out = plan(**RICH)
    assert one(out, "R03")["state"] == "proposed" and one(out, "R03")["gene"] == "SYNTHG1"
    blocked = plan(candidates=[{"gene_symbol": "G", "s06_verdict": "implausible", "n_case_level_items": 3}, {"gene_symbol": "H", "s06_verdict": "plausible"}])
    assert one(blocked, "R03")["blocked_by"] == "no_nominated_candidate" and one(blocked, "R03")["resolves_with"] == "more_case_data"
    assert one(plan(), "R03")["state"] == "blocked"


# ---- R04: the watch and its look budget
def test_r04_the_watch_is_off_local_hosted_or_out_of_looks():
    assert one(plan(), "R04")["state"] == "not_requested"
    local = one(plan(watch_mode="local"), "R04")
    assert local["state"] == "proposed" and local["per_look_alpha"] == 0.05 / 36 and local["looks_remaining"] == 36
    assert one(plan(watch_mode="local", alpha_case=0.1, horizon_looks=10, looks_used=4), "R04")["looks_remaining"] == 6
    spent = one(plan(watch_mode="local", looks_used=36), "R04")
    assert spent["state"] == "blocked" and spent["blocked_by"] == "look_budget_spent"
    hosted = one(plan(watch_mode="hosted"), "R04")
    assert hosted["state"] == "blocked" and hosted["blocked_by"] == "owner_decision_D-S08-2"


# ---- R05: the next evidence to collect
def test_r05_additional_data_types_follow_the_gaps_in_the_evidence():
    out = plan(**RICH)
    kinds = {r["evidence_type"]: r for r in routes_of(out, "R05")}
    assert set(kinds) == {"parental_sequencing", "second_unrelated_proband", "rna_or_functional_assay"}  # three present terms meet the floor
    assert all(set(r) >= {"evidence_type", "gene", "expected_effect"} and r["gene"] == "SYNTHG1" for r in kinds.values())
    done = plan(candidates=RICH["candidates"], evidence_counts={"case_level": 2, "segregation": 1, "function": 1})
    assert not routes_of(done, "R05")


def test_r05_re_phenotyping_is_proposed_below_the_s19_floor_and_has_no_gene():
    assert MIN_PRESENT_TERMS == 3
    low = plan(n_hpo_present=MIN_PRESENT_TERMS - 1, evidence_counts={"case_level": 2, "segregation": 1})
    assert [r["evidence_type"] for r in routes_of(low, "R05")] == ["re_phenotyping"] and one(low, "R05")["gene"] is None
    assert not [r for r in routes_of(plan(evidence_counts={"case_level": 2, "segregation": 1}), "R05")]


def test_r05_a_functional_assay_is_only_proposed_for_a_plausible_candidate():
    only_unassessable = plan(
        candidates=[{"gene_symbol": "G", "s06_verdict": "unassessable", "n_case_level_items": 1}], evidence_counts={"case_level": 2, "segregation": 1}
    )
    assert not routes_of(only_unassessable, "R05")


# ---- R06: matchmaking options
def test_r06_matchmaking_options_list_their_costs_for_the_requested_nodes_only():
    out = plan(share_targets=["phenopacket", "mme"], **{k: v for k, v in RICH.items() if k != "share_targets"})
    assert [r["kind"] for r in routes_of(out, "R06")] == ["matchmaking_mme"] and "owner decision" in one(out, "R06")["why"]
    both = plan(**RICH)
    assert [r["kind"] for r in routes_of(both, "R06")] == ["matchmaking_mme", "matchmaking_genematcher"]
    assert "OWNER" in one(both, "R06", "matchmaking_genematcher")["why"]
    assert not routes_of(plan(share_targets=["phenopacket"]), "R06") and not routes_of(plan(), "R06")


# ---- R07: deposit drafts
def test_r07_the_clinvar_draft_needs_a_deposit_attestation_and_a_signoff_and_the_r2_targets_are_deferred():
    assert one(plan(), "R07", "deposit_clinvar_table")["blocked_by"] == "consent_missing"
    assert one(plan(consent={"deposit_live": True}), "R07", "deposit_clinvar_table")["blocked_by"] == "signoff_missing"
    ready = one(plan(consent={"deposit_live": True}, signed_off_items=2), "R07", "deposit_clinvar_table")
    assert ready["state"] == "proposed" and ready["items"] == 2
    assert one(plan(consent={"deposit_live": True, "withdrawn": True}, signed_off_items=2), "R07", "deposit_clinvar_table")["blocked_by"] == "consent_withdrawn"
    assert {r["state"] for r in routes_of(plan(), "R07") if r["kind"] != "deposit_clinvar_table"} == {"deferred"} and len(routes_of(plan(), "R07")) == 4


# ---- R08: cohort discovery
@pytest.mark.parametrize(
    "families, state", [(None, "not_applicable"), (0, "blocked"), (MIN_FAMILIES - 1, "blocked"), (MIN_FAMILIES, "proposed"), (500, "proposed")]
)
def test_r08_the_cohort_route_follows_the_family_floor(families, state):
    route = one(plan(cohort_families=families), "R08")
    assert route["state"] == state and (route.get("blocked_by") == "cohort_too_small") == (state == "blocked")


# ---- R09, R10, R11
def test_r09_match_triage_needs_pasted_replies():
    assert one(plan(), "R09")["state"] == "not_applicable"
    assert one(plan(matches_pasted=3), "R09")["state"] == "proposed" and one(plan(matches_pasted=3), "R09")["matches"] == 3


def test_r10_yield_tracking_is_always_proposed_and_says_whether_an_outcome_is_entered():
    assert one(plan(), "R10")["state"] == "proposed" and one(plan(), "R10")["why"] != one(plan(outcome_entered=True), "R10")["why"]


def test_r11_the_registry_needs_an_earlier_run_and_live_consent():
    assert one(plan(), "R11")["blocked_by"] == "no_baseline_run" and one(plan(), "R11")["resolves_with"] == "first_run"
    assert one(plan(has_baseline_run=True), "R11")["state"] == "proposed"
    assert one(plan(has_baseline_run=True, consent={"withdrawn": True}), "R11")["blocked_by"] == "consent_withdrawn"


# ---- the input is closed and the output is inside the scope guard
def test_the_state_rejects_unknown_fields_values_and_categories():
    for bad in (
        dict(free_text="x"),
        dict(cascade_status="MAYBE"),
        dict(n_hpo_present=-1),
        dict(alpha_case=0),
        dict(alpha_case=1),
        dict(horizon_looks=0),
        dict(share_targets=["email"]),
        dict(watch_mode="cloud"),
    ):
        with pytest.raises(ValueError):
            make(**bad)
    with pytest.raises(RoutingError):
        route_case(make(evidence_counts={"pathway_story": 1}))


def test_the_state_is_immutable():
    state = make()
    with pytest.raises(ValueError):
        state.n_hpo_present = 9  # type: ignore[misc]


def test_the_plan_has_no_forbidden_wording_and_no_identifier():
    text = json.dumps(plan(consent={"deposit_live": True}, signed_off_items=1, cohort_families=40, matches_pasted=2, has_baseline_run=True, **RICH))
    assert scope_lint(json.loads(text)) == []
    for word in ("diag" + "nosis", "patient" + "-ready", "pathogenic call " + "for care"):
        assert word not in text.lower()
