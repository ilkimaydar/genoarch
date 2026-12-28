"""The command line: list, validate, gate, estimate, demo, version and the error exit code. Run in-process through `main`, plus one subprocess."""
import json

import pytest
from genoarch_models import __version__
from genoarch_models.__main__ import main

from ._golden import check_golden


def run(capsys, *args):
    code = main(list(args))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_version_prints_the_package_version(capsys):
    with pytest.raises(SystemExit) as raised:
        main(["--version"])
    assert raised.value.code == 0 and __version__ in capsys.readouterr().out


def test_a_command_is_required(capsys):
    with pytest.raises(SystemExit) as raised:
        main([])
    assert raised.value.code == 2


def test_list_prints_one_tab_separated_line_per_registry_entry(capsys):
    code, out, _ = run(capsys, "list")
    lines = out.splitlines()
    assert code == 0 and len(lines) == 34 and all(len(line.split("\t")) == 4 for line in lines)
    assert any(line.startswith("alphafold_server\tweb_ui_only\tno\t") for line in lines)


def test_validate_reports_the_three_data_files(capsys):
    code, out, _ = run(capsys, "validate")
    assert code == 0 and "registry: 34 entries, digest sha256:" in out and "cost table: 19 flavors, 12 step routes" in out
    assert "corrections: 8 cell corrections, 11 marked cells, 12 conflicts" in out


def test_gate_prints_a_decision_as_sorted_json(capsys):
    code, out, _ = run(capsys, "gate", "alphafold_server", "--org-type", "academic")
    data = json.loads(out)
    assert code == 0 and data["verdict"] == "deny" and data["reason_code"] == "hand_off_only"
    assert [a["action"] for a in data["resolves_with"]] == ["use_hand_off"]
    assert out == json.dumps(data, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def test_gate_options_change_the_decision(capsys):
    _, out, _ = run(capsys, "gate", "alphafold_server", "--call-mode", "hand_off", "--org-type", "academic")
    assert json.loads(out)["verdict"] == "allow"
    _, out, _ = run(capsys, "gate", "alphafold_server", "--call-mode", "hand_off", "--org-type", "academic", "--downstream", "12")
    assert json.loads(out)["verdict"] == "deny"
    _, out, _ = run(capsys, "gate", "cellgemma_e4b", "--patient-derived", "no", "--eea", "no")
    assert json.loads(out)["verdict"] == "allow"
    _, out, _ = run(capsys, "gate", "cellgemma_e4b", "--clinical")
    assert json.loads(out)["verdict"] == "deny"


def test_gate_for_an_unknown_model_is_a_terminal_deny_not_a_crash(capsys):
    code, out, _ = run(capsys, "gate", "no_such_model")
    data = json.loads(out)
    assert code == 0 and data["verdict"] == "deny" and data["reason_code"] == "unknown_model" and data["terminal"] is True


def test_the_default_gate_command_is_fail_closed_for_a_gated_model(capsys):
    _, out, _ = run(capsys, "gate", "medgemma2")
    assert json.loads(out)["verdict"] in {"needs_human", "deny"}


def test_estimate_job_prints_the_band(capsys):
    code, out, _ = run(capsys, "estimate", "job", "a10g-small", "600")
    assert code == 0 and json.loads(out)["low_usd"] == "0.166667"


def test_estimate_job_for_a_flavor_without_a_price_prints_null_prices(capsys):
    _, out, _ = run(capsys, "estimate", "job", "a10g-large", "600")
    assert json.loads(out)["low_usd"] is None


def test_estimate_step_and_zerogpu(capsys):
    _, out, _ = run(capsys, "estimate", "step", "10d", "--flavor", "a10g-small", "--seconds", "600")
    assert json.loads(out)["job"]["high_usd"] == "0.166667"
    _, out, _ = run(capsys, "estimate", "zerogpu", "xlarge", "60", "free")
    assert json.loads(out)["quota_seconds_charged"] == 120


def test_a_models_error_prints_one_line_and_exits_two(capsys):
    code, out, err = run(capsys, "estimate", "job", "no-such-flavor", "10")
    assert code == 2 and out == "" and err.startswith("error: ") and "no-such-flavor" not in err and err.count("\n") == 1


def test_estimate_with_a_bad_run_time_exits_two(capsys):
    code, _, err = run(capsys, "estimate", "job", "t4-small", "0")
    assert code == 2 and "at least 1" in err


def test_the_demo_runs_offline_and_says_so(capsys):
    code, out, _ = run(capsys, "demo")
    data = json.loads(out)
    assert code == 0 and "SYNTHETIC offline demo" in data["note"] and data["cellgemma"]["status"] == "OK"
    assert data["alphafold_platform_call"]["status"] == "BLOCKED_BY_LICENCE" and data["cellgemma"]["synthetic"] is True


def test_the_demo_output_is_byte_stable(capsys):
    check_golden("cli_demo.json", run(capsys, "demo")[1])


def test_the_gate_output_is_byte_stable(capsys):
    check_golden("cli_gate_alphafold_platform_call.json", run(capsys, "gate", "alphafold_server", "--org-type", "academic")[1])


def test_the_command_outputs_do_not_change_between_runs(capsys):
    first = run(capsys, "validate")[1], run(capsys, "gate", "alphagenome2_api")[1], run(capsys, "estimate", "job", "l4x1", "90")[1]
    second = run(capsys, "validate")[1], run(capsys, "gate", "alphagenome2_api")[1], run(capsys, "estimate", "job", "l4x1", "90")[1]
    assert first == second
