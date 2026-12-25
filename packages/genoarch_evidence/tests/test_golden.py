"""Golden outputs: the worked example and eight rule-path cases, byte for byte. `GENOARCH_UPDATE_GOLDEN=1` rewrites them (review the diff first)."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from genoarch_evidence import assess
from genoarch_evidence.__main__ import load_input, main

from ._helpers import EXAMPLES, PACKAGE_DIR

PAIRS = [(EXAMPLES / "example_input.synthetic.json", EXAMPLES / "example_output.golden.json")] + [
    (p, p.with_name(p.name.replace(".synthetic.json", ".golden.json"))) for p in sorted((EXAMPLES / "cases").glob("*.synthetic.json"))
]


def render(path) -> str:
    return json.dumps(assess(load_input(path)), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def test_there_are_nine_pairs():
    assert len(PAIRS) == 9


@pytest.mark.parametrize("source,golden", PAIRS, ids=[p[0].stem for p in PAIRS])
def test_output_equals_the_golden_file(source, golden):
    text = render(source)
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        golden.write_text(text, encoding="utf-8")
    assert golden.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("source,golden", PAIRS, ids=[p[0].stem for p in PAIRS])
def test_every_example_input_carries_the_synthetic_header(source, golden):
    data = json.loads(source.read_text(encoding="utf-8"))
    assert data["_synthetic"].startswith("SYNTHETIC, not a real person")


def test_the_output_is_identical_on_a_second_run_and_in_a_fresh_interpreter():
    first = render(PAIRS[0][0])
    assert render(PAIRS[0][0]) == first
    code = "import sys; sys.path[:0] = sys.argv[2:]; sys.argv = ['x', sys.argv[1]]; from genoarch_evidence.__main__ import main; raise SystemExit(main())"
    paths = [str(PACKAGE_DIR.parent / n) for n in ("genoarch_schema", "genoarch_interop", "genoarch_prov", "genoarch_evidence")]
    done = subprocess.run([sys.executable, "-I", "-c", code, str(PAIRS[0][0]), *paths], capture_output=True, text=True, check=True)
    assert done.stdout == first


def test_the_command_line_prints_the_golden_and_refuses_a_reserved_ruleset(tmp_path, capsys):
    assert main([str(PAIRS[0][0])]) == 0
    assert capsys.readouterr().out == PAIRS[0][1].read_text(encoding="utf-8")
    bad = load_input(PAIRS[0][0])
    bad["params"]["ruleset"] = "svc_v4"
    path = tmp_path / "in.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    assert main([str(path)]) == 2 and "RULESET_NOT_AVAILABLE" in capsys.readouterr().err
    out = tmp_path / "out.json"
    assert (
        main([str(PAIRS[0][0]), "--out", str(out)]) == 0
        and out.read_text(encoding="utf-8").endswith("\n")
        and json.loads(out.read_text(encoding="utf-8"))["stage"] == "S04"
    )
