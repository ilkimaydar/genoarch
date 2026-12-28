"""The T1 runner: fixture pins, the sandbox, and each binding on invented stand-in folders; then the real example set when the spec directory is named."""
from __future__ import annotations

import shutil

import pytest
from genoarch_qa import t1
from genoarch_qa.cli import verdict_json
from genoarch_qa.registry import load_registry

from . import _fake_spec as fake

REG = load_registry()


def by_id(run):
    return {m.criterion_id: m for m in run.measurements}


# ---- pins -------------------------------------------------------------------------------------------------------------------------------------
def test_pin_is_stable_and_follows_content(tmp_path):
    fake.build(tmp_path)
    first = t1.fixture_pin(tmp_path)
    assert first == t1.fixture_pin(tmp_path) and len(first) == 64
    (tmp_path / "S04_examples" / "s04_reference.py").write_text(fake.S04 + "\n# edit\n", encoding="utf-8")
    assert t1.fixture_pin(tmp_path) != first


def test_pin_ignores_bytecode_folders_and_missing_folders(tmp_path):
    fake.build(tmp_path)
    first = t1.fixture_pin(tmp_path)
    (tmp_path / "S04_examples" / "__pycache__").mkdir()
    (tmp_path / "S04_examples" / "__pycache__" / "x.pyc").write_bytes(b"x")
    assert t1.fixture_pin(tmp_path) == first
    assert t1.fixture_pin(tmp_path / "nowhere") == t1.fixture_pin(tmp_path / "nowhere2")


def test_pin_depends_on_file_names(tmp_path):
    fake.build(tmp_path)
    first = t1.fixture_pin(tmp_path)
    (tmp_path / "S04_examples" / "s04_reference.py").rename(tmp_path / "S04_examples" / "other.py")
    assert t1.fixture_pin(tmp_path) != first


# ---- the sandbox ------------------------------------------------------------------------------------------------------------------------------
def test_a_script_that_writes_files_writes_only_in_the_copy(tmp_path):
    fake.build(tmp_path, s14=fake.WRITES)
    before = sorted(p.name for p in (tmp_path / "S14_examples").iterdir())
    code, out = t1.run_in_sandbox(tmp_path, "S14_examples", "validate_examples.py")
    assert code == 0 and "ALL CHECKS PASSED" in out
    assert sorted(p.name for p in (tmp_path / "S14_examples").iterdir()) == before


def test_a_timeout_is_reported_not_raised(tmp_path):
    (tmp_path / "S14_examples").mkdir()
    (tmp_path / "S14_examples" / "slow.py").write_text("import time\ntime.sleep(5)\n", encoding="utf-8")
    code, out = t1.run_in_sandbox(tmp_path, "S14_examples", "slow.py", timeout=1)
    assert (code, out) == (124, "timed out")


def test_a_changed_folder_is_an_error(tmp_path, monkeypatch):
    fake.build(tmp_path)
    pins = iter(["a", "b"])
    monkeypatch.setattr(t1, "fixture_pin", lambda *a, **k: next(pins))
    with pytest.raises(RuntimeError, match="changed while a script ran"):
        t1.run_in_sandbox(tmp_path, "S14_examples", "validate_examples.py")


def test_the_sandbox_does_not_see_the_caller_environment(tmp_path, monkeypatch):
    fake.build(tmp_path)
    (tmp_path / "S14_examples" / "env.py").write_text("import os\nprint('SECRET' in os.environ)\n", encoding="utf-8")
    monkeypatch.setenv("SECRET", "x")
    assert t1.run_in_sandbox(tmp_path, "S14_examples", "env.py")[1].strip() == "False"


# ---- bindings on stand-ins ------------------------------------------------------------------------------------------------------------------
def test_an_empty_directory_gives_no_measurements_and_an_abstention(tmp_path):
    run = t1.run_t1(tmp_path)
    assert run.measurements == []
    verdict = t1.t1_verdict(REG, run)
    assert verdict.verdict == "ABSTAINED_NO_DECISION"
    assert {r.status for r in verdict.rows} == {"NOT_RUN"}
    assert t1.status_counts(verdict)["NOT_RUN"] == len(verdict.rows) == 132


def test_stand_ins_give_the_expected_statuses(tmp_path):
    run = t1.run_t1(fake.build(tmp_path), property_cases=t1.PROPERTY_CASES)
    got = {cid: (m.status, m.reason_code) for cid, m in by_id(run).items()}
    assert got["S04-A1"] == ("PASS", None) and got["S04-A2"] == ("PASS", None)
    assert got["S03-A2"] == ("PASS", None)
    assert got["S03-A1"] == ("NOT_RUN", "NOT_RUN") and got["S13-2"] == ("NOT_RUN", "NOT_RUN") and got["S15-ACC1"] == ("NOT_RUN", "NOT_RUN")
    assert got["S14-AT1"] == ("PASS", None) and got["S15-ACC2"] == ("PASS", None) and got["S15-FALSE-REFUSALS"] == ("REPORTED", None)
    assert "S09-AT1" not in got  # no S09 folder in the stand-in set


def test_a_short_property_run_is_not_a_pass(tmp_path):
    m = by_id(t1.run_t1(fake.build(tmp_path), property_cases=50))["S03-A2"]
    assert m.status == "NOT_RUN" and "50 random cases" in (m.note or "")


def test_a_violation_of_the_property_is_a_fail_even_when_short(tmp_path):
    m = by_id(t1.run_t1(fake.build(tmp_path, s03=fake.S03_BAD), property_cases=300))["S03-A2"]
    assert m.status == "FAIL"


def test_the_exact_part_of_a1_failing_is_a_fail(tmp_path):
    m = by_id(t1.run_t1(fake.build(tmp_path, s03=fake.S03_OVER), property_cases=10))["S03-A1"]
    assert m.status == "FAIL" and "0.051" in str(m.measured)


def test_s04_mismatch_beyond_point_six_is_a_fail(tmp_path):
    assert by_id(t1.run_t1(fake.build(tmp_path, s04=fake.S04_BAD), property_cases=10))["S04-A1"].status == "FAIL"


def test_a_failing_validator_is_a_fail(tmp_path):
    assert by_id(t1.run_t1(fake.build(tmp_path, s14=fake.S14_BAD), property_cases=10))["S14-AT1"].status == "FAIL"


def test_a_seeded_recall_below_one_is_a_fail(tmp_path):
    assert by_id(t1.run_t1(fake.build(tmp_path, s15w=fake.S15_WORDING_BAD), property_cases=10))["S15-ACC2"].status == "FAIL"


def test_a_garbled_wording_output_is_not_run(tmp_path):
    m = by_id(t1.run_t1(fake.build(tmp_path, s15w='print("nothing useful")\n'), property_cases=10))["S15-ACC2"]
    assert m.status == "NOT_RUN" and "not understood" in (m.note or "")


def test_stand_in_run_gives_a_valid_verdict_and_counts(tmp_path):
    run = t1.run_t1(fake.build(tmp_path), property_cases=t1.PROPERTY_CASES)
    verdict = t1.t1_verdict(REG, run, "R1", "R1-test")
    counts = t1.status_counts(verdict)
    assert counts["PASS"] == 5 and counts["FAIL"] == 0 and counts["REPORTED"] == 1 and sum(counts.values()) == len(verdict.rows) == 108
    assert verdict.verdict == "ABSTAINED_NO_DECISION"


def test_a_fixture_that_changes_during_the_run_becomes_pin_drift(tmp_path, monkeypatch):
    fake.build(tmp_path)
    real = t1.fixture_pin
    calls = {"full": 0}

    def drifting(spec_dir, folders=t1.FOLDERS):
        value = real(spec_dir, folders)
        if folders == t1.FOLDERS:
            calls["full"] += 1
            if calls["full"] > 1:
                value += "x"  # the hash taken at the end of the run differs from the one taken at the start
        return value
    monkeypatch.setattr(t1, "fixture_pin", drifting)
    run = t1.run_t1(tmp_path, property_cases=10)
    verdict = t1.t1_verdict(REG, run, "R1", "R1-test")
    drifted = [r for r in verdict.rows if r.reason_code == "PIN_DRIFT"]
    assert drifted and all(r.status == "NOT_RUN" for r in drifted)


def test_verdict_json_is_byte_stable(tmp_path):
    run = t1.run_t1(fake.build(tmp_path), property_cases=t1.PROPERTY_CASES)
    first = verdict_json(t1.t1_verdict(REG, run, "R1", "R1-test"))
    again = verdict_json(t1.t1_verdict(REG, t1.run_t1(tmp_path, property_cases=t1.PROPERTY_CASES), "R1", "R1-test"))
    assert first == again and first.endswith("\n")


def test_property_cases_are_seeded(tmp_path):
    fake.build(tmp_path, s03=fake.S03_BAD)
    a = by_id(t1.run_t1(tmp_path, property_cases=400, seed=7))["S03-A2"].measured
    b = by_id(t1.run_t1(tmp_path, property_cases=400, seed=7))["S03-A2"].measured
    assert a == b


# ---- the real example set (the spec directory is needed) ----------------------------------------------------------------------------------------
def test_real_examples_run_and_leave_the_spec_folder_alone(spec_root):
    before = t1.fixture_pin(spec_root)
    run = t1.run_t1(spec_root, property_cases=1000)
    assert t1.fixture_pin(spec_root) == before == run.pins["t1_fixture_set"]
    verdict = t1.t1_verdict(REG, run, "R2", "R2-t1-test")
    counts = t1.status_counts(verdict)
    assert counts["FAIL"] == 0 and counts["PASS"] >= 4 and verdict.verdict == "ABSTAINED_NO_DECISION"
    got = by_id(run)
    assert got["S04-A1"].status == "PASS" and got["S04-A2"].status == "PASS" and got["S09-AT1"].status == "PASS" and got["S14-AT1"].status == "PASS"
    assert got["S03-A2"].status == "NOT_RUN"  # 1,000 cases is below the 100,000 the criterion states


def test_real_examples_leave_no_new_files_behind(spec_root, tmp_path):
    copy = tmp_path / "stages"
    shutil.copytree(spec_root, copy, ignore=shutil.ignore_patterns("*_examples_skip"))
    before = sorted(str(p.relative_to(copy)) for p in copy.rglob("*") if "__pycache__" not in p.parts)
    t1.run_t1(copy, property_cases=200)
    after = sorted(str(p.relative_to(copy)) for p in copy.rglob("*") if "__pycache__" not in p.parts)
    assert before == after
