"""The worked example, the acceptance gates and the golden file."""

from __future__ import annotations

import json

from genoarch_refdata_runtime_ext import acceptance, worked_example
from genoarch_refdata_runtime_ext.worked_example import GOLDEN_FILE, REGISTRY_FILE, main, render, run

from ._helpers import EXAMPLES, FIXTURES

NOTICE = "SYNTHETIC, not a real person"


def test_golden_output_is_byte_stable():
    first = render(run())
    assert first == render(run())
    assert first == GOLDEN_FILE.read_text(encoding="utf-8")
    assert first.endswith("}\n") and "\r" not in first


def test_example_input_starts_with_the_synthetic_notice():
    text = (EXAMPLES / "worked_example_input.synthetic.json").read_text(encoding="utf-8")
    assert next(iter(json.loads(text))) == "synthetic_notice" and json.loads(text)["synthetic_notice"] == NOTICE
    assert text.startswith('{\n  "synthetic_notice": "SYNTHETIC, not a real person"')
    assert json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE


def test_example_registry_is_the_spec_seed_with_the_notice():
    data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    assert data["synthetic_notice"] == NOTICE
    assert REGISTRY_FILE.read_bytes() == (FIXTURES / "registry_seed.synthetic.json").read_bytes()


def test_every_fixture_carries_the_synthetic_notice_first():
    for path in sorted(FIXTURES.iterdir()):
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            assert json.loads(text)["synthetic_notice"] == NOTICE, path.name
        else:
            assert text.splitlines()[0] == NOTICE, path.name


def test_example_headline_numbers():
    out = run()
    assert out["asof"]["mode"] == "approximate" and out["asof"]["replay"] == "possible" and out["asof"]["contract_issues"] == []
    assert out["liftover"]["report"]["abstain"] is True and out["liftover"]["chain_pin_mismatch_refused"] is True
    assert out["manifest"]["complete"]["complete"] is True and out["manifest"]["gate_demo"]["result"]["run_status"] == "PARTIAL"
    assert out["manifest"]["export_has_inputs"] is False
    assert out["replay"]["readiness"]["replay"] == "replay_impossible" and out["replay"]["pin_diff"]["in_place_replacements"] == ["hpo.annotations"]
    assert out["runtime"]["cache"]["upstream_calls"] == 1
    assert all(item["label"] == "DEFAULT_ASSUMED" for item in out["default_assumed"])


def test_cli_prints_the_golden_text(capsys):
    assert main([str(EXAMPLES / "worked_example_input.synthetic.json")]) == 0
    assert capsys.readouterr().out == GOLDEN_FILE.read_text(encoding="utf-8")


def test_input_without_the_notice_is_refused(tmp_path):
    bad = tmp_path / "input.json"
    bad.write_text(json.dumps({"case_label": "x"}), encoding="utf-8")
    try:
        run(bad)
    except ValueError as err:
        assert "synthetic notice" in str(err)
    else:
        raise AssertionError("an input without the notice was accepted")


def test_acceptance_gates_all_pass_and_unrun_gates_are_named(capsys):
    assert acceptance.main() == 0
    out = capsys.readouterr().out
    assert "SUMMARY 12 passed, 0 failed, 2 not run" in out and "NOT RUN AT3" in out and "NOT RUN AT7" in out
    assert not [line for line in out.splitlines() if line.startswith("FAIL ")]


def test_a_failing_gate_is_reported_as_a_fail(monkeypatch, capsys):
    monkeypatch.setattr(acceptance, "GATES", [("ATX", "always fails", lambda: "broken on purpose")])
    assert acceptance.main() == 1
    assert "FAIL ATX always fails -- broken on purpose" in capsys.readouterr().out


def test_module_exposes_the_documented_entry_points():
    assert callable(worked_example.run) and callable(worked_example.render) and callable(acceptance.run_gates)
