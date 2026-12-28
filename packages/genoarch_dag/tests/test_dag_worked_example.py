"""The SYNTHETIC worked example: the SF6 shape (PARTIAL: four succeed, one abstains, one is denied), replay verdicts, golden files and the CLI."""
import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from dag_helpers import check_golden
from genoarch_dag import RunStatus, StageStatus, Verdict, canonical_json
from genoarch_dag import worked_example as we

PACKAGE_DIR = Path(__file__).resolve().parents[1]
PROV_DIR = PACKAGE_DIR.parent / "genoarch_prov"


@pytest.fixture(scope="module")
def result():
    return we.run_example()


def dumps(obj):
    return json.dumps(obj, sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def runs(result):
    return {s["stage"]: s for s in result.record_dict["stage_runs"]}


# ---- the shape of the SF6 worked example -----------------------------------------------------------------------------------------------------
def test_every_self_check_passes(result):
    checks = we.self_checks(result)
    assert len(checks) == 12 and [name for name, passed, _ in checks if not passed] == []


def test_the_run_is_partial_with_four_succeeded_one_abstained_and_one_denied(result):
    rec = result.record_dict
    assert rec["status"] == RunStatus.PARTIAL.value and tuple(rec["plan"]["order"]) == we.EXPECTED_ORDER
    statuses = {name: s["status"] for name, s in runs(result).items()}
    assert statuses == {"toy_live_fetch": "SUCCEEDED", "toy_lookup_release": "ABSTAINED", "toy_permutation_null": "SUCCEEDED",
                        "toy_float_reduce_fsum": "SUCCEEDED", "toy_float_reduce_naive": "SUCCEEDED", "toy_gpu_predict": "DENIED"}


def test_the_stage_after_the_infrastructure_failure_reused_its_seed_and_attempt_group_and_the_failed_try_was_refunded(result):
    live = runs(result)["toy_live_fetch"]
    first, second = live["attempts"]
    assert (first["failure_class"], first["code"], first["refunded"], first["credits_used"]) == ("infrastructure", "upstream_5xx", True, 0)
    assert (first["seed"], first["attempt_group"]) == (second["seed"], second["attempt_group"]) and first["seed"] is not None
    assert second["status"] == "SUCCEEDED"
    assert [first["attempt"], second["attempt"]] == [1, 2] and first["backoff_s"] is not None and 5.0 <= first["backoff_s"] < 15.0


def test_the_abstention_is_no_evidence_found_and_settles_the_credit_it_used(result):
    lookup = runs(result)["toy_lookup_release"]
    assert lookup["abstention"]["reason"] == "no_evidence_found" and lookup["abstention"]["next_action"] and lookup["credits"] == {"reserved": 1, "settled": 1}


def test_the_denial_is_insufficient_credits_and_nothing_was_sent(result):
    gpu = runs(result)["toy_gpu_predict"]
    assert gpu["denial"]["code"] == "insufficient_credits" and gpu["attempts"] == [] and gpu["credits"] == {"reserved": 0, "settled": 0}
    assert all(e["stage"] != "toy_gpu_predict" or e["kind"] == "stage_denied" for e in result.events)


def test_the_ledger_balances_and_the_numbers_are_the_documented_ones(result):
    ledger = result.record_dict["ledger"]
    assert (ledger["ceiling"], ledger["spent"], ledger["refunded"], ledger["held"], ledger["available"]) == (30, 5, 1, 0, 25)


def test_the_six_pins_have_the_sf6_mix_of_modes(result):
    rec = result.record_dict
    assert rec["asof_mode_counts"] == {"exact": 4, "approximate": 1, "refused": 1} and len(rec["resource_pins"]) == 6
    assert all(p["url"].startswith("https://example.invalid/") for p in rec["resource_pins"])


def test_the_record_is_labelled_synthetic_and_contains_no_email_address_or_secret(result):
    text = json.dumps(result.record_dict) + json.dumps(result.events)
    assert result.record_dict["label"] == we.SYNTHETIC_LABEL and "SYNTHETIC" in we.SYNTHETIC_LABEL
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}", text) and not re.search(r"(?i)token|secret|password|api[_-]?key", text)


def test_the_case_content_is_never_in_the_record_only_its_digest(result):
    text = json.dumps(result.record_dict)
    assert "synthetic case summary" not in text and len(result.record_dict["request"]["case_input_hashes"]["case_summary"]) == 64


# ---- replay -----------------------------------------------------------------------------------------------------------------------------------
def test_a_plain_replay_has_no_problem_and_exact_stages_are_identical(result):
    same = result.replay_same
    assert same.ok and same.counts() == {"identical": 4, "not_replayed": 1, "stored_output_reread": 1}
    assert {n: same.verdict_of(n).value for n in ("toy_permutation_null", "toy_float_reduce_fsum", "toy_float_reduce_naive", "toy_lookup_release")} == {
        "toy_permutation_null": "identical", "toy_float_reduce_fsum": "identical", "toy_float_reduce_naive": "identical", "toy_lookup_release": "identical"}
    assert same.verdict_of("toy_live_fetch") is Verdict.STORED_OUTPUT_REREAD and same.verdict_of("toy_gpu_predict") is Verdict.NOT_REPLAYED


def test_the_float_order_difference_is_caught_as_tolerance_and_only_for_the_tolerance_stage(result):
    reordered = result.replay_reordered
    naive = next(s for s in reordered.stages if s.stage == "toy_float_reduce_naive")
    assert naive.verdict is Verdict.WITHIN_TOLERANCE and naive.new_output_hash != naive.old_output_hash and 0.0 < naive.max_rel_diff < 1e-12
    assert reordered.verdict_of("toy_float_reduce_fsum") is Verdict.IDENTICAL and reordered.ok


def test_a_seed_changed_by_one_is_a_mismatch(result):
    changed = result.replay_seed_changed
    assert changed.verdict_of("toy_permutation_null") is Verdict.MISMATCH and not changed.ok and changed.counts()["mismatch"] == 1


def test_the_example_is_deterministic_run_to_run(result):
    again = we.run_example()
    assert canonical_json(again.record_dict) == canonical_json(result.record_dict) and again.events == result.events
    assert [r.to_dict() for r in (again.replay_same, again.replay_reordered, again.replay_seed_changed)] == [
        r.to_dict() for r in (result.replay_same, result.replay_reordered, result.replay_seed_changed)]


def test_the_stage_order_and_statuses_follow_the_state_table(result):
    assert all(StageStatus(s["status"]).value == s["status"] for s in result.record_dict["stage_runs"])
    for sr in result.record_dict["stage_runs"]:
        assert sr["history"][-1]["status"] == sr["status"] and sr["finished_at"]


# ---- golden files -------------------------------------------------------------------------------------------------------------------------------
def test_golden_run_record(result):
    check_golden("worked_example_run_record.json", dumps(result.record_dict))


def test_golden_replay_reports(result):
    check_golden("worked_example_replay_same.json", dumps(result.replay_same.to_dict()))
    check_golden("worked_example_replay_reordered.json", dumps(result.replay_reordered.to_dict()))
    check_golden("worked_example_replay_seed_changed.json", dumps(result.replay_seed_changed.to_dict()))


def test_golden_event_stream(result):
    check_golden("worked_example_events.jsonl", "".join(canonical_json(e) + "\n" for e in result.events))


# ---- the command line -------------------------------------------------------------------------------------------------------------------------------
def test_main_writes_the_files_and_exits_zero(tmp_path, capsys):
    status = we.main(["--out", str(tmp_path / "out")])
    out = capsys.readouterr().out
    written = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert status == 0 and out.startswith(we.SYNTHETIC_LABEL) and "FAIL" not in out and out.count("PASS") == 16
    assert written == ["provenance.jsonl", "replay_report.json", "replay_report_reordered.json", "replay_report_seed_changed.json", "ro-crate-metadata.json",
                       "run_record.json", "udp-run-sidecar.json"]
    summary = json.loads(next(line for line in out.splitlines() if line.startswith("SUMMARY "))[len("SUMMARY "):])
    assert summary["status"] == "PARTIAL" and summary["checks_failed"] == 0
    assert json.loads((tmp_path / "out" / "run_record.json").read_text())["status"] == "PARTIAL"


def test_main_without_the_provenance_package_skips_it_and_still_passes(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "genoarch_prov", None)
    status = we.main(["--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert status == 0 and "SKIP provenance log and run crate" in out and out.count("PASS") == 12
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "replay_report.json", "replay_report_reordered.json", "replay_report_seed_changed.json", "run_record.json"]


def test_main_without_out_writes_nothing_and_returns_one_when_a_check_fails(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(we, "self_checks", lambda r: [("deliberate failure", False, "evidence")])
    status = we.main([])
    assert status == 1 and "FAIL  deliberate failure  [evidence]" in capsys.readouterr().out and list(tmp_path.iterdir()) == []


def test_the_documented_command_runs_as_a_subprocess(tmp_path):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(PACKAGE_DIR), str(PROV_DIR)])}
    done = subprocess.run([sys.executable, "-m", "genoarch_dag.worked_example", "--out", str(tmp_path / "o")], cwd=tmp_path, env=env, capture_output=True,
                          text=True, timeout=90, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "SUMMARY" in done.stdout and done.stderr == "" and done.stdout.count("PASS") == 16


def test_the_result_object_carries_what_the_cli_and_the_exporter_use():
    assert [f.name for f in dataclasses.fields(we.ExampleResult)] == [
        "registry", "blobs", "record_dict", "replay_same", "replay_reordered", "replay_seed_changed", "events"]
    fresh = we.run_example()
    assert isinstance(fresh, we.ExampleResult) and fresh.record_dict["status"] == "PARTIAL" and len(fresh.events) == 30


def test_provenance_checks_run_the_example_with_a_log_and_report_four_passing_checks(tmp_path):
    outcome, checks = we.provenance_checks(tmp_path, we.FIXED_ENVIRONMENT)
    assert isinstance(outcome, we.ExampleResult) and [name for name, _, _ in checks] == [
        "provenance chain verifies against its anchor", "an edited provenance event is caught", "the run crate validates",
        "a crate whose action lacks its instrument is rejected"]
    assert all(ok for _, ok, _ in checks)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["provenance.jsonl", "ro-crate-metadata.json", "udp-run-sidecar.json"]
