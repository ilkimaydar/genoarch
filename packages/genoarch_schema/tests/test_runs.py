import csv
import json
import os
from pathlib import Path

import pytest
from genoarch_schema.canonical import canonical_json
from genoarch_schema.governance import GovCode
from genoarch_schema.runs import (
    NON_TERMINAL_STATUSES,
    RUN_RULES,
    SL06_DENY_REASONS,
    WES_STATE_TABLE,
    Credits,
    Denial,
    Failure,
    FailureClass,
    Placement,
    RunRecord,
    RunRequest,
    RunStatus,
    StageRun,
    StageStatus,
    StageTransition,
    Tolerance,
    WesState,
    denial_kind,
    map_wes_state,
)
from pydantic import ValidationError

from ._fixtures import AT, error_types
from ._golden import assert_golden

HEX_A = "a" * 64
HEX_B = "b" * 64
SPEC_DIR = os.environ.get("GENOARCH_SPEC_DIR")


def request(**overrides) -> dict:
    base = {"governance_id": "gov_synth00001", "stages": ["structure_resolve", "phenotype_rank"], "ceiling_credits": 120}
    base.update(overrides)
    return base


ABSTENTION = {"reason": "no_evidence_found", "detail": "no record found for 2 of 5 genes", "resolves_with": [{"action": "run_test", "quantity": 1}]}
DENIAL = {"code": "insufficient_credits", "detail": "GPU stages need a funded tier", "resolves_with": [{"action": "buy_credits", "quantity": 10}]}
FAILURE = {"class": "infrastructure", "retryable": True}
# One coherent minimal record per status (what each status needs and forbids).
BY_STATUS = {
    "PENDING": {"attempt": 0, "input_hash": None},
    "READY": {"attempt": 0},
    "RUNNING": {"attempt": 1},
    "SUCCEEDED": {"attempt": 1, "output_hash": HEX_B, "credits": {"reserved": 2, "settled": 1}},
    "ABSTAINED": {"attempt": 1, "output_hash": HEX_B, "abstention": ABSTENTION, "credits": {"reserved": 3, "settled": 3}},
    "SKIPPED": {"attempt": 0},
    "FAILED": {"attempt": 1, "failure": FAILURE},
    "BLOCKED": {"attempt": 0},
    "DENIED": {"attempt": 0, "denial": DENIAL, "determinism_class": "not_applicable", "credits": {"reserved": 0, "settled": 0}},
    "CANCELLING": {"attempt": 1, "credits": {"reserved": 4, "settled": 1}},
    "CANCELLED": {"attempt": 1, "credits": {"reserved": 4, "settled": 2}},
}


def stage_run(status: str = "SUCCEEDED", **overrides) -> dict:
    base = {
        "stage": "phenotype_rank", "version": "1.0.0", "attempt_group": "g1", "attempt": 1, "status": status, "determinism_class": "exact",
        "input_hash": HEX_A, "credits": {"reserved": 1, "settled": 0},
    }
    base.update(BY_STATUS.get(status, {}))
    base.update(overrides)
    return base


def record(**overrides) -> dict:
    base = {
        "run_id": "run_df3125029a50", "status": "PARTIAL", "request": request(), "environment": {"platform": "Linux", "python": "3.13.18"},
        "stage_runs": [stage_run("SUCCEEDED"), stage_run("DENIED", stage="structure_resolve")],
    }
    base.update(overrides)
    return base


def broken(status: str, **overrides) -> dict:
    """A record for `status` with a change that breaks one rule; a None value deletes the key."""
    data = stage_run(status)
    for key, value in overrides.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    return data


# ---- enums -----------------------------------------------------------------------------------------------------------------


def test_stage_statuses_are_a10s_nine_plus_cancelling_and_cancelled():
    assert [s.value for s in StageStatus] == [
        "PENDING", "READY", "RUNNING", "SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED", "CANCELLING", "CANCELLED",
    ]


def test_run_status_placement_and_failure_class_values():
    assert [s.value for s in RunStatus] == ["RUNNING", "COMPLETE", "PARTIAL", "FAILED", "CANCELLED"]
    assert [p.value for p in Placement] == ["t0_client", "t1_api", "t2_gpu", "t3_job"]
    assert [f.value for f in FailureClass] == ["stage_error", "infrastructure", "preempted", "timeout"]


def test_non_terminal_statuses_are_the_four_that_can_still_change():
    assert NON_TERMINAL_STATUSES == {StageStatus.PENDING, StageStatus.READY, StageStatus.RUNNING, StageStatus.CANCELLING}


# ---- Credits, Tolerance, Failure, Denial -----------------------------------------------------------------------------------


def test_credits_take_integers_or_finite_floats_and_keep_their_type():
    c = Credits.model_validate({"reserved": 2, "settled": 0.125})
    assert (c.reserved, c.settled) == (2, 0.125) and isinstance(c.reserved, int)


@pytest.mark.parametrize("value", [-1, -0.001, float("nan"), float("inf"), "1", True, None])
def test_credits_reject_negative_non_finite_and_non_numbers(value):
    with pytest.raises(ValidationError):
        Credits.model_validate({"reserved": value, "settled": 0})


@pytest.mark.parametrize("rel", [0, -1e-9, 1.5, float("nan"), float("inf"), "1e-12", True, None])
def test_tolerance_rel_must_be_a_number_above_zero_and_at_most_one(rel):
    with pytest.raises(ValidationError):
        Tolerance.model_validate({"rel": rel})


def test_tolerance_accepts_the_sf6_example_value():
    assert Tolerance.model_validate({"rel": 1e-12}).rel == 1e-12


def test_failure_uses_class_as_its_json_name():
    f = Failure.model_validate({"class": "timeout", "retryable": False})
    assert f.failure_class is FailureClass.TIMEOUT
    assert Failure(failure_class="timeout", retryable=False) == f
    assert f.model_dump(mode="json", by_alias=True) == {"class": "timeout", "retryable": False}


@pytest.mark.parametrize("data", [{"class": "oom", "retryable": True}, {"class": "timeout", "retryable": "yes"}, {"class": "timeout"}, {"retryable": True}])
def test_failure_rejects_bad_class_non_bool_and_missing_fields(data):
    with pytest.raises(ValidationError):
        Failure.model_validate(data)


def test_denial_accepts_every_gov_code_and_every_sl06_reason():
    for code in [*GovCode.__members__, *SL06_DENY_REASONS]:
        assert Denial.model_validate({"code": code}).resolves_with == []


@pytest.mark.parametrize("code", ["", "x", "1abc", "has space", "a" * 65, "GOV@X"])
def test_denial_code_must_be_well_formed(code):
    with pytest.raises(ValidationError):
        Denial.model_validate({"code": code})


def test_denial_kind_names_the_source_of_a_code():
    assert denial_kind("GOV_RETENTION") == "gov"
    assert denial_kind("byok_missing") == "sl06"
    assert denial_kind("F6_SOMETHING") == "other"
    assert all(denial_kind(c) == "gov" for c in GovCode.__members__) and all(denial_kind(c) == "sl06" for c in SL06_DENY_REASONS)


def test_denial_detail_is_screened_like_an_abstention_detail():
    with pytest.raises(ValidationError) as caught:
        Denial.model_validate({"code": "byok_missing", "detail": "ask jane" + AT + "example.org"})
    assert error_types(caught.value) == ["ST-01"]
    assert Denial.model_validate({"code": "byok_missing"}).detail is None


# ---- RunRequest ------------------------------------------------------------------------------------------------------------


def test_request_sorts_and_keeps_distinct_stages_and_byok_providers():
    r = RunRequest.model_validate(request(stages=["b_stage", "a_stage", "b_stage"], byok=["zeta_ai", "alphagenome", "zeta_ai"]))
    assert r.stages == ["a_stage", "b_stage"] and r.byok == ["alphagenome", "zeta_ai"]


def test_request_defaults_and_round_trip():
    r = RunRequest.model_validate(request())
    assert (r.profile_hash, r.knowledge_asof, r.byok) == (None, None, [])
    assert RunRequest.model_validate_json(r.model_dump_json()) == r


@pytest.mark.parametrize(
    "change",
    [
        {"governance_id": "GOV_1"}, {"governance_id": "gov_short"}, {"governance_id": "case_synth00001"}, {"profile_hash": "sha256:" + HEX_A},
        {"profile_hash": HEX_A[:-1]}, {"stages": []}, {"stages": ["Bad Name"]}, {"stages": [f"stage_{i}" for i in range(31)]}, {"knowledge_asof": "2026-13-01"},
        {"knowledge_asof": "20261201"}, {"ceiling_credits": -1}, {"ceiling_credits": "120"}, {"ceiling_credits": None},
        {"byok": ["sk-" + "a1b2c3d4" * 4]}, {"byok": ["AlphaGenome"]}, {"byok": ["a"]}, {"byok": [f"prov_{i}" for i in range(11)]},
    ],
)
def test_request_fields_are_checked(change):
    with pytest.raises(ValidationError):
        RunRequest.model_validate(request(**change))


def test_request_has_no_field_that_could_hold_a_key():
    for name in ("byok_key", "api_key", "token", "keys"):
        with pytest.raises(ValidationError) as caught:
            RunRequest.model_validate(request(**{name: "YOUR_TOKEN_HERE"}))
        assert error_types(caught.value) == ["extra_forbidden"]


def test_request_error_does_not_echo_a_key_shaped_provider():
    shaped = "sk-" + "a1b2c3d4" * 4
    with pytest.raises(ValidationError) as caught:
        RunRequest.model_validate(request(byok=[shaped]))
    assert shaped not in str(caught.value)


# ---- StageRun: one valid record per status ---------------------------------------------------------------------------------


@pytest.mark.parametrize("status", sorted(BY_STATUS))
def test_a_coherent_record_is_valid_for_every_status(status):
    run = StageRun.model_validate(stage_run(status))
    assert run.status is StageStatus(status)
    assert StageRun.model_validate_json(run.model_dump_json(by_alias=True)) == run


def test_every_status_has_a_coherent_record_in_this_table():
    assert sorted(BY_STATUS) == sorted(s.value for s in StageStatus)


def test_optional_fields_default_to_none():
    run = StageRun.model_validate(stage_run("READY"))
    assert (run.placement, run.failure, run.denial, run.abstention, run.seed, run.tolerance, run.container, run.output_hash) == (None,) * 8


def test_seed_accepts_the_full_unsigned_64_bit_range_exactly():
    assert StageRun.model_validate(stage_run(seed=12655672608161816920)).seed == 12655672608161816920
    assert StageRun.model_validate(stage_run(seed=2**64 - 1)).seed == 2**64 - 1
    assert json.loads(StageRun.model_validate(stage_run(seed=2**64 - 1)).model_dump_json())["seed"] == 2**64 - 1


@pytest.mark.parametrize("seed", [-1, 2**64, 1.5, "7", True])
def test_seed_outside_unsigned_64_bit_or_not_an_integer_is_rejected(seed):
    with pytest.raises(ValidationError):
        StageRun.model_validate(stage_run(seed=seed))


@pytest.mark.parametrize(
    "change",
    [
        {"stage": "Stage"}, {"version": "1.0"}, {"attempt_group": ""}, {"attempt_group": "a b"}, {"attempt": -1}, {"attempt": 100}, {"attempt": "1"},
        {"status": "DONE"}, {"status": "succeeded"}, {"placement": "t4_gpu"}, {"determinism_class": "random"}, {"container": HEX_A},
        {"container": "sha256:" + HEX_A[:-1]}, {"input_hash": "sha256:" + HEX_A}, {"engine_state_raw": "RUNNING"},
    ],
)
def test_stage_run_fields_are_checked(change):
    with pytest.raises(ValidationError):
        StageRun.model_validate(stage_run(**change))


def test_stage_run_accepts_a_container_digest_and_placement():
    run = StageRun.model_validate(stage_run(container="sha256:" + HEX_B, placement="t2_gpu"))
    assert run.placement is Placement.T2_GPU and run.container == "sha256:" + HEX_B


# ---- StageRun: the status rules (one negative test per rule) ----------------------------------------------------------------


def rule_of(data: dict) -> list[str]:
    with pytest.raises(ValidationError) as caught:
        StageRun.model_validate(data)
    return error_types(caught.value)


def test_rn_01_abstention_present_exactly_when_abstained():
    assert rule_of(broken("ABSTAINED", abstention=None)) == ["RN-01"]
    assert rule_of(broken("SUCCEEDED", abstention=ABSTENTION)) == ["RN-01"]


def test_rn_02_denial_present_exactly_when_denied():
    assert rule_of(broken("DENIED", denial=None)) == ["RN-02"]
    assert rule_of(broken("FAILED", denial=DENIAL)) == ["RN-02"]


def test_rn_03_failure_present_exactly_when_failed():
    assert rule_of(broken("FAILED", failure=None)) == ["RN-03"]
    assert rule_of(broken("SUCCEEDED", failure=FAILURE)) == ["RN-03"]


def test_rn_04_output_hash_present_exactly_when_succeeded_or_abstained():
    assert rule_of(broken("SUCCEEDED", output_hash=None)) == ["RN-04"]
    assert rule_of(broken("ABSTAINED", output_hash=None)) == ["RN-04"]
    assert rule_of(broken("FAILED", output_hash=HEX_B)) == ["RN-04"]
    assert rule_of(broken("DENIED", output_hash=HEX_B)) == ["RN-04"]


@pytest.mark.parametrize("status", ["PENDING", "READY", "RUNNING", "SKIPPED", "FAILED", "BLOCKED", "DENIED"])
def test_rn_05_no_credits_are_settled_unless_the_stage_was_paid_for(status):
    assert rule_of(broken(status, credits={"reserved": 2, "settled": 1})) == ["RN-05"]


@pytest.mark.parametrize("status", ["SUCCEEDED", "ABSTAINED", "CANCELLING", "CANCELLED"])
def test_settled_credits_are_allowed_for_the_four_paid_statuses(status):
    assert StageRun.model_validate(broken(status, credits={"reserved": 5, "settled": 2.5})).credits.settled == 2.5


def test_rn_06_tolerance_present_exactly_when_the_class_is_tolerance():
    assert rule_of(broken("SUCCEEDED", determinism_class="tolerance")) == ["RN-06"]
    assert rule_of(broken("SUCCEEDED", tolerance={"rel": 1e-12})) == ["RN-06"]
    ok = StageRun.model_validate(broken("SUCCEEDED", determinism_class="tolerance", tolerance={"rel": 1e-12}))
    assert ok.tolerance.rel == 1e-12


@pytest.mark.parametrize("status", ["SUCCEEDED", "ABSTAINED", "FAILED", "DENIED"])
def test_rn_07_input_hash_is_required_once_a_stage_has_a_result(status):
    assert rule_of(broken(status, input_hash=None)) == ["RN-07"]


@pytest.mark.parametrize("status", ["PENDING", "READY", "SKIPPED", "BLOCKED", "RUNNING", "CANCELLING", "CANCELLED"])
def test_input_hash_is_optional_before_a_result_exists(status):
    assert StageRun.model_validate(broken(status, input_hash=None)).input_hash is None


@pytest.mark.parametrize("status", ["RUNNING", "SUCCEEDED", "ABSTAINED", "FAILED"])
def test_rn_08_a_claimed_stage_has_attempt_at_least_one(status):
    assert rule_of(broken(status, attempt=0)) == ["RN-08"]


@pytest.mark.parametrize("status", ["PENDING", "READY", "SKIPPED", "BLOCKED", "DENIED"])
def test_attempt_zero_is_valid_before_a_worker_claims_the_stage(status):
    assert StageRun.model_validate(broken(status, attempt=0)).attempt == 0


# ---- RunRecord -------------------------------------------------------------------------------------------------------------


def test_record_is_valid_and_keeps_row_order():
    rec = RunRecord.model_validate(record(stage_runs=[stage_run("DENIED", stage="structure_resolve"), stage_run("SUCCEEDED")]))
    assert [r.stage for r in rec.stage_runs] == ["structure_resolve", "phenotype_rank"]


def test_record_round_trips_through_json_with_the_class_alias():
    rec = RunRecord.model_validate(record(stage_runs=[stage_run("FAILED", attempt_group="g1"), stage_run("SUCCEEDED", attempt=2)]))
    text = rec.model_dump_json(by_alias=True)
    assert '"class":"infrastructure"' in text
    assert RunRecord.model_validate_json(text) == rec


def test_record_with_no_stage_runs_and_no_pins_is_a_valid_new_run():
    rec = RunRecord.model_validate({"run_id": "run_abcdefgh", "status": "RUNNING", "request": request()})
    assert (rec.stage_runs, rec.resource_pins, rec.environment) == ([], [], {})


def test_rn_09_attempts_must_be_distinct_by_stage_group_and_attempt():
    with pytest.raises(ValidationError) as caught:
        RunRecord.model_validate(record(stage_runs=[stage_run("SUCCEEDED"), stage_run("SUCCEEDED", output_hash=HEX_A)]))
    assert error_types(caught.value) == ["RN-09"]
    both = record(stage_runs=[stage_run("FAILED"), stage_run("SUCCEEDED", attempt=2), stage_run("SUCCEEDED", attempt_group="g2")])
    assert len(RunRecord.model_validate(both).stage_runs) == 3


@pytest.mark.parametrize("status", ["PENDING", "READY", "RUNNING", "CANCELLING"])
def test_rn_10_a_finished_run_has_no_stage_that_can_still_change(status):
    for run_status in ("COMPLETE", "PARTIAL", "FAILED", "CANCELLED"):
        with pytest.raises(ValidationError) as caught:
            RunRecord.model_validate(record(status=run_status, stage_runs=[stage_run(status)]))
        assert error_types(caught.value) == ["RN-10"]
    assert RunRecord.model_validate(record(status="RUNNING", stage_runs=[stage_run(status)])).status is RunStatus.RUNNING


def pin(pin_id: int, **overrides) -> dict:
    base = {"pin_id": pin_id, "resource_id": "hpo", "version_label": "HPO 2026-09-01"}
    base.update(overrides)
    return base


def test_resource_pins_are_sorted_and_rn_11_rejects_duplicates():
    rec = RunRecord.model_validate(record(resource_pins=[pin(9), pin(2, resource_id="gtex")]))
    assert [p.pin_id for p in rec.resource_pins] == [2, 9]
    with pytest.raises(ValidationError) as caught:
        RunRecord.model_validate(record(resource_pins=[pin(2), pin(2, resource_id="gtex")]))
    assert error_types(caught.value) == ["RN-11"]


@pytest.mark.parametrize(
    "change",
    [
        {"run_id": "df3125029a50"}, {"run_id": "run_ABC12345"}, {"run_id": "run_abc"}, {"status": "PARTIALLY"}, {"environment": {"platform": "a/b"}},
        {"environment": {"host": "x" + AT + "y"}}, {"environment": {"Python": "3"}}, {"environment": {f"k{i}": "v" for i in range(17)}},
        {"request": request(governance_id="bad")}, {"extra": 1},
    ],
)
def test_record_fields_are_checked(change):
    with pytest.raises(ValidationError):
        RunRecord.model_validate(record(**change))


def test_every_run_rule_has_a_text_and_a_negative_test_in_this_file():
    assert sorted(RUN_RULES) == [f"RN-{n:02d}" for n in range(1, 12)]
    source = Path(__file__).read_text(encoding="utf-8")
    assert all(rule_id.lower().replace("-", "_") + "_" in source for rule_id in RUN_RULES)


def test_run_record_canonical_json_matches_the_golden_file():
    rec = RunRecord.model_validate(
        record(
            stage_runs=[
                stage_run("SUCCEEDED", seed=12655672608161816920, placement="t1_api", container="sha256:" + HEX_B),
                stage_run("DENIED", stage="structure_resolve"),
            ],
            resource_pins=[pin(41, published_at="2026-09-01", date_quality="release", sha256=HEX_A)],
        )
    )
    assert_golden("run_record.canonical.json", canonical_json(rec) + "\n")


# ---- WES mapping -----------------------------------------------------------------------------------------------------------


def test_the_wes_table_has_one_row_per_wes_state():
    assert set(WES_STATE_TABLE) == set(WesState) and len(WesState) == 11
    assert all(row.wes_state is state for state, row in WES_STATE_TABLE.items())


@pytest.mark.parametrize(
    ("state", "status"),
    [
        ("QUEUED", StageStatus.READY), ("INITIALIZING", StageStatus.RUNNING), ("RUNNING", StageStatus.RUNNING), ("PAUSED", StageStatus.RUNNING),
        ("COMPLETE", StageStatus.SUCCEEDED), ("CANCELING", StageStatus.CANCELLING), ("CANCELED", StageStatus.CANCELLED),
    ],
)
def test_states_without_a_failure_map_to_their_platform_status(state, status):
    assert map_wes_state(state) == StageTransition(status=status)
    assert map_wes_state(WesState(state)) == StageTransition(status=status)


def test_complete_is_abstained_when_the_output_holds_an_abstention():
    assert map_wes_state("COMPLETE", abstention_present=True).status is StageStatus.ABSTAINED


@pytest.mark.parametrize("idempotent", [True, False])
def test_executor_error_is_a_stage_error_and_retryable_only_if_idempotent(idempotent):
    t = map_wes_state("EXECUTOR_ERROR", idempotent=idempotent)
    assert t.status is StageStatus.FAILED and t.failure == Failure(failure_class="stage_error", retryable=idempotent)


def test_system_error_is_an_infrastructure_failure_that_can_be_retried():
    assert map_wes_state("SYSTEM_ERROR").failure == Failure(failure_class="infrastructure", retryable=True)


@pytest.mark.parametrize(("requeues", "status"), [(0, StageStatus.READY), (2, StageStatus.READY), (3, StageStatus.FAILED), (4, StageStatus.FAILED)])
def test_preempted_requeues_up_to_three_times_then_fails(requeues, status):
    t = map_wes_state("PREEMPTED", preempt_requeues=requeues)
    assert t.status is status
    assert (t.failure is None) == (status is StageStatus.READY)
    if t.failure is not None:
        assert t.failure == Failure(failure_class="preempted", retryable=False)


def test_the_preemption_limit_is_a_parameter():
    assert map_wes_state("PREEMPTED", preempt_requeues=1, max_preempt_requeues=1).status is StageStatus.FAILED
    assert map_wes_state("PREEMPTED", preempt_requeues=5, max_preempt_requeues=9).status is StageStatus.READY


@pytest.mark.parametrize(("probes", "failed"), [(0, False), (1, False), (2, True), (3, True)])
def test_unknown_is_probed_twice_then_fails_as_infrastructure(probes, failed):
    t = map_wes_state("UNKNOWN", unknown_probes=probes)
    assert (t.status is StageStatus.FAILED) == failed
    assert (t.status is None) == (not failed)
    assert (t.failure == Failure(failure_class="infrastructure", retryable=True)) == failed


def test_an_unknown_state_name_is_an_error():
    with pytest.raises(ValueError):
        map_wes_state("EXPLODED")


def test_every_mapped_status_is_one_the_table_names():
    for state, row in WES_STATE_TABLE.items():
        statuses = {
            map_wes_state(state, preempt_requeues=0, unknown_probes=5).status,
            map_wes_state(state, abstention_present=True, preempt_requeues=3, unknown_probes=5).status,
        }
        assert all(s is not None and s.value in row.platform_status for s in statuses), state


def test_mapping_failure_classes_match_the_table_column():
    for state, row in WES_STATE_TABLE.items():
        t = map_wes_state(state, preempt_requeues=3, unknown_probes=5)
        got = None if t.failure is None else t.failure.failure_class
        assert got == row.failure_class, state


@pytest.mark.skipif(not SPEC_DIR, reason="set GENOARCH_SPEC_DIR to the plan stages folder to compare with the SF6 CSV")
def test_the_wes_table_matches_the_sf6_csv_row_for_row():
    path = Path(SPEC_DIR) / "SF6_examples" / "wes_to_platform_states.csv"
    rows = [r for r in csv.DictReader(path.open(encoding="utf-8")) if r["source"].startswith("GA4GH WES")]
    assert len(rows) == 11
    for r in rows:
        mine = WES_STATE_TABLE[WesState(r["source_state"])]
        assert (mine.platform_status, mine.failure_class.value if mine.failure_class else "", mine.retry_rule, mine.charge_rule, mine.note) == (
            r["platform_stage_status"], r["failure_class"], r["retry_rule"], r["charge_rule"], r["note"],
        ), r["source_state"]


@pytest.mark.skipif(not SPEC_DIR, reason="set GENOARCH_SPEC_DIR to the plan stages folder to read SF6's synthetic run record")
def test_the_values_of_sf6s_synthetic_run_record_fit_the_models():
    """SF6's example has its own field layout, so each stage record is adapted by hand: contract fields only, plus the fields SF6 section 2 requires."""
    example = json.loads((Path(SPEC_DIR) / "SF6_examples" / "synthetic_run_record.json").read_text(encoding="utf-8"))
    assert example["run_id"] and example["status"] == "PARTIAL"
    kept = ("stage", "version", "status", "placement", "seed", "determinism_class", "container", "input_hash", "output_hash", "credits", "tolerance")
    adapted = []
    for number, raw in enumerate(example["stage_runs"], start=1):
        row = {k: raw[k] for k in kept if raw.get(k) is not None}
        row.update(attempt_group="g1", attempt=2 if "attempts" in raw else 1)
        if raw["status"] == "ABSTAINED":
            row["abstention"] = ABSTENTION
        if raw["status"] == "DENIED":
            row["denial"] = {"code": raw["denial"]["code"], "resolves_with": [{"action": "add_byok_key"}]}
        adapted.append(StageRun.model_validate(row))
    assert [r.status.value for r in adapted].count("SUCCEEDED") == 4 and len(adapted) == 6
    assert any(r.seed is not None and r.seed > 2**63 for r in adapted)
    rows = [r.model_dump(mode="json", by_alias=True) for r in adapted]
    assert RunRecord.model_validate(record(run_id=example["run_id"], stage_runs=rows)).run_id == example["run_id"]
