"""The package root: what it exports, that every export is documented, and that versions and files agree."""
import ast
import inspect
import re
from pathlib import Path

import genoarch_schema
import pytest
from genoarch_schema import _version

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SOURCE = PACKAGE_ROOT / "genoarch_schema"


def test_every_exported_name_exists_and_the_list_is_sorted_and_free_of_duplicates():
    names = genoarch_schema.__all__
    assert len(names) == len(set(names)) and names == sorted(names, key=lambda n: (not n.isupper(), n))
    assert [n for n in names if not hasattr(genoarch_schema, n)] == []


def test_the_version_is_one_string_in_the_module_the_package_root_and_pyproject():
    pyproject = (PACKAGE_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    declared = re.search(r'^version = "([^"]+)"', pyproject, re.MULTILINE).group(1)
    assert genoarch_schema.__version__ == _version.__version__ == declared
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", declared)


@pytest.mark.parametrize("name", [n for n in genoarch_schema.__all__ if n != "__version__"])
def test_every_exported_class_and_function_has_a_docstring(name):
    obj = getattr(genoarch_schema, name)
    if inspect.isclass(obj) or inspect.isfunction(obj):
        assert inspect.getdoc(obj), f"{name} has no docstring"
    else:
        assert isinstance(obj, dict), f"{name} is neither a class, a function nor a rule table"


def test_every_module_has_a_docstring_and_every_public_function_has_type_hints():
    for path in sorted(SOURCE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert ast.get_docstring(tree), f"{path.name} has no module docstring"
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                assert node.returns is not None, f"{path.name}:{node.name} has no return annotation"
                missing = [a.arg for a in node.args.args + node.args.kwonlyargs if a.annotation is None and a.arg not in ("self", "cls")]
                assert missing == [], f"{path.name}:{node.name} lacks annotations for {missing}"


NEWER_THAN_310 = {"tomllib", "Self", "StrEnum", "LiteralString", "Never", "assert_never", "override", "batched", "ExceptionGroup", "TaskGroup", "UTC"}


def test_the_source_has_no_todo_marker_and_names_no_library_feature_newer_than_python_310():
    """No Python 3.10 interpreter was available when this was written, so this scan and the syntax check below stand in for a run on 3.10."""
    for path in sorted(SOURCE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\b(?:TODO|FIXME)\b", text), path.name
        used = {node.id for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Name)}
        used |= {node.attr for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Attribute)}
        used |= {alias.name.split(".")[0] for node in ast.walk(ast.parse(text)) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
        assert used & NEWER_THAN_310 == set(), path.name


def test_the_package_runs_on_the_oldest_supported_syntax():
    for path in sorted(SOURCE.glob("*.py")) + sorted((PACKAGE_ROOT / "tests").glob("*.py")):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))
