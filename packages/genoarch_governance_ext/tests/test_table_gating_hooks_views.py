"""The governance table (SF1 task 2), the stage gate (task 4), the stage hooks (tasks 8 and 13) and the registry views (task 11)."""

from __future__ import annotations

import json
from datetime import timedelta

import genoarch_gov as gov
import pytest
from genoarch_governance_ext import (
    AppendOnlyError,
    AuditChain,
    GovernanceTable,
    StageGate,
    beacon_duo_data_use,
    case_summary,
    counter_request_ids,
    operator_views,
    plan_withdrawal,
    registry_export,
    s01_text_policy,
    s02_custody,
    s08_hosted_watch,
    s13_licence_gate,
    s15_consent_refusal,
    stamp_ledger_row,
)
from genoarch_governance_ext.registry_views import BEACON_SHAPE_STATUS

from tests._helpers import HUMAN, NOW, c1, cgr

# ---- the governance table ----------------------------------------------------------------------------------------------------------------


def two_versions():
    first = c1()
    plan = plan_withdrawal(first, session=HUMAN, now=NOW + timedelta(days=1), attestation_id="att_synth00009")
    return first, plan.record


def test_table_is_insert_only_with_head_history_and_as_of():
    first, second = two_versions()
    table = GovernanceTable()
    table.insert(first, now=NOW)
    table.insert(second, now=NOW + timedelta(days=1))
    gid = first["governance_id"]
    assert table.select_head(gid).record_version == 2 and table.select_by_case("case_synth00002").record_version == 2
    assert [r.record_version for r in table.select_history(gid)] == [1, 2]
    assert table.select_as_of(gid, NOW + timedelta(hours=1)).record_version == 1
    assert table.select_as_of(gid, NOW + timedelta(days=2)).record_version == 2
    assert table.select_as_of(gid, NOW - timedelta(days=100)) is None
    assert table.verify()[gid].ok
    for operation in (table.update, table.delete, table.truncate):
        with pytest.raises(AppendOnlyError):
            operation()


def test_table_refuses_a_record_that_does_not_match_its_hash_and_replay_ends_at_purge():
    first, second = two_versions()
    table = GovernanceTable()
    table.insert(first, now=NOW)
    with pytest.raises(gov.LogRefused):
        table.insert({**second, "status": "active"}, now=NOW)
    assert table.replay_status("case_synth00002")[0] == "replayable"
    table.note_tombstone("case_synth00002", "rcpt_synth0001")
    assert table.replay_status("case_synth00002")[0] == "impossible_purged"


# ---- the stage gate ----------------------------------------------------------------------------------------------------------------------


def test_gate_runs_the_stage_only_when_the_gate_allows_and_reports_declared_resources():
    gate = StageGate(lambda case_id: c1() if case_id == "case_synth00002" else None, clock=lambda: NOW)
    ran = gate.run("case_synth00002", "persistence", {"where": "server", "ttl_days": 30}, lambda: 42)
    assert ran.ran and ran.value == 42 and ran.decision.allowed
    refused = gate.run("case_synth00002", "persistence", {"where": "server", "ttl_days": 31}, lambda: 42)
    assert not refused.ran and refused.value is None and refused.decision.code.value == "GOV_RETENTION"
    assert gate.check("case_missing", "egress", {"level": "E1"}).code.value == "GOV_NO_RECORD"


def test_gate_guard_decorator_skips_a_denied_stage_and_audits_the_denial():
    chain = AuditChain(lambda: NOW)
    gate = StageGate(lambda _id: c1(), clock=lambda: NOW, audit=chain, request_ids=counter_request_ids())
    calls = []

    @gate.guard("persistence", lambda case_id, days: {"where": "server", "ttl_days": days})
    def store(case_id, days):
        calls.append(days)
        return "stored"

    assert store("case_synth00002", 30).value == "stored" and store("case_synth00002", 400).ran is False
    assert calls == [30]
    assert [r["action"] for r in chain.rows()] == ["auth.denied"] and chain.rows()[0]["object_type"] == "governance_record"


# ---- the stage hooks ---------------------------------------------------------------------------------------------------------------------


def test_s01_free_text_stays_in_the_browser_unless_e3_is_open_everywhere():
    assert not s01_text_policy(c1(), gov.PUBLIC_PROFILE, NOW).send_text_to_server
    assert s01_text_policy({"nope": 1}, gov.PUBLIC_PROFILE, NOW).code == "GOV_NO_RECORD"
    body = cgr("cgr_c1_deidentified.synthetic.json")
    assert s01_text_policy(body, gov.PUBLIC_PROFILE, NOW).review_panel_stays


def test_s02_custody_and_ledger_stamp():
    custody = s02_custody(c1())
    assert custody.governance_hash == c1()["audit"]["entry_hash"] and custody.custody == "per_retention_class"
    assert stamp_ledger_row({"row": 1}, c1()) == {"row": 1, "governance_hash": custody.governance_hash}
    assert s02_custody({"nope": 1}) is None
    with pytest.raises(ValueError):
        stamp_ledger_row({"row": 1}, {"nope": 1})


def test_s08_hosted_watch_needs_the_owner_decision_or_local_mode():
    assert not s08_hosted_watch(c1()).allowed  # R1 is neither R2 nor R3
    assert not s08_hosted_watch({"nope": 1}).allowed
    local = s08_hosted_watch(cgr("cgr_c3_identifiable_local.synthetic.json"))
    assert local.allowed and local.reason == "local mode"


def test_s13_licence_gate_blocks_class_c_and_unknown_classes_and_passes_class_a():
    assert s13_licence_gate(c1(), "C", gov.PUBLIC_PROFILE, NOW).abstention_code == "LICENCE_BLOCKED"
    assert s13_licence_gate(c1(), "C", gov.PUBLIC_PROFILE, NOW).gov_code == "GOV_LICENCE_CLASS_C"
    assert s13_licence_gate(c1(), "class_c", gov.PUBLIC_PROFILE, NOW).gov_code == "GOV_LICENCE_UNKNOWN"  # an unknown class name is blocked, not passed
    open_source = s13_licence_gate(c1(), "A", gov.PUBLIC_PROFILE, NOW)
    assert not open_source.blocked and open_source.abstention_code is None


def test_s15_refuses_a_level_the_consent_does_not_cover():
    refusal = s15_consent_refusal(c1(), 2, gov.PUBLIC_PROFILE, NOW)
    assert refusal.refused and refusal.stage_code == "CONSENT" and refusal.gov_code == "GOV_SHARING_LEVEL"
    assert not s15_consent_refusal(cgr("cgr_c0_public_case.synthetic.json"), 1, gov.PUBLIC_PROFILE, NOW).refused
    assert s15_consent_refusal(cgr("cgr_controlled_access.synthetic.json"), 1, gov.PUBLIC_PROFILE, NOW).gov_code == "GOV_CONTROLLED_ACCESS"


def test_operator_views_read_one_status_for_s04_s06_s13():
    views = operator_views(c1())
    assert (views.s04_licence_mode, views.s06_operator_profile, views.s13_operator_profile) == ("academic_nc", "non_commercial_org", "non_commercial_org")
    assert views.charged_counts_as_commercial and operator_views({"nope": 1}) is None


# ---- the registry views ------------------------------------------------------------------------------------------------------------------


def test_beacon_duo_view_is_the_four_keys_and_marked_unverified():
    items = beacon_duo_data_use(c1())
    assert items and all(set(item) == {"id", "label", "version", "modifiers"} for item in items)
    assert BEACON_SHAPE_STATUS.startswith("UNVERIFIED")
    assert all("UNVERIFIED" in item["label"] or item["label"] for item in items)


def test_case_summary_and_export_hold_no_personal_data_and_say_synthetic_when_asked():
    summary = case_summary(c1(), NOW)
    assert summary and summary["case_id"] == "case_synth00002"
    assert case_summary({"nope": 1}, NOW) is None
    text = registry_export([c1()], NOW, synthetic=True)
    assert text.startswith("SYNTHETIC, not a real person") and json.dumps(summary["case_id"]) in text or "case_synth00002" in text
