"""The worked example (README walk-through and golden files), the command line and the README against the code."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import genoarch_pedigree
import pytest
from genoarch_pedigree import parse_ped, run, to_ped
from genoarch_pedigree.cli import main

from ._helpers import EXAMPLES, PACKAGE_DIR, SYNTHETIC_HEADER

REQUEST = EXAMPLES / "worked_request.json"
UPDATE = os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1"


def cli(args, capsys) -> tuple[int, str]:
    code = main([str(a) for a in args])
    return code, capsys.readouterr().out


def check_golden(name: str, text: str) -> None:
    path = EXAMPLES / name
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == text


def test_the_summary_golden(capsys) -> None:
    code, out = cli([REQUEST], capsys)
    assert code == 0
    check_golden("worked_summary.txt", out)


def test_the_full_output_golden(capsys) -> None:
    code, out = cli([REQUEST, "--json"], capsys)
    assert code == 0 and json.loads(out) == run(json.loads(REQUEST.read_text(encoding="utf-8")))
    check_golden("worked_output.json", out)


def test_the_drawing_golden(capsys) -> None:
    code, out = cli([REQUEST, "--draw"], capsys)
    assert code == 0 and json.loads(out)["state"] == "rows"
    check_golden("worked_drawing.json", out)


def _request_with(tmp_path, old: str, new: str):
    """A copy of the worked request in which `old` is replaced by `new` in the family block (every id here is invented)."""
    request = json.loads(REQUEST.read_text(encoding="utf-8"))
    request["family"]["body"] = request["family"]["body"].replace(old, new)
    path = tmp_path / "changed_request.json"
    path.write_text(json.dumps(request), encoding="utf-8")
    return path


def test_the_drawing_never_echoes_an_id_that_fails_the_id_shape_rule(tmp_path, capsys) -> None:
    path = _request_with(tmp_path, "S1 ", "1999-01-02 ")  # a person id of the shape of a date
    assert "1999-01-02" not in cli([path, "--json"], capsys)[1]  # the full output already hides it
    code, out = cli([path, "--draw"], capsys)
    assert code == 2 and out == "not an S16 request: E_ID_SHAPE\n"


def test_the_drawing_shows_the_same_safe_family_id_as_the_full_output(tmp_path, capsys) -> None:
    path = _request_with(tmp_path, "SYN-F1", "1999-01-02")  # a family id of the shape of a date
    assert json.loads(cli([path, "--json"], capsys)[1])["family_id"] == "FAMILY"
    code, out = cli([path, "--draw"], capsys)
    assert code == 0 and "1999-01-02" not in out and json.loads(out)["family_id"] == "FAMILY"


def test_the_readme_prints_what_the_command_prints() -> None:
    readme = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    golden = (EXAMPLES / "worked_summary.txt").read_text(encoding="utf-8")
    assert golden.strip() in readme


def test_the_example_files_are_synthetic_and_consistent() -> None:
    request = json.loads(REQUEST.read_text(encoding="utf-8"))
    assert request["_note"].startswith(SYNTHETIC_HEADER) and request["synthetic"] is True
    ped_text = (EXAMPLES / "syn_f1.ped").read_text(encoding="utf-8")
    assert ped_text.splitlines()[0].startswith("# " + SYNTHETIC_HEADER) and request["family"]["body"] == ped_text
    parsed = parse_ped(ped_text).pedigree
    assert parse_ped(to_ped(parsed)).pedigree.persons == parsed.persons


def test_the_golden_output_reproduces_the_spec_numbers() -> None:
    golden = json.loads((EXAMPLES / "worked_output.json").read_text(encoding="utf-8"))
    assert golden["segregation"]["bayes_factor"] == pytest.approx(25.8286634820937, rel=1e-12) and golden["segregation"]["points"] == 3.2
    assert golden["pedigree"]["identity_checked"] is True and golden["verdict"] == "complete"


@pytest.mark.parametrize("name", [n for n in genoarch_pedigree.__all__ if n != "__version__"])
def test_the_readme_names_every_public_name(name) -> None:
    assert name in (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def test_the_cli_refuses_what_is_not_a_request(tmp_path, capsys) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{\"family\": 3, \"zzz\": \"placeholder-text\"}", encoding="utf-8")
    code, out = cli([bad], capsys)
    assert code == 2 and out.startswith("not an S16 request: E_REQUEST_FIELD") and "placeholder-text" not in out
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    assert cli([broken], capsys)[0] == 2
    assert cli([tmp_path / "missing.json"], capsys)[0] == 2
    code, out = cli([], capsys)
    assert code == 2 and out.startswith("usage:")
    assert cli([REQUEST, "--nonsense"], capsys)[0] == 2


def test_the_module_runs_as_a_program_in_a_fresh_interpreter() -> None:
    siblings = [str(PACKAGE_DIR.parent / n) for n in ("genoarch_prov", "genoarch_interop", "genoarch_schema")] + [str(PACKAGE_DIR)]
    code = (
        f"import runpy, sys; sys.path[:0] = {siblings!r}; sys.argv = ['genoarch_pedigree', {str(REQUEST)!r}]; "
        "runpy.run_module('genoarch_pedigree', run_name='__main__')"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-1500:]
    assert done.stdout == (EXAMPLES / "worked_summary.txt").read_text(encoding="utf-8")
