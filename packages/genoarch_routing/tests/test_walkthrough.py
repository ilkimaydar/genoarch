"""The README walk-through runs, matches its golden file, and the README shows exactly that output."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_routing import RoutingError, walkthrough

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
BEGIN, END = "<!-- walkthrough:begin -->", "<!-- walkthrough:end -->"


def run_text():
    path = EXAMPLES / "walkthrough.synthetic.json"
    return walkthrough.run(json.loads(path.read_text(encoding="utf-8")), path.parent)


def test_the_walkthrough_output_equals_the_golden_file():
    assert run_text() == (EXAMPLES / "walkthrough.golden.txt").read_text(encoding="utf-8")


def test_the_input_header_says_it_is_synthetic_and_not_a_real_person():
    data = json.loads((EXAMPLES / "walkthrough.synthetic.json").read_text(encoding="utf-8"))
    assert next(iter(data)) == "_label" and data["_label"].startswith("SYNTHETIC, not a real person")
    assert run_text().splitlines()[0] == data["_label"]


def test_the_readme_shows_the_golden_output_between_its_markers():
    readme = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    block = readme.split(BEGIN, 1)[1].split(END, 1)[0]
    shown = block.strip().removeprefix("```text").removesuffix("```").strip("\n")
    assert shown == (EXAMPLES / "walkthrough.golden.txt").read_text(encoding="utf-8").rstrip("\n")


def test_an_input_that_does_not_say_it_is_synthetic_is_refused():
    data = json.loads((EXAMPLES / "walkthrough.synthetic.json").read_text(encoding="utf-8"))
    for label in ("a real case", "SYNTHETIC", "", None):
        with pytest.raises(RoutingError):
            walkthrough.run(dict(data, _label=label), EXAMPLES)


def test_the_command_in_the_readme_runs_in_a_fresh_interpreter_and_prints_the_golden_text():
    paths = [str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / name) for name in ("genoarch_schema", "genoarch_interop", "genoarch_gov", "genoarch_prov")]
    code = "import sys; sys.path[:0] = %r; from genoarch_routing import walkthrough; raise SystemExit(walkthrough.main(['x', %r]))" % (
        paths,
        str(EXAMPLES / "walkthrough.synthetic.json"),
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-1500:]
    assert run.stdout == (EXAMPLES / "walkthrough.golden.txt").read_text(encoding="utf-8")
    assert walkthrough.main(["x"]) == 2
