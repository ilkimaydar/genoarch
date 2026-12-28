"""Golden outputs of the three worked examples (byte-stable).

Set GENOARCH_UPDATE_GOLDEN=1 to rewrite them after a reviewed change; the default run needs no variable.
"""

import io
import json
import os
from contextlib import redirect_stdout

import pytest
from genoarch_compounds.cli import compute_s11, main
from genoarch_compounds.treatment_reports import ReportsInput, build_reading_list

from .helpers import EXAMPLES, reports_doc, s11_doc

CASES = {
    "s11_case": ("s11", EXAMPLES / "s11_case.synthetic.json"),
    "reports_11e": ("reports", EXAMPLES / "reports_11e.synthetic.json"),
    "split": ("split", EXAMPLES / "s11_case.synthetic.json"),
}


def cli_text(command, path, *flags):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        assert main([command, str(path), *flags]) == 0
    return buffer.getvalue()


def json_text(name):
    if name == "s11_case":
        return json.dumps([out.model_dump(mode="json") for out in compute_s11(s11_doc())], indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return json.dumps(build_reading_list(ReportsInput.model_validate(reports_doc()["input"])), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def check(path, text):
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        path.write_text(text, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == text, f"{path.name} differs from the current output"


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_text_output_equals_the_golden_file(name):
    command, path = CASES[name]
    check(EXAMPLES / f"{name}.golden.txt", cli_text(command, path))


@pytest.mark.parametrize("name", ["s11_case", "reports_11e"])
def test_the_json_output_equals_the_golden_file(name):
    check(EXAMPLES / f"{name}.golden.json", json_text(name))


@pytest.mark.parametrize("name", ["s11_case", "reports_11e"])
def test_the_cli_json_flag_prints_the_same_bytes_as_the_golden_json(name):
    command, path = CASES[name]
    assert cli_text(command, path, "--json") == json_text(name).rstrip("\n") + "\n"
