"""SX1-15 / SX1-D6: the policy fields that S15 and S17 carry."""

import json

import pytest
from genoarch_entry_ext import header_fields as H
from genoarch_entry_ext.registry import UnifiedAuditLog
from genoarch_report.model import Methods
from genoarch_runpolicy import parse_policy, run_start_detail

from ._data import AT, PACKAGES

CASE, SPEC = "case_synth0001", "spec_synth_v1"
POLICY = parse_policy({"policy_name": "Baseline", "alpha": "0.10"})
RENAMED = parse_policy({"policy_name": "Renamed", "alpha": "0.10"})
OTHER = parse_policy({"policy_name": "Other", "alpha": "0.20"})
BUDGETS = {"S01": "error budget 0.10", "S09": "budget not applicable"}


def start(log, policy, spec=SPEC, case=CASE):
    log.append("run.start", at=AT, actor_type="user", case_id=case, **run_start_detail(policy, "lab", spec))


def test_the_label_and_the_default_source():
    assert H.COUNTER_SOURCE == "audit_chain"
    log = UnifiedAuditLog()
    start(log, POLICY)
    assert H.policy_fields(POLICY, case_id=CASE, spec=SPEC, log=log, budgets=BUDGETS, at=AT).labels == ("DEFAULT_ASSUMED SX1-D6(a)",)


def test_the_counter_counts_distinct_policies_and_a_rename_adds_none():
    log = UnifiedAuditLog()
    for policy in (POLICY, RENAMED, OTHER):
        start(log, policy)
    start(log, OTHER, spec="spec_synth_v2")
    assert RENAMED.policy_hash == POLICY.policy_hash
    fields = H.policy_fields(OTHER, case_id=CASE, spec=SPEC, log=log, budgets=BUDGETS, at=AT)
    assert dict(fields.settings_tried) == {"version": 2, "case": 2}
    assert fields.stamp["settings_tried"] == {"version": 2, "case": 2} and fields.stamp["policy_hash"] == OTHER.policy_hash
    assert any("2 settings" in line or "tried" in line for line in fields.header_lines)


def test_option_b_run_records_changes_the_output_when_a_record_is_deleted():
    log = UnifiedAuditLog()
    for policy in (POLICY, OTHER):
        start(log, policy)
    records = [{"case_id": CASE, "spec": SPEC, "policy_hash": POLICY.policy_hash}, {"case_id": CASE, "spec": SPEC, "policy_hash": OTHER.policy_hash}]
    chain = H.count_settings(log.rows, CASE, SPEC)
    deleted = H.count_settings(log.rows, CASE, SPEC, source="run_records", run_records=records[:1])
    assert chain == {"version": 2, "case": 2} and deleted == {"version": 1, "case": 1}  # deletion lowers option b and cannot lower option a
    with pytest.raises(ValueError):
        H.count_settings(log.rows, CASE, SPEC, source="none")


def test_the_header_lines_pass_the_guard_and_carry_the_budget_note():
    log = UnifiedAuditLog()
    start(log, POLICY)
    fields = H.policy_fields(POLICY, case_id=CASE, spec=SPEC, log=log, budgets=BUDGETS, at=AT)
    assert fields.ok and any("not an error rate for this person" in line for line in fields.header_lines)
    assert fields.header_lines[0].count(POLICY.policy_hash[:12]) == 1
    assert H.s15_header(fields) == list(fields.header_lines)


def test_a_policy_name_that_reads_as_a_directive_is_refused_with_no_part_of_it():
    log = UnifiedAuditLog()
    bad = parse_policy({"policy_name": "give 5 mg daily", "alpha": "0.10"})
    start(log, bad)
    fields = H.policy_fields(bad, case_id=CASE, spec=SPEC, log=log, budgets=BUDGETS, at=AT)
    assert fields.ok is False and fields.header_lines == () and "5 mg" not in json.dumps(fields.refusal, default=str)
    assert [r["action"] for r in log.rows][-1] == "lint.refuse"
    with pytest.raises(ValueError):
        H.methods_block({}, fields)
    with pytest.raises(ValueError):
        H.s15_header(fields)


def test_the_s17_methods_block_accepts_the_policy_under_one_key_and_keeps_its_own_fields():
    report = json.loads((PACKAGES / "genoarch_report" / "examples" / "s17_report.synthetic.json").read_text(encoding="utf-8"))
    log = UnifiedAuditLog()
    start(log, POLICY)
    fields = H.policy_fields(POLICY, case_id=CASE, spec=SPEC, log=log, budgets=BUDGETS, at=AT)
    merged = H.methods_block(report["methods"], fields)
    model = Methods.model_validate(merged)
    assert model.rule == report["methods"]["rule"] and model.model_extra[H.METHODS_KEY]["policy_hash"] == POLICY.policy_hash
    assert merged[H.METHODS_KEY]["labels"] == ["DEFAULT_ASSUMED SX1-D6(a)"]
    with pytest.raises(ValueError):
        H.methods_block(merged, fields)  # never overwrites
    assert H.METHODS_KEY not in report["methods"]  # the input was not changed
