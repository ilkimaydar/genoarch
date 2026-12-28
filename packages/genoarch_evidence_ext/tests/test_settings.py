"""One test per owner decision: the default is labelled DEFAULT_ASSUMED with its id, and another value changes the output (R13 brief item 9)."""

from __future__ import annotations

import pytest
from genoarch_curation import SYNTHETIC_TABLES, BridgeInput, Decision, PointTables, S03Variant
from genoarch_curation.workspace import DecisionRefused
from genoarch_evidence.entered import screen_user_evidence
from genoarch_evidence_ext import (
    DECISIONS,
    DEFAULT_SETTINGS,
    ConstraintRow,
    HaploRow,
    ReviewRefused,
    RunContext,
    SettingRefused,
    build_sidecar,
    combine_from_reads,
    draft_case_evidence,
    export_stub,
    form_for,
    gate_use,
    gene_context,
    read_g2p_snapshot,
    read_open_targets_rows,
    resolve_policy,
    retrieve_splice_scores,
)

from .helpers import AS_OF, VARIANT, accepted_workspace, clock, example_doc, g2p_input, settings_with, splice_transport


def test_every_decision_has_a_default_inside_its_own_list_and_is_undecided():
    assert len(DECISIONS) == 9
    for decision in DECISIONS.values():
        assert decision.default in decision.options and len(decision.options) >= 2
        assert decision.owner_status == "OWNER_HAS_NOT_DECIDED"
        assert DEFAULT_SETTINGS.label(decision.decision_id) == "DEFAULT_ASSUMED"
        assert DEFAULT_SETTINGS.stamp(decision.decision_id)["decision_id"] == decision.decision_id


def test_a_value_outside_the_list_is_refused_without_echoing_it():
    with pytest.raises(SettingRefused) as info:
        DEFAULT_SETTINGS.with_value("S04:O1", "zzz_not_an_option")
    assert "zzz_not_an_option" not in str(info.value)
    with pytest.raises(SettingRefused):
        DEFAULT_SETTINGS.with_value("NOT:A_DECISION", "x")


def test_a_changed_value_is_labelled_caller_set():
    for decision_id, decision in DECISIONS.items():
        other = next(o for o in decision.options if o != decision.default)
        assert settings_with(decision_id, other).label(decision_id) == "CALLER_SET"
        assert settings_with(decision_id, other).label("S04:O1" if decision_id != "S04:O1" else "S04:O3") == "DEFAULT_ASSUMED"


def test_o1_credits_rule_changes_the_gate():
    ctx = RunContext(mode="academic_nc", charging=True)
    default = gate_use("revel", ctx)
    other = gate_use("revel", ctx, settings=settings_with("S04:O1", "no_persisted_class_d_points"))
    assert (default.allowed, default.reason) == (False, "CREDITS_ON_NC_RUN")
    assert other.allowed is True
    persisted = gate_use("revel", RunContext(mode="academic_nc", persists_derived_points=True), settings=settings_with("S04:O1", "no_persisted_class_d_points"))
    assert persisted.allowed is False


def test_o3_gnomad_class_changes_the_context_licence_block():
    args = (["HGNC:1001"], [ConstraintRow("HGNC:1001", "v4.1.1", 0.2)], [HaploRow("HGNC:1001", "2026-06-01", 3)])
    default = gene_context(*args, as_of=AS_OF)
    other = gene_context(*args, as_of=AS_OF, settings=settings_with("S04:O3", "A"))
    assert default["licence"]["gnomad"]["class"] == "C" and default["licence"]["gnomad"]["taint"] == "share_alike"
    assert other["licence"]["gnomad"]["class"] == "A" and other["licence"]["gnomad"]["taint"] != "share_alike"
    assert default["decisions"][0]["decision_id"] == "S04:O3"


def test_wording_review_changes_the_form_status():
    assert form_for("PS3").wording_status == "DRAFT_PENDING_REVIEW"
    assert form_for("PS3", settings_with("S04:WORDING_REVIEW", "reviewed_by_owner")).wording_status == "REVIEWED_BY_OWNER"


def test_d2_merged_enum_changes_the_lane_gate_for_a_commercial_profile():
    variants = [S03Variant.from_dict(v) for v in example_doc()["variants"]]
    kwargs = dict(clock=clock, licence_mode="academic_nc", operator_profile="commercial", release="SYN-REL-1", egress_gate_passed=True)
    default = retrieve_splice_scores(variants, splice_transport(), **kwargs)
    other = retrieve_splice_scores(variants, splice_transport(), settings=settings_with("SB4:D2", "merged_enum"), **kwargs)
    assert default["retrieval"]["code"] == "SOURCE_NOT_ADMITTED"
    assert other["retrieval"]["code"] == "OK"
    assert default["decisions"][0]["decision_id"] == "SB4:D2" and default["decisions"][0]["label"] == "DEFAULT_ASSUMED"


def test_d4_source_option_changes_which_rows_are_read():
    data, pin = g2p_input()
    rows = [{"hgnc_id": "HGNC:1001", "disease_id": "SYN:D1", "allelicRequirements": ["mono"], "variantFunctionalConsequence": ["lof"]}]
    alt = settings_with("SB4:D4", "open_targets_rows")
    assert not read_g2p_snapshot(data, pin, archive_date="2026-06-01").refused
    assert read_g2p_snapshot(data, pin, archive_date="2026-06-01", settings=alt).report["abstentions"][0]["code"] == "SOURCE_NOT_SELECTED"
    assert read_open_targets_rows(rows, release="OT-SYN-1", archive_date="2026-06-01").report["abstentions"][0]["code"] == "SOURCE_NOT_SELECTED"
    read = read_open_targets_rows(rows, release="OT-SYN-1", archive_date="2026-06-01", settings=alt)
    assert not read.refused
    assert combine_from_reads([read], SYNTHETIC_TABLES, settings=alt)["genes"][0]["records"][0]["source"] == "open_targets"
    assert combine_from_reads([read_g2p_snapshot(data, pin, archive_date="2026-06-01")], SYNTHETIC_TABLES)["genes"][0]["records"][0]["source"] == "g2p"


def test_d5_level_source_changes_the_draft_points():
    inp = BridgeInput.from_dict(
        {
            "variant": VARIANT,
            "gene": "GENE_A",
            "s02": {"state": "OK", "permits": {"denovo": True}},
            "s16": {"origin": "de_novo_candidate", "segregation": {"status": "NOT_APPLICABLE"}},
            "person": {},
            "as_of": AS_OF,
        }
    )
    tables = PointTables(ruleset="SYN", ps2={"L_high": 4, "L_mid": 2})
    kwargs = dict(s05_score=0.8, cutoffs=[(0.7, "L_high"), (0.4, "L_mid")])
    default = draft_case_evidence(inp, tables, **kwargs)
    other = draft_case_evidence(inp, tables, settings=settings_with("SB4:D5", "band_s05_score"), **kwargs)
    assert default["drafts"][0]["points"] is None and default["level_source"] == "none"
    assert other["drafts"][0]["points"] == 4 and other["level_source"] == "banded_from_uncalibrated_score"
    assert other["level_notes"][0]["code"] == "LEVEL_FROM_UNCALIBRATED_BAND"


def test_d6_reviewer_policy_changes_the_workspace():
    assert resolve_policy(DEFAULT_SETTINGS) == "single"
    assert resolve_policy(DEFAULT_SETTINGS, "two_person") == "two_person"
    always = settings_with("SB4:D6", "two_person_always")
    assert resolve_policy(always) == "two_person"
    with pytest.raises(ReviewRefused) as info:
        resolve_policy(always, "single")
    assert info.value.record["code"] == "TWO_PERSON_REQUIRED"
    ws, _ = accepted_workspace(always)
    assert ws.output("2026-12-11T00:00:00Z")["policy"] == "two_person" and ws.output("2026-12-11T00:00:00Z")["to_s04"] == []


def test_d7_raise_rule_changes_the_outcome_of_a_raise():
    ws, _ = accepted_workspace(accept=False)
    bound = ws.item("item_1").payload_sha256
    with pytest.raises(DecisionRefused) as info:
        ws.decide(
            Decision(
                item_id="item_1",
                seq=ws.log.next_seq,
                actor="rev_A",
                at="2026-12-03T10:00:00Z",
                action="modify",
                reason_code="PHENOTYPE_STATED",
                bound_sha256=bound,
                modified_points=4,
            )
        )
    assert "RAISE_NOT_ALLOWED" in str(info.value) or getattr(info.value, "code", "") == "RAISE_NOT_ALLOWED"
    with pytest.raises(ReviewRefused) as other:
        resolve_policy(settings_with("SB4:D7", "raise_within_ruleset_max"))
    assert other.value.record["code"] == "SETTING_NOT_BUILT" and "SB4:D7" in other.value.record["message"]


def test_d8_export_option_changes_the_stub():
    ws, _ = accepted_workspace()
    from genoarch_evidence_ext import review_output

    hand_off = review_output(ws, "2026-12-11T00:00:00Z", {"SYN-CASE-1": "pmid:90000001"})["s04_hand_off"]
    sidecar = build_sidecar(hand_off, as_of=AS_OF)
    default = export_stub(sidecar, "seqr")
    other = export_stub(sidecar, "seqr", settings_with("SB4:D8", "sidecar_and_export_stubs"))
    assert default["kind"] == "refused" and default["items"] == []
    assert other["kind"] == "stub" and other["items"][0]["item_id"] == "item_1"
    assert set(other["items"][0]) == {"item_id", "statement_digest"}
    assert screen_user_evidence(hand_off["items"], variant_ids={VARIANT}, run_as_of=AS_OF).accepted
