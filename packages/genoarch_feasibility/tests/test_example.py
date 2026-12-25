"""The worked example: bundle in, golden output out (the README walks through it), the command line and the example builder."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from genoarch_feasibility.__main__ import main, run_bundle

PACKAGE = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE / "examples"
BUNDLE = EXAMPLES / "s18_example.synthetic.json"


def environment():
    paths = [PACKAGE, PACKAGE.parent / "genoarch_schema", PACKAGE.parent / "genoarch_prov"]
    return {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": os.pathsep.join(str(path) for path in paths), "PYTHONDONTWRITEBYTECODE": "1"}


def test_the_bundle_carries_the_synthetic_header_and_only_invented_ids():
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
    assert bundle["_label"].startswith("SYNTHETIC, not a real person")
    assert all(re.fullmatch(r"SYNTH:GENE_[A-H]", item["gene"]["ensembl"]) for item in bundle["request"]["targets"])
    assert BUNDLE.read_text(encoding="utf-8").count("SYN-PM-") > 0 and "pubmed.ncbi" not in BUNDLE.read_text(encoding="utf-8")


def test_the_example_builder_check_passes_in_a_subprocess():
    done = subprocess.run([sys.executable, str(EXAMPLES / "build_example.py"), "--check"], capture_output=True, text=True, env=environment(), timeout=60)
    assert done.returncode == 0 and "example files match" in done.stdout


def test_the_command_line_prints_the_golden_markdown_and_json(capsys):
    assert main([str(BUNDLE)]) == 0
    assert capsys.readouterr().out == (EXAMPLES / "s18_example.golden.md").read_text(encoding="utf-8")
    assert main([str(BUNDLE), "--json"]) == 0
    assert capsys.readouterr().out == (EXAMPLES / "s18_example.golden.json").read_text(encoding="utf-8")


def test_python_dash_m_runs_in_a_fresh_interpreter():
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_feasibility", str(BUNDLE)], capture_output=True, text=True, env=environment(), cwd=str(PACKAGE), timeout=60
    )
    assert done.returncode == 0 and done.stdout == (EXAMPLES / "s18_example.golden.md").read_text(encoding="utf-8")


def test_an_unknown_bundle_key_exits_with_code_two_and_writes_nothing_to_stdout(tmp_path, capsys):
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
    bundle["surprise"] = 1
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps(bundle), encoding="utf-8")
    assert main([str(path)]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.startswith("refused:")


def test_run_bundle_gives_one_note_per_target_in_request_order():
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
    result = run_bundle(bundle)
    assert [note.target_id for note in result.notes] == [item["target_id"] for item in bundle["request"]["targets"]]
    assert [note.screen_state for note in result.notes] == ["NOTE_ISSUED", "NOTE_ISSUED", "SKIPPED", "NOT_OFFERED", "ABSTAINED", "NOTE_WITH_GAPS", "REFUSED"]
