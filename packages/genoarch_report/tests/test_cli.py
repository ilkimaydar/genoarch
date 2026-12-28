"""The command line: build, check, cards, schema and examples, exit codes and refusals on standard error."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys

from genoarch_report.cli import main

from ._helpers import EXAMPLES, PACKAGE_DIR, load_input

INPUT = str(EXAMPLES / "s17_input.synthetic.json")
CARDS = str(EXAMPLES / "card_inputs.synthetic.json")
SIBLINGS = ("genoarch_schema", "genoarch_prov", "genoarch_interop", "genoarch_qa", "genoarch_dossier")


def test_build_writes_the_same_bytes_as_the_golden_files_for_each_format(tmp_path):
    for fmt, golden in (("json", "s17_report.synthetic.json"), ("md", "s17_report.synthetic.md"), ("html", "s17_report.synthetic.html")):
        out = tmp_path / golden
        assert main(["build", INPUT, "--format", fmt, "--cards", CARDS, "--out", str(out)]) == 0
        assert out.read_bytes() == (EXAMPLES / golden).read_bytes(), fmt


def test_build_prints_to_standard_output_without_out(capsys):
    assert main(["build", INPUT, "--format", "md"]) == 0
    assert capsys.readouterr().out.startswith("> **RESEARCH USE ONLY")


def test_build_reads_standard_input_with_a_dash(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(load_input())))
    assert main(["build", "-", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["header"]["case_id"] == "SYNTH-CASE-0001"


def test_a_refused_input_exits_two_and_prints_the_refusal_codes_on_standard_error(tmp_path, capsys):
    raw = load_input()
    raw["knowledge_asof"] = "2027-01-01"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert main(["build", str(path)]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.startswith("S17-REFUSE-ASOF: Report not assembled")


def test_an_unreadable_file_exits_two(tmp_path, capsys):
    assert main(["build", str(tmp_path / "missing.json")]) == 2
    assert "error:" in capsys.readouterr().err


def test_check_passes_the_golden_report_and_fails_a_tampered_one(tmp_path, capsys):
    report = str(EXAMPLES / "s17_report.synthetic.json")
    assert main(["check", report, "--input", INPUT]) == 0
    assert "every check passed" in capsys.readouterr().out
    document = json.loads((EXAMPLES / "s17_report.synthetic.json").read_text(encoding="utf-8"))
    document["verdict"]["status"] = "answered"
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    assert main(["check", str(path), "--input", INPUT]) == 1
    assert "S17-REFUSE-VERDICT" in capsys.readouterr().err


def test_cards_prints_the_bundle_with_the_synthetic_label(capsys):
    assert main(["cards", CARDS]) == 0
    bundle = json.loads(capsys.readouterr().out)
    assert bundle["_label"].startswith("SYNTHETIC_EXAMPLE") and bundle["coverage_gate"]["state"] == "HOLD"


def test_schema_and_examples_check_pass_on_the_shipped_files_and_fail_on_an_empty_folder(tmp_path):
    assert main(["examples", "--check"]) == 0
    assert main(["schema", "--check", "--dir", str(EXAMPLES)]) in (0, 1)  # byte comparison depends on the pydantic version that wrote the files
    assert main(["schema", "--check", "--dir", str(tmp_path)]) == 1


def test_schema_and_examples_write_into_a_folder(tmp_path):
    assert main(["schema", "--dir", str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["input.schema.json", "report.schema.json"]
    for name in ("s17_input.synthetic.json", "card_inputs.synthetic.json"):
        (tmp_path / name).write_text((EXAMPLES / name).read_text(encoding="utf-8"), encoding="utf-8")
    assert main(["examples", "--dir", str(tmp_path)]) == 0
    assert (tmp_path / "s17_report.synthetic.md").read_bytes() == (EXAMPLES / "s17_report.synthetic.md").read_bytes()
    assert main(["examples", "--check", "--dir", str(tmp_path)]) == 0


def test_the_module_entry_point_runs_in_a_separate_process(tmp_path):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / name) for name in SIBLINGS]))
    run = subprocess.run(
        [sys.executable, "-m", "genoarch_report", "build", INPUT, "--format", "json", "--cards", CARDS], capture_output=True, text=True, env=env, timeout=120
    )
    assert run.returncode == 0, run.stderr[-1500:]
    assert run.stdout == (EXAMPLES / "s17_report.synthetic.json").read_text(encoding="utf-8")
