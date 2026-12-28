import json
import subprocess
import sys

import genoarch_dossier.cli as cli
import pytest
from genoarch_dossier import PiiRefusal, synthetic
from genoarch_dossier.cli import main

from ._helpers import raw, step_of
from .golden_tools import EXAMPLES, PACKAGE_ROOT

EXAMPLE = str(EXAMPLES / "full_reported.input.json")
EMAIL = "someone" + "@" + "example.invalid"


def write_input(tmp_path, data, name="input.json"):
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def run(argv, capsys):
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_render_defaults_to_html_and_writes_one_file(tmp_path, capsys):
    code, out, err = run(["render", EXAMPLE, "--out", str(tmp_path / "o")], capsys)
    assert code == 0 and err == "" and sorted(p.name for p in (tmp_path / "o").iterdir()) == ["dossier.html"]
    assert out.strip() == f"wrote {tmp_path / 'o' / 'dossier.html'}"


def test_render_writes_each_requested_format_once(tmp_path, capsys):
    code, out, _ = run(["render", EXAMPLE, "--format", "md", "--format", "json", "--format", "md", "--out", str(tmp_path / "o")], capsys)
    assert code == 0 and sorted(p.name for p in (tmp_path / "o").iterdir()) == ["dossier.json", "dossier.md"] and out.count("wrote") == 2


def test_the_output_folder_is_created_when_missing_and_output_is_identical_on_a_second_run(tmp_path, capsys):
    target = tmp_path / "a" / "b"
    run(["render", EXAMPLE, "--format", "html", "--out", str(target)], capsys)
    first = (target / "dossier.html").read_bytes()
    run(["render", EXAMPLE, "--format", "html", "--out", str(target)], capsys)
    assert (target / "dossier.html").read_bytes() == first


@pytest.mark.parametrize("name", ["abstained_ranking", "denied_stage"])
def test_the_other_synthetic_inputs_render_in_every_format(name, tmp_path, capsys):
    code, _, _ = run(["render", str(EXAMPLES / f"{name}.input.json"), "--format", "json", "--format", "md", "--format", "html", "--out", str(tmp_path)], capsys)
    assert code == 0 and len(list(tmp_path.iterdir())) == 3


def test_a_missing_file_is_exit_3_and_nothing_is_written(tmp_path, capsys):
    code, _, err = run(["render", str(tmp_path / "missing.json"), "--out", str(tmp_path / "o")], capsys)
    assert code == 3 and "INPUT" in err and not (tmp_path / "o").exists()


@pytest.mark.parametrize("text", ["{not json", "[]", '{"a": NaN}', '{"a": 1, "a": 2}', "", "null"])
def test_input_that_is_not_valid_is_exit_3(text, tmp_path, capsys):
    path = tmp_path / "bad.json"
    path.write_text(text, encoding="utf-8")
    code, _, err = run(["render", str(path), "--out", str(tmp_path / "o")], capsys)
    assert code == 3 and "Dossier not rendered (INPUT" in err and not (tmp_path / "o").exists()


def test_input_that_is_not_utf8_is_exit_3(tmp_path, capsys):
    path = tmp_path / "bad.json"
    path.write_bytes(b"\xff\xfe\x00")
    assert run(["check", str(path)], capsys)[0] == 3


def test_personal_data_is_exit_4_with_no_output_and_the_value_is_not_echoed(tmp_path, capsys):
    data = raw()
    step_of(data, "S01")["summary"] = "Write to " + EMAIL
    code, out, err = run(["render", write_input(tmp_path, data), "--out", str(tmp_path / "o")], capsys)
    assert code == 4 and EMAIL not in err + out and "email address" in err and not (tmp_path / "o").exists()


def test_a_wording_failure_is_exit_5_and_names_the_section_and_the_rule(tmp_path, capsys):
    data = raw()
    step_of(data, "S05")["summary"] = "The person should start this drug."
    code, _, err = run(["render", write_input(tmp_path, data), "--out", str(tmp_path / "o")], capsys)
    assert code == 5 and "Candidate genes and diseases" in err and "treatment_directive" in err and not (tmp_path / "o").exists()


def test_a_numbers_failure_is_exit_6(tmp_path, capsys):
    data = raw()
    step_of(data, "S05")["summary"] = "The stage kept 7777 hypotheses."
    code, _, err = run(["render", write_input(tmp_path, data), "--out", str(tmp_path / "o")], capsys)
    assert code == 6 and "7777" in err and not (tmp_path / "o").exists()


@pytest.mark.parametrize("argv", [[], ["render"], ["render", EXAMPLE], ["render", EXAMPLE, "--out", "x", "--format", "pdf"], ["frobnicate"]])
def test_a_usage_error_is_exit_2(argv, capsys):
    assert run(argv, capsys)[0] == 2


def test_help_is_exit_0(capsys):
    code, out, _ = run(["--help"], capsys)
    assert code == 0 and "render" in out and "check" in out


def test_check_validates_and_writes_nothing(tmp_path, capsys):
    code, out, _ = run(["check", EXAMPLE], capsys)
    assert code == 0 and out.startswith("ok:")
    data = raw()
    step_of(data, "S01")["summary"] = "We recommend this."
    assert run(["check", write_input(tmp_path, data)], capsys)[0] == 5


def test_a_guard_failure_on_a_later_format_leaves_no_output_at_all(tmp_path, capsys, monkeypatch):
    real = cli.render

    def refuse_markdown(dossier, fmt):
        if fmt == "md":
            raise PiiRefusal("PII-TEST", "output:md", "test refusal")
        return real(dossier, fmt)

    monkeypatch.setattr(cli, "render", refuse_markdown)
    code, _, err = run(["render", EXAMPLE, "--format", "html", "--format", "md", "--out", str(tmp_path / "o")], capsys)
    assert code == 4 and "test refusal" in err and not (tmp_path / "o").exists()


def test_an_output_path_that_is_a_file_is_exit_1(tmp_path, capsys):
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    code, _, err = run(["render", EXAMPLE, "--out", str(blocker)], capsys)
    assert code == 1 and "not written" in err


def test_the_module_runs_as_python_dash_m(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "genoarch_dossier", "render", EXAMPLE, "--format", "md", "--out", str(tmp_path)],
        cwd=PACKAGE_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "dossier.md").read_text(encoding="utf-8").startswith("> **RESEARCH USE ONLY")


def test_the_synthetic_generator_writes_the_three_inputs(tmp_path, capsys):
    assert synthetic.main(["--out", str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["abstained_ranking.input.json", "denied_stage.input.json", "full_reported.input.json"]
    assert capsys.readouterr().out.count("wrote") == 3
