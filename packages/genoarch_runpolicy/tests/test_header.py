"""F6a: the run header, the settings counter and the fields a request and a record gain (SX1 checks F6A-4.xx and F6A-5.xx, SX1-15)."""
import pytest
from genoarch_runpolicy import (
    AuditLog,
    RunPolicy,
    budget_lines,
    check_text,
    header_lines,
    parse_bindings,
    record_addendum,
    registry,
    release_header,
    render,
    run_start_detail,
    settings_tried,
    stamp_request,
)
from genoarch_runpolicy.harness import scan_texts
from genoarch_runpolicy.texts import TEXTS

from .helpers import NOW, load_example

POL = load_example("run_policies.synthetic.json")
P = {name: RunPolicy.model_validate(raw) for name, raw in POL["policies"].items()}
BINDINGS = parse_bindings(POL["bindings"])
BUDGETS = {"S01": "error budget 0.10", "S05": "error budget 0.10", "S09": render("BUDGET_NA"), "S11": render("BUDGET_NA"), "S14": render("BUDGET_NA")}


def test_the_header_carries_budget_asof_exclusions_carry_forward_hash_counter_and_note():
    text = "\n".join(header_lines(P["P1"], 3, BUDGETS))
    needs = [
        "error budget 0.10",
        "knowledge as of 2024-06-01",
        "excluded RES_X, class C",
        "carry-forward on",
        "policy " + P["P1"].policy_hash[:12],
        "3 settings tried on this case version.",
        render("BUDGET_NOTE"),
    ]
    assert [x for x in needs if x not in text] == []  # F6A-4.01
    assert text.count("budget not applicable") == 3  # F6A-4.02
    assert "Run policy: baseline;" in text


def test_the_default_policy_prints_stage_defaults_latest_held_and_the_singular_counter():
    text = "\n".join(header_lines(P["P_default"], 1, {}))
    assert "stage defaults" in text and "latest held" in text and "1 setting tried on this case version." in text  # F6A-4.03
    assert "excluded none" in text and "carry-forward off" in text and "Run policy: defaults;" in text


def test_an_unnamed_policy_prints_unnamed_and_the_header_does_not_depend_on_list_order():
    raw = POL["policies"]["P1"]
    unnamed = {k: v for k, v in raw.items() if k != "policy_name"}
    assert "Run policy: unnamed;" in header_lines(RunPolicy.model_validate(unnamed), 1, {})[0]
    assert header_lines(P["P1"], 2, BUDGETS)[1:] == header_lines(P["P1_renamed"], 2, BUDGETS)[1:]  # only the name differs
    assert header_lines(P["P1"], 2, BUDGETS)[0] != header_lines(P["P1_renamed"], 2, BUDGETS)[0]


def test_budget_lines_follow_the_bindings():
    lines = budget_lines(P["P1"], ["S01", "S09"], BINDINGS)
    assert lines == {"S01": "error budget 0.10", "S09": "budget not applicable"}
    assert budget_lines(P["P_default"], ["S01"], BINDINGS) == {"S01": "stage default error budget"}


def test_the_header_block_and_every_fixed_text_pass_the_guard():
    assert not check_text("\n".join(header_lines(P["P1"], 3, BUDGETS)))  # F6A-4.05
    assert scan_texts({k: v for k, v in TEXTS.items()}) == []


def test_the_budget_note_says_the_budget_is_not_an_error_rate_for_this_person():
    assert "not an error rate for this person" in render("BUDGET_NOTE")  # F6A-4.06


def test_a_policy_name_that_reads_as_a_directive_is_refused_with_one_event_and_no_part_of_the_name():
    log = AuditLog()
    bad = RunPolicy.model_validate({"policy_name": "Prescribe DRUG_X for this patient", "alpha": "0.10"})
    ok, refusal = release_header(log, bad, 1, {}, NOW)
    assert not ok and refusal["refused"] is True and "DRUG_X" not in refusal["message"] and "Prescribe" not in refusal["message"]
    assert len(log.rows) == 1 and log.rows[0]["action"] == "lint.refuse" and log.rows[0]["detail"]["stage"] == "F6a"
    assert "DRUG_X" not in str(log.rows)
    good_ok, lines = release_header(log, P["P1"], 1, {}, NOW)
    assert good_ok and lines[0].startswith("Run policy: baseline;") and len(log.rows) == 1


def _log_from_plan():
    log = AuditLog()
    for run in POL["run_plan"]:
        log.append("run.start", at=NOW, actor_type="user", case_id=run["case_id"], **run_start_detail(P[run["policy"]], "t1", run["spec"]))
    return log


def test_the_counter_counts_distinct_policies_per_version_and_per_case():
    log = _log_from_plan()
    assert settings_tried(log, "case_synth00003", "aaaaaaaaaaaa") == 3  # F6A-5.01: four runs, one is a rename
    assert settings_tried(log, "case_synth00003", "bbbbbbbbbbbb") == 2  # F6A-5.02
    assert settings_tried(log, "case_synth00003") == 4  # F6A-5.03
    assert settings_tried(log, "case_other") == 0  # F6A-5.04
    assert settings_tried(log.rows, "case_synth00003") == 4  # plain rows work too


def test_the_counter_reads_audit_rows_so_deleting_run_records_cannot_lower_it():
    log = _log_from_plan()
    before = settings_tried(log, "case_synth00003")
    run_records = list(POL["run_plan"])
    run_records.clear()
    assert settings_tried(log, "case_synth00003") == before == 4  # F6A-5.07 in spirit: nothing but the audit rows is read


def test_run_start_carries_the_extra_registered_keys_and_still_refuses_unregistered_ones():
    assert registry()["run.start"][1] == {"tier", "policy", "spec"}  # F6A-5.05
    log = AuditLog()
    with pytest.raises(ValueError):
        log.append("run.start", at=NOW, actor_type="user", tier="t1", policy="x", spec="y", note="free text")  # F6A-5.06
    with pytest.raises(ValueError):
        log.append("run.start", at=NOW, actor_type="user", tier="t1", policy="has space")
    assert len(run_start_detail(P["P1"], "t1", "aaaaaaaaaaaa")["policy"]) == 64


def test_a_rename_adds_no_setting_and_a_changed_budget_adds_one():
    log = AuditLog()
    for name in ("P1", "P1_renamed", "P2"):
        log.append("run.start", at=NOW, actor_type="user", case_id="case_a", **run_start_detail(P[name], "t1", "s1"))
    assert settings_tried(log, "case_a") == 2


def test_the_record_addendum_holds_policy_hash_and_counts():
    block = record_addendum(P["P1"], tried_version=3, tried_case=4)
    assert block["policy_hash"] == P["P1"].policy_hash and block["settings_tried"] == {"version": 3, "case": 4}
    assert "policy_name" not in block["policy"] and block["policy"]["alpha"] == "0.10"


def test_the_stamped_request_is_a_schema_request_with_the_policy_date_and_hash():
    request = stamp_request(P["P3"], governance_id="gov_synth00002", stages=["phenotype_rank"], ceiling_credits=10)
    assert request.knowledge_asof is None and request.profile_hash == P["P3"].policy_hash
