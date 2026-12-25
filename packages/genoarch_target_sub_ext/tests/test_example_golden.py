"""The worked example is byte-stable: the printed summary and the full JSON report equal the golden files, and every example file says it is SYNTHETIC."""

from __future__ import annotations

import json
import os
import subprocess
import sys

from genoarch_target_sub_ext import example

from ._helpers import EXAMPLE_INPUT, EXAMPLES, FIXTURES, PACKAGE_DIR, SIBLINGS_DIR, SYNTHETIC_LINE, load, report


def test_the_golden_json_report_is_byte_stable():
    text = json.dumps(report(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert text == (EXAMPLES / "golden_output.json").read_text(encoding="utf-8")


def test_the_golden_summary_is_byte_stable(capsys):
    assert example.main([str(EXAMPLE_INPUT)]) == 0
    assert capsys.readouterr().out == (EXAMPLES / "golden_stdout.txt").read_text(encoding="utf-8")


def test_the_module_entry_point_prints_the_same_summary_and_writes_the_same_json(tmp_path):
    """The README command: python -m with PYTHONPATH set (the isolated mode of the interpreter ignores PYTHONPATH, so it is not used here)."""
    names = ("genoarch_target", "genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_connectors")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(SIBLINGS_DIR / n) for n in names] + [str(PACKAGE_DIR)]))
    out = tmp_path / "report.json"
    run = subprocess.run(
        [sys.executable, "-m", "genoarch_target_sub_ext", str(EXAMPLE_INPUT), "--out", str(out)],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        cwd=tmp_path,
    )
    assert run.returncode == 0, run.stderr[-1500:]
    assert run.stdout == (EXAMPLES / "golden_stdout.txt").read_text(encoding="utf-8")
    assert out.read_text(encoding="utf-8") == (EXAMPLES / "golden_output.json").read_text(encoding="utf-8")


def test_every_example_file_says_it_is_synthetic():
    assert (EXAMPLES / "golden_stdout.txt").read_text(encoding="utf-8").splitlines()[0] == SYNTHETIC_LINE
    assert (EXAMPLES / "mane_select.synthetic.tsv").read_text(encoding="utf-8").splitlines()[0] == SYNTHETIC_LINE
    for name in ("worked_example.synthetic.json", "s4c_snapshot.synthetic.json", "golden_output.json"):
        assert load(EXAMPLES / name)["synthetic_notice"] == SYNTHETIC_LINE, name


def test_the_copied_spec_fixtures_keep_their_synthetic_headers():
    for path in sorted((FIXTURES / "sb9").glob("*.synthetic.json")):
        label = load(path).get("_label", "")
        assert label.startswith("SYNTHETIC"), path.name
    # the JSONL log has rows only (no header line, as in the spec folder); its name carries the label and every id in it is a SYNTH: id
    rows = [json.loads(line) for line in (FIXTURES / "sb9" / "egress_log.synthetic.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert rows and all(str(v).startswith("SYNTH:") for row in rows for v in row["vars"].values() if isinstance(v, str))


def test_the_report_is_deterministic_across_two_runs():
    again = json.dumps(example.run_example(EXAMPLE_INPUT), sort_keys=True)
    assert again == json.dumps(report(), sort_keys=True)
