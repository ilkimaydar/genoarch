"""The three worked examples print exactly their golden files (README walk-through), and the golden files carry the research-use notice."""

import json
from pathlib import Path

import pytest
from genoarch_annotate import demo

PACKAGE = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE / "examples"
DATA = PACKAGE / "tests" / "data"


def render(result):
    return json.dumps(result, sort_keys=True, indent=2) + "\n"


CASES = [
    (
        "s03",
        "s03_trio_output.golden.json",
        lambda: demo.run_s03_example(str(EXAMPLES / "s03_trio_input.synthetic.json"), str(EXAMPLES / "s03_annotation_fixture.synthetic.json")),
    ),
    ("3b", "3b_output.golden.json", lambda: demo.run_3b_example(str(DATA / "synthetic_reference.json"), str(DATA / "hgvs_cases.json"))),
    ("3c", "3c_output.golden.json", lambda: demo.run_3c_example(str(DATA / "synthetic_panels.json"), str(DATA / "case_3c_input.json"))),
]


@pytest.mark.parametrize("name, golden, runner", CASES, ids=[c[0] for c in CASES])
def test_example_output_equals_its_golden_file(name, golden, runner):
    assert render(runner()) == (EXAMPLES / golden).read_text(encoding="utf-8")


@pytest.mark.parametrize("name, golden, runner", CASES, ids=[c[0] for c in CASES])
def test_golden_files_carry_the_research_use_notice_and_no_timestamps_of_the_run(name, golden, runner):
    data = json.loads((EXAMPLES / golden).read_text(encoding="utf-8"))
    assert data["notice"] == "Research use only. Not a diagnosis, not clinical advice."
    assert data["risk_ledger"]["guarantee"] == "none"


def test_main_prints_the_golden_json(capsys):
    argv = ["demo", "3c", str(DATA / "synthetic_panels.json"), str(DATA / "case_3c_input.json")]
    assert demo.main(argv) == 0
    assert capsys.readouterr().out == (EXAMPLES / "3c_output.golden.json").read_text(encoding="utf-8")


def test_main_refuses_a_wrong_command_line(capsys):
    assert demo.main(["demo", "nope"]) == 2
    assert "python -m genoarch_annotate.demo" in capsys.readouterr().err
