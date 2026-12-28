"""The public API: what `__all__` names exists, is documented in the README table, and the package imports without side effects."""

import importlib
import re

import genoarch_compounds as pkg
import pytest

from .helpers import PACKAGE_DIR


def test_every_name_in_all_exists_and_all_has_no_duplicates():
    assert len(pkg.__all__) == len(set(pkg.__all__))
    for name in pkg.__all__:
        assert hasattr(pkg, name), name


def test_the_version_matches_the_project_file():
    pyproject = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{pkg.__version__}"' in pyproject and 'name = "genoarch-compounds"' in pyproject


def test_every_public_function_and_class_has_a_docstring():
    for name in pkg.__all__:
        obj = getattr(pkg, name)
        if callable(obj) and not name.startswith("__"):
            assert (obj.__doc__ or "").strip(), name


def test_the_readme_table_lists_every_public_name():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    table = text.split("## Public API", 1)[1].split("\n## ", 1)[0]
    missing = [name for name in pkg.__all__ if name != "__version__" and f"`{name}`" not in table]
    assert missing == []


@pytest.mark.parametrize(
    "module",
    ["abstain", "actives", "assemble", "cli", "documents", "mechanism", "models", "provenance", "scope", "split", "targets", "templates", "tiers", "vocab"],
)
def test_each_module_imports_on_its_own(module):
    importlib.import_module(f"genoarch_compounds.{module}")


def test_the_command_line_refuses_an_input_that_is_not_labelled_synthetic(tmp_path, capsys):
    from genoarch_compounds.cli import main

    path = tmp_path / "x.json"
    path.write_text('{"input": {}}', encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["s11", str(path)])
    assert main(["bogus", str(path)]) == 2


def test_the_command_line_prints_a_short_error_without_the_rejected_value(tmp_path, capsys):
    import json

    from genoarch_compounds.cli import main

    doc = json.loads((PACKAGE_DIR / "examples" / "s11_case.synthetic.json").read_text(encoding="utf-8"))
    doc["input"]["case_id"] = "has space and SECRET-LOOKING-VALUE"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert main(["s11", str(path)]) == 2
    err = capsys.readouterr().err
    assert "does not match" in err and "SECRET-LOOKING-VALUE" not in err


def test_the_three_example_commands_run(capsys):
    from genoarch_compounds.cli import main

    for command in ("s11", "reports", "split"):
        name = "reports_11e" if command == "reports" else "s11_case"
        assert main([command, str(PACKAGE_DIR / "examples" / f"{name}.synthetic.json")]) == 0
    out = re.sub(r"\s+", " ", capsys.readouterr().out)
    assert "Research use only" in out and "no_leak=True" in out
