"""The mutation self-check's table stays in step with the sources, and its helpers behave. (The self-check ignores this file when it runs the mutants.)"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("genoarch_qa_selfcheck", ROOT / "tools" / "selfcheck.py")
selfcheck = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = selfcheck
_spec.loader.exec_module(selfcheck)

MUTANTS = selfcheck.MUTANTS


def test_the_table_matches_the_sources():
    assert selfcheck.table_problems() == []


def test_the_table_is_large_and_spread_over_the_rule_modules():
    assert len(MUTANTS) >= 60
    assert {m.module for m in MUTANTS} >= {"rules.py", "engine.py", "golden.py", "leakage.py", "wording.py", "notes.py", "attribution.py", "abstain.py",
                                          "models.py", "registry.py"}


def test_ids_are_distinct_and_every_mutant_says_what_it_changes():
    ids = [m.mutant_id for m in MUTANTS]
    assert len(set(ids)) == len(ids)
    assert all(len(m.what) > 10 and m.old != m.new for m in MUTANTS)


@pytest.mark.parametrize("mutant", MUTANTS, ids=lambda m: m.mutant_id)
def test_each_mutant_text_is_unique_and_the_mutated_module_still_compiles(mutant):
    text = (ROOT / "genoarch_qa" / mutant.module).read_text(encoding="utf-8")
    assert text.count(mutant.old) == 1
    mutated = selfcheck.apply_mutant(mutant, text)
    assert mutated != text
    compile(mutated, mutant.module, "exec")


def test_apply_mutant_refuses_text_that_is_absent_or_repeated():
    mutant = selfcheck.Mutant("X01", "m.py", "a", "b", "an invented mutant for the test")
    with pytest.raises(ValueError, match="0 times"):
        selfcheck.apply_mutant(mutant, "xyz")
    with pytest.raises(ValueError, match="2 times"):
        selfcheck.apply_mutant(mutant, "a a")
    assert selfcheck.apply_mutant(mutant, "xay") == "xby"


def test_table_problems_names_a_stale_mutant(tmp_path, monkeypatch):
    (tmp_path / "rules.py").write_text("nothing here\n", encoding="utf-8")
    monkeypatch.setattr(selfcheck, "MUTANTS", (selfcheck.Mutant("X02", "rules.py", "absent text", "other text", "an invented mutant for the test"),
                                                selfcheck.Mutant("X02", "missing.py", "a", "b", "an invented mutant for the test"),
                                                selfcheck.Mutant("X03", "rules.py", "same", "same", "an invented mutant for the test")))
    problems = selfcheck.table_problems(tmp_path)
    assert any("X02" in p and "0 times" in p for p in problems) and any("id used twice" in p for p in problems)
    assert any("X03" in p and "changes nothing" in p for p in problems) and any("missing.py not found" in p for p in problems)


def test_table_problems_names_a_mutant_that_breaks_the_syntax(tmp_path, monkeypatch):
    (tmp_path / "m.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(selfcheck, "MUTANTS", (selfcheck.Mutant("X04", "m.py", "x = 1", "x = (", "an invented mutant for the test"),))
    assert any("X04" in p for p in selfcheck.table_problems(tmp_path))


@pytest.mark.parametrize(("code", "outcome"), [(0, "SURVIVED"), (1, "KILLED"), (2, "ERROR"), (3, "ERROR"), (4, "ERROR"), (5, "ERROR"), (None, "TIMEOUT")])
def test_classify(code, outcome):
    assert selfcheck.classify(code) == outcome


def test_first_failure_is_read_from_the_short_summary():
    output = "F\n=== short test summary info ===\nFAILED tests/test_x.py::test_one - assert 1 == 2\nFAILED tests/test_y.py::test_two\n1 failed in 0.1s\n"
    assert selfcheck.first_failure(output) == "tests/test_x.py::test_one"
    assert selfcheck.first_failure("3 passed in 0.1s\n") == ""


def test_the_baseline_summary_line_is_found():
    assert selfcheck.SUMMARY_LINE.findall("....\n523 passed, 13 skipped in 12.23s\n") == ["523 passed, 13 skipped in 12.23s"]


def test_list_prints_one_line_per_mutant(capsys):
    assert selfcheck.main(["--list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(MUTANTS) and lines[0].startswith("R01")


def test_an_unknown_id_runs_nothing(capsys):
    assert selfcheck.main(["--only", "NOPE"]) == 2
    assert "no mutant matches" in capsys.readouterr().out


def test_the_copy_is_isolated_from_the_sources(tmp_path):
    package = selfcheck.prepare(tmp_path / "work")
    assert (package / "genoarch_qa" / "rules.py").read_text(encoding="utf-8") == (ROOT / "genoarch_qa" / "rules.py").read_text(encoding="utf-8")
    assert not list(package.rglob("__pycache__")) and not (package / ".hypothesis").exists()
    code = "import genoarch_qa, genoarch_schema; print(genoarch_qa.__file__); print(genoarch_schema.__file__)"
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=package, capture_output=True, text=True, timeout=60, check=False,
                          env={"PYTHONPATH": str(package) + ":" + str(package.parent / "genoarch_schema"), "PYTHONDONTWRITEBYTECODE": "1"})
    assert done.returncode == 0, done.stderr[-400:]
    first = done.stdout.splitlines()[0]
    assert first.startswith(str(package)) and not first.startswith(str(ROOT))


def test_the_run_ignores_the_table_test_and_the_environment_switches():
    assert "tests/test_selfcheck_table.py" in selfcheck.IGNORED_TESTS
    assert selfcheck.THRESHOLD == 0.90
