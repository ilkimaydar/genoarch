"""The worked example: the input file is SYNTHETIC and regenerable, the output equals the golden file line by line, and the README carries that output."""

import json
import subprocess
import sys

from genoarch_review import example

from ._helpers import EXAMPLES, PACKAGE_DIR, gov_record

INPUT = EXAMPLES / "walkthrough.input.json"
GOLDEN = EXAMPLES / "walkthrough.golden.txt"


def test_the_input_is_marked_synthetic_and_is_regenerated_exactly_by_the_builder():
    data = json.loads(INPUT.read_text(encoding="utf-8"))
    assert data["header"] == "SYNTHETIC, not a real person" and data["synthetic"] is True
    assert data == example.build_input()
    assert INPUT.read_text(encoding="utf-8") == json.dumps(example.build_input(), indent=2, sort_keys=True) + "\n"


def test_the_output_equals_the_golden_file_line_by_line():
    lines = example.run(json.loads(INPUT.read_text(encoding="utf-8")), gov_record())
    golden = GOLDEN.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "SYNTHETIC, not a real person" and len(lines) == len(golden)
    for number, (got, want) in enumerate(zip(lines, golden), 1):
        assert got == want, f"line {number}"


def test_the_module_entry_point_prints_the_golden_file():
    paths = [str(PACKAGE_DIR)] + [
        str(PACKAGE_DIR.parent / name) for name in ("genoarch_schema", "genoarch_prov", "genoarch_gov", "genoarch_interop", "genoarch_privacy")
    ]
    code = (
        f"import runpy, sys; sys.path[:0] = {paths!r}; sys.argv = ['genoarch_review.example', {str(INPUT)!r}]; "
        "runpy.run_module('genoarch_review.example', run_name='__main__')"
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-1500:]
    assert run.stdout == GOLDEN.read_text(encoding="utf-8")


def test_the_golden_output_holds_no_full_length_hash_and_no_secret_looking_value():
    import re

    text = GOLDEN.read_text(encoding="utf-8")
    assert not re.search(r"[0-9a-f]{20,}", text)
    assert "Research use only" in text


def test_the_readme_embeds_the_golden_output_and_names_the_input():
    readme = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    assert GOLDEN.read_text(encoding="utf-8") in readme and "walkthrough.input.json" in readme


def test_the_synthetic_governance_record_is_an_unedited_copy_of_the_gate_packages_example():
    name = "cgr_c0_public_case.synthetic.json"
    theirs = PACKAGE_DIR.parent / "genoarch_gov" / "examples" / "sf1_cgr" / name
    if theirs.exists():
        assert (EXAMPLES / name).read_bytes() == theirs.read_bytes()
    assert json.loads((EXAMPLES / name).read_text(encoding="utf-8"))["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"
