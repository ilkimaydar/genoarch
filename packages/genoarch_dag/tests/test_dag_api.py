"""The public surface of genoarch_dag: what is exported, the error hierarchy, and the small types that no other test builds by hand."""
import dataclasses
import types
from pathlib import Path

import genoarch_dag as dag
import pytest
from dag_helpers import chain, make_runner, req
from genoarch_dag import (
    ALLOWED_TRANSITIONS,
    STATUS_MEANING,
    AttemptRecord,
    AttemptStatus,
    DagError,
    Edge,
    FakeClock,
    GateDecision,
    MemoryBlobStore,
    PlanSkip,
    RunRecord,
    SkipCode,
    StageContext,
    StageStatus,
    SystemClock,
    allow_all_gate,
    plan,
    transitions_markdown,
)
from genoarch_dag import __all__ as exported
from genoarch_dag import errors as errors_module


def test_every_exported_name_exists_and_is_listed_once():
    assert len(exported) == len(set(exported)) and all(hasattr(dag, name) for name in exported)


def test_nothing_public_is_missing_from_the_export_list():
    public = {n for n in dir(dag) if not n.startswith("_") and n != "annotations" and not isinstance(getattr(dag, n), types.ModuleType)}
    assert public - set(exported) == set()


def test_the_version_is_the_one_in_pyproject():
    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert dag.__version__ == "0.1.0" and 'version = "0.1.0"' in text


def test_every_package_error_derives_from_dagerror_except_the_ones_that_stage_code_raises():
    raised_by_stages = {"StageFailure", "InfrastructureError", "PreemptedError", "StageTimeoutError", "StageCancelled"}
    errors = {n: c for n, c in vars(errors_module).items() if isinstance(c, type) and issubclass(c, Exception) and c.__module__ == errors_module.__name__}
    assert raised_by_stages <= set(errors)
    for name, cls in errors.items():
        assert issubclass(cls, DagError) == (name not in raised_by_stages), name
    assert issubclass(dag.InfrastructureError, dag.StageFailure) and not issubclass(dag.StageCancelled, dag.StageFailure)


def test_the_status_table_covers_every_status_and_the_markdown_has_one_row_each():
    assert set(STATUS_MEANING) == set(StageStatus) == set(ALLOWED_TRANSITIONS)
    rows = transitions_markdown().splitlines()
    assert rows[0] == "| Status | Meaning | Charge | May move to |" and rows[1] == "|---|---|---|---|" and len(rows) == 2 + len(StageStatus)
    order = ["PENDING", "READY", "RUNNING", "CANCELLING", "SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED", "CANCELLED"]
    assert [r.split("|")[1].strip() for r in rows[2:]] == order
    assert transitions_markdown() == transitions_markdown()
    assert all(r.startswith("| ") and r.endswith(" |") for r in rows[:1] + rows[2:])


def test_terminal_rows_say_terminal_and_the_others_list_their_targets():
    rows = {r.split("|")[1].strip(): r.split("|")[4].strip() for r in transitions_markdown().splitlines()[2:]}
    assert rows["SUCCEEDED"] == rows["DENIED"] == rows["CANCELLED"] == "(terminal)"
    assert rows["PENDING"] == "READY, ABSTAINED, SKIPPED, BLOCKED, CANCELLED" and rows["CANCELLING"] == "SUCCEEDED, ABSTAINED, CANCELLED"


def test_the_allow_all_gate_allows_and_is_a_decision():
    decision = allow_all_gate(None)
    assert decision == GateDecision.allow() and decision.allowed and decision.code is None


def test_the_clock_and_store_classes_have_the_methods_the_protocols_name():
    for clock in (FakeClock(), SystemClock()):
        assert callable(clock.now) and callable(clock.sleep)
    for method in ("put", "get", "has"):
        assert callable(getattr(MemoryBlobStore(), method))


def test_a_stage_context_cannot_be_modified_by_the_stage():
    ctx = StageContext("run_x", "a", "1", 1, "g1", None, {}, {}, {}, "k", None, FakeClock(), lambda: False)
    with pytest.raises(dataclasses.FrozenInstanceError):
        ctx.seed = 5


def test_an_attempt_record_serialises_every_field_and_starts_unfinished():
    attempt = AttemptRecord(attempt=1, try_no=1, attempt_group="g1", status=AttemptStatus.FAILED)
    assert attempt.to_dict() == {"attempt": 1, "try_no": 1, "attempt_group": "g1", "status": "FAILED", "seed": None, "failure_class": None, "code": None,
                                 "refunded": False, "credits_held": 0, "credits_used": 0, "credits_overrun": 0, "backoff_s": None, "started_at": None,
                                 "finished_at": None, "lease_until": None}


def test_edges_and_plan_skips_describe_themselves():
    assert Edge("x", None).to_dict() == {"artifact": "x", "producer": None} and Edge("x", "a").to_dict()["producer"] == "a"
    item = PlanSkip("s", SkipCode.INPUT_UNAVAILABLE, "why", ("ext",), None)
    assert item.to_dict() == {"stage": "s", "code": "input_unavailable", "reason": "why", "missing": ["ext"], "origin_stage": None}
    planned = plan(chain(("a", "b")), ["b"], ["case_in"])
    assert planned.edges["b"] == (Edge("a_out", "a"),) and planned.skip_for("a") is None


def test_a_run_record_looks_up_its_stages_and_counts_pin_modes():
    rec = make_runner(chain(("a", "b"))).run(req(["b"]), case_inputs={"case_in": 1})
    assert isinstance(rec, RunRecord) and rec.stage("b").stage == "b" and rec.asof_mode_counts() == {}
    with pytest.raises(KeyError):
        rec.stage("nope")
    assert rec.to_dict()["asof_mode_counts"] == {}
