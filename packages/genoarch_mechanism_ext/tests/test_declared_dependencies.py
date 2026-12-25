"""The declared dependencies cover the sibling packages the code imports, and the string walker has one source (VER21-022).

The packages run from the repository through conftest.py, so a dependency name that was missing from pyproject.toml never failed a test. This test reads
the code and the pyproject instead: every `genoarch_*` package that the source imports is a declared dependency, every one that the tests import is declared
in the dependencies or the test extra, and every declared `genoarch-*` name is a package of this repository. The wording scan's `strings_of` is the
mechanism package's function, not a second copy of it.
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
    assert {"genoarch-mechanism", "genoarch-omics", "genoarch-schema"} <= _imported(PACKAGE / SELF)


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


def test_strings_of_is_the_mechanism_packages_function():
    from genoarch_mechanism.lint import strings_of as sibling
    from genoarch_mechanism_ext.lint import strings_of as own

    assert own is sibling


def test_strings_of_walks_keys_and_values_and_skips_what_is_not_a_string():
    from genoarch_mechanism_ext.lint import strings_of

    tree = {"a": ["x", ("y", 5)], "b": {"c": "z", "d": None}}
    assert strings_of(tree) == [
        ("$.<key>", "a"),
        ("$.a[0]", "x"),
        ("$.a[1][0]", "y"),
        ("$.<key>", "b"),
        ("$.b.<key>", "c"),
        ("$.b.c", "z"),
        ("$.b.<key>", "d"),
    ]
    assert strings_of("alone") == [("$", "alone")]
    assert strings_of(7) == []
