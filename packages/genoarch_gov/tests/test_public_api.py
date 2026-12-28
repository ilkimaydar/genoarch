"""The public surface: what `genoarch_gov` exports, the signatures the stages call, and the package metadata."""

from __future__ import annotations
import __future__

import inspect
import re
from pathlib import Path

import genoarch_gov as gov
import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent


def test_every_exported_name_exists_and_none_is_listed_twice():
    assert len(gov.__all__) == len(set(gov.__all__))
    for name in gov.__all__:
        assert hasattr(gov, name), name


def test_nothing_public_is_missing_from_all():
    exported = set(gov.__all__)
    for name, value in vars(gov).items():
        if name.startswith("_") or inspect.ismodule(value) or isinstance(value, __future__._Feature):
            continue
        assert name in exported, "public name not in __all__: " + name


def test_check_has_the_signature_the_stages_call():
    parameters = inspect.signature(gov.check).parameters
    assert list(parameters) == ["record", "action", "ctx", "profile", "now"]
    assert [parameters[n].kind for n in ("record", "action", "ctx", "profile")] == [inspect.Parameter.POSITIONAL_OR_KEYWORD] * 4
    assert parameters["now"].kind is inspect.Parameter.KEYWORD_ONLY and parameters["now"].default is None
    assert parameters["ctx"].default is None and parameters["profile"].default is None
    from genoarch_gov import gate

    assert gov.check is gate.check


def test_check_amendment_and_project_signatures():
    parameters = inspect.signature(gov.check_amendment).parameters
    assert list(parameters) == ["old", "new", "now"] and parameters["now"].kind is inspect.Parameter.KEYWORD_ONLY
    assert list(inspect.signature(gov.project).parameters) == ["record"]
    assert list(inspect.signature(gov.verify_chain).parameters) == ["records", "anchor"]


def test_the_exported_callables_and_classes_have_docstrings():
    for name in gov.__all__:
        value = getattr(gov, name)
        if inspect.isfunction(value) or inspect.isclass(value):
            if name in ("Action", "Verdict"):
                continue
            assert (value.__doc__ or "").strip(), name


def test_the_stage_view_fields_are_the_projection_fields():
    import dataclasses

    assert tuple(f.name for f in dataclasses.fields(gov.StageView)) == gov.PROJECTION_FIELDS


def test_the_version_matches_the_project_file_and_the_module():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "%s"$' % re.escape(gov.__version__), text, re.MULTILINE)
    from genoarch_gov import _version

    assert _version.__version__ == gov.__version__ == "0.1.0"


def test_the_project_file_asks_for_python_3_10_and_only_the_allowed_dependencies():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^requires-python = ">=3\.10"$', text, re.MULTILINE)
    block = re.search(r"^dependencies = \[(.*?)\]", text, re.MULTILINE | re.DOTALL)
    assert block is not None
    names = sorted(re.findall(r'"([A-Za-z0-9_.-]+)', block.group(1)))
    assert names == ["genoarch-schema", "pydantic"]
    extras = re.search(r"^test = \[(.*?)\]", text, re.MULTILINE | re.DOTALL)
    assert extras is not None and sorted(re.findall(r'"([A-Za-z0-9_.-]+)', extras.group(1))) == ["hypothesis", "jsonschema", "pytest"]
    assert "httpx" not in text and "requests" not in text


def test_the_pinned_duo_file_is_shipped_as_package_data():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert "duo_pinned.json" in text and (PACKAGE_DIR / "genoarch_gov" / "duo_pinned.json").is_file()


@pytest.mark.parametrize(
    "name",
    [
        "README.md",
        "pyproject.toml",
        "conftest.py",
        "scripts/check_gov_calls.py",
        "genoarch_gov/__init__.py",
        "genoarch_gov/duo_pinned.json",
        "examples/sf1_cgr",
    ],
)
def test_the_files_the_brief_lists_exist(name):
    assert (PACKAGE_DIR / name).exists(), name


def test_the_acceptance_harness_is_runnable_as_a_module_and_exposes_main():
    from genoarch_gov import acceptance

    assert callable(acceptance.main) and callable(acceptance.run)
    assert list(inspect.signature(acceptance.run).parameters) == ["examples_dir", "schema_checks"]
