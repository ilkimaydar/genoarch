"""The worked example: a synthetic case file in, the golden output out, and parity of the provenance block with the S01 worked example."""
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import FIXTURES, PACKAGE_DIR, REAL_INDEX
from genoarch_phenotyping_ext.__main__ import SYNTHETIC_NOTICE, load_registry, load_synthetic, main, run_example

EXAMPLES = PACKAGE_DIR / "examples"
CASE, REGISTRY, GOLDEN = EXAMPLES / "s01_input.synthetic.json", EXAMPLES / "release_registry.synthetic.json", EXAMPLES / "golden_output.json"
CALIBRATION = FIXTURES / "synthetic_calibration.json"
needs_index = pytest.mark.skipif(not REAL_INDEX.exists(), reason="real index not built (run make index)")


def text_of(result):
    return json.dumps(result, indent=2, ensure_ascii=False) + "\n"


def assert_same_json(actual_text, golden_text, rel_tol=1e-12):
    """The two texts hold the same JSON: same keys in the same order, same strings, integers and list lengths, floats equal to 12 significant digits.

    The last digit of a float depends on the maths library of the machine: the same commit passed on one GitHub runner and failed on another, in the
    last digit of the `gain` values only. So the texts are not compared byte for byte."""

    def check(actual, golden, where):
        if isinstance(actual, float) or isinstance(golden, float):
            assert isinstance(actual, (int, float)) and isinstance(golden, (int, float)), where
            assert math.isclose(actual, golden, rel_tol=rel_tol, abs_tol=1e-12), where
        elif isinstance(actual, dict):
            assert isinstance(golden, dict) and list(actual) == list(golden), where
            for key in actual:
                check(actual[key], golden[key], f"{where}/{key}")
        elif isinstance(actual, list):
            assert isinstance(golden, list) and len(actual) == len(golden), where
            for index, (a, g) in enumerate(zip(actual, golden)):
                check(a, g, f"{where}[{index}]")
        else:
            assert type(actual) is type(golden) and actual == golden, where

    check(json.loads(actual_text), json.loads(golden_text), "")


def test_the_comparison_ignores_the_last_digit_of_a_float_and_nothing_else():
    base = '{"a": [1, 0.5150965857253054, "x"]}'
    assert_same_json(base, '{"a": [1, 0.5150965857253055, "x"]}')
    for other in ('{"a": [1, 0.5150965857253054, "y"]}', '{"a": [2, 0.5150965857253054, "x"]}', '{"a": [1, 0.52, "x"]}',
                  '{"b": [1, 0.5150965857253054, "x"]}', '{"a": [1, 0.5150965857253054]}'):
        with pytest.raises(AssertionError):
            assert_same_json(base, other)


@needs_index
def test_the_example_reproduces_the_golden_file():
    result = run_example(CASE, REAL_INDEX, REGISTRY, CALIBRATION, ["HP:0000365"])
    assert_same_json(text_of(result), GOLDEN.read_text(encoding="utf-8"))


@needs_index
def test_the_command_line_prints_the_golden_file(capsys):
    assert main([str(CASE), "--index", str(REAL_INDEX), "--registry", str(REGISTRY), "--calibration", str(CALIBRATION), "--accept", "HP:0000365"]) == 0
    assert_same_json(capsys.readouterr().out, GOLDEN.read_text(encoding="utf-8"))


@needs_index
def test_the_provenance_block_equals_the_one_of_the_s01_worked_example():
    spec = json.loads((FIXTURES / "S01_worked_example.synthetic.json").read_text(encoding="utf-8"))["case_proceed"]["output"]["provenance"]
    mine = json.loads(GOLDEN.read_text(encoding="utf-8"))["output"]["provenance"]
    for key in ("ontology_release", "annotation_release", "index_sha256", "engine", "as_of_date", "releases_behind"):
        assert mine[key] == spec[key], key
    assert set(mine["models"]) == set(spec["models"]) and list(mine) == list(spec)


@needs_index
def test_the_blocks_agree_with_the_s01_worked_example_where_the_engine_is_not_involved():
    spec = json.loads((FIXTURES / "S01_worked_example.synthetic.json").read_text(encoding="utf-8"))["case_proceed"]["output"]
    mine = json.loads(GOLDEN.read_text(encoding="utf-8"))["output"]
    assert set(mine["s1b"]["present"]) == set(spec["s1b"]["present"]) and mine["s1b"]["absent"] == spec["s1b"]["absent"]
    assert mine["s1b"]["passthrough"] == spec["s1b"]["passthrough"]
    mine_terms = [(t["id"], t["assertion"], t["spans"]) for t in mine["s1a"]["terms"]]
    spec_terms = [(t["id"], t["assertion"], t["spans"]) for t in spec["s1a"]["terms"]]
    assert mine_terms == spec_terms and len(mine_terms) == 5
    assert list(mine["s1c"]) == list(spec["s1c"])


@needs_index
def test_the_example_shows_the_honest_outcome_not_the_illustrative_one():
    mine = json.loads(GOLDEN.read_text(encoding="utf-8"))["output"]
    assert mine["s1d"]["verdict"] == "abstain" and mine["s1d"]["reason_code"] == "SET_EMPTY" and mine["s1c"]["uncertainty"]["top1_posterior"] < 0.01
    assert mine["provenance"]["calibration_run_id"].startswith("SYNTHETIC")


def test_every_example_and_fixture_file_is_marked_synthetic():
    for path in [*EXAMPLES.glob("*.json"), *FIXTURES.glob("*.json")]:
        assert json.loads(path.read_text(encoding="utf-8")).get("synthetic_notice") == SYNTHETIC_NOTICE, path.name


def test_an_example_without_the_notice_is_refused(tmp_path):
    bad = tmp_path / "case.json"
    bad.write_text(json.dumps({"case_id": "x"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_synthetic(bad)


def test_the_registry_file_gives_two_releases():
    assert [(r.tag, r.published.isoformat()) for r in load_registry(REGISTRY)] == [("v2026-09-01", "2026-09-01"), ("v2026-12-09", "2026-12-09")]


def test_the_spec_copy_has_not_drifted_from_the_original():
    spec_dir = os.environ.get("GENOARCH_SPEC_DIR")
    if not spec_dir:
        pytest.skip("GENOARCH_SPEC_DIR is not set")
    path = Path(spec_dir) / "S01_examples" / "S01_worked_example.synthetic.json"
    if not path.is_file():
        pytest.skip("GENOARCH_SPEC_DIR is set but its folder has no S01_examples folder with the worked example; it must be the folder that holds S01_examples")
    original = json.loads(path.read_text(encoding="utf-8"))
    copy = json.loads((FIXTURES / "S01_worked_example.synthetic.json").read_text(encoding="utf-8"))
    copy.pop("synthetic_notice")
    assert copy == original


@needs_index
def test_the_module_runs_as_a_command_in_a_fresh_interpreter():
    code = (
        "import sys; sys.path[:0] = sys.argv[1].split(':'); from genoarch_phenotyping_ext.__main__ import main; "
        "raise SystemExit(main(sys.argv[2:]))"
    )
    paths = ":".join(str(p) for p in sys.path if p and Path(p).exists() and ("genoarch" in p or p.endswith("core")))
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, paths, str(CASE), "--index", str(REAL_INDEX), "--registry", str(REGISTRY), "--calibration", str(CALIBRATION),
         "--accept", "HP:0000365"], capture_output=True, text=True, timeout=120, check=False,
    )
    assert done.returncode == 0
    assert_same_json(done.stdout, GOLDEN.read_text(encoding="utf-8"))
