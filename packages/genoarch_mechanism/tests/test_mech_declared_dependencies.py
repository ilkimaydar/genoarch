"""The declared dependencies cover the sibling packages the code imports (VER13-018).

The packages run from the repository through conftest.py, so a dependency name that was missing from pyproject.toml never failed a test. This test reads
the code and the pyproject instead: every `genoarch_*` package that the source imports is a declared dependency, every one that the tests import is declared
in the dependencies or the test extra, and every declared `genoarch-*` name is a package of this repository.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
PACKAGES = PACKAGE.parent
SELF = PACKAGE.name


def _declared(section: str) -> set[str]:
    tomllib = pytest.importorskip("tomllib")
    project = tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    entries = project["dependencies"] if section == "dependencies" else project["optional-dependencies"][section]
    return {re.match(r"[A-Za-z0-9_.-]+", entry).group(0).lower().replace("_", "-") for entry in entries}


def _imported(folder: Path) -> set[str]:
    """The distribution names (hyphenated) of the other genoarch packages that the .py files under `folder` import."""
    found: set[str] = set()
    for path in sorted(folder.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return {name.replace("_", "-") for name in found if name.startswith("genoarch_") and name != SELF}


def test_the_scan_finds_the_known_sibling_imports():
    assert {"genoarch-schema", "genoarch-connectors", "genoarch-resources"} <= _imported(PACKAGE / SELF)


def test_every_sibling_the_source_imports_is_a_declared_dependency():
    missing = _imported(PACKAGE / SELF) - _declared("dependencies")
    assert missing == set(), f"imported by the source, not declared: {sorted(missing)}"


def test_every_sibling_the_tests_import_is_declared_in_the_dependencies_or_the_test_extra():
    missing = _imported(PACKAGE / "tests") - _declared("dependencies") - _declared("test")
    assert missing == set(), f"imported by the tests, not declared: {sorted(missing)}"


def test_every_declared_sibling_is_a_package_of_this_repository():
    names = sorted(n for n in _declared("dependencies") | _declared("test") if n.startswith("genoarch-"))
    assert names
    for name in names:
        project_file = PACKAGES / name.replace("-", "_") / "pyproject.toml"
        assert project_file.is_file(), name
        assert re.search(rf'^name = "{re.escape(name)}"$', project_file.read_text(encoding="utf-8"), re.M), name
