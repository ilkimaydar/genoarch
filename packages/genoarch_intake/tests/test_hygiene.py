"""Hygiene of the package files: no personal identifier, token or proxy host, Python 3.10 grammar, no eval, documented public API, SYNTHETIC data."""
import ast
import inspect
import re
from pathlib import Path

import genoarch_intake
import pytest
import yaml

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PACKAGE_ROOT.parent.parent
TEXT_SUFFIXES = {".py", ".yaml", ".yml", ".md", ".json", ".tsv", ".toml", ".txt"}
FILES = sorted(p for p in PACKAGE_ROOT.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts)
AT = chr(64)  # built at run time so that this file holds no address-shaped text
EMAIL = re.compile("[A-Za-z0-9._%+-]+" + re.escape(AT) + "[A-Za-z0-9-]+" + r"\.[A-Za-z]{2,}")
# fragments, so that the patterns are not literally in this file
SECRET_PATTERNS = [
    re.compile("gh" + "p_[A-Za-z0-9]{20,}"), re.compile("hf" + "_[A-Za-z0-9]{20,}"), re.compile("sk" + "-[A-Za-z0-9]{20,}"),
    re.compile("AK" + "IA[0-9A-Z]{16}"), re.compile("Bear" + "er [A-Za-z0-9._-]{20,}"), re.compile("-----BEGIN [A-Z ]*PRIVATE" + " KEY-----"),
    re.compile("https?://[^\\s/]*:[^\\s/]*" + AT),
]
PROXY_WORDS = ("agent" + "-proxy", "HTTPS" + "_PROXY", "ccr" + "/ca-bundle")


def read(path):
    return path.read_text(encoding="utf-8")


def test_the_package_has_the_files_the_tests_expect():
    assert len(FILES) > 40
    names = {p.name for p in FILES}
    assert {"README.md", "pyproject.toml", "conftest.py", "s19_rules.yaml", "s19_eras.yaml", "hpo_onset.yaml", "s19_synthetic_checks.yaml"} <= names


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(PACKAGE_ROOT)))
def test_no_file_holds_an_email_address_a_token_a_key_or_a_proxy_host(path):
    text = read(path)
    assert not EMAIL.search(text), "address-shaped text"
    for pattern in SECRET_PATTERNS:
        assert not pattern.search(text), pattern.pattern
    assert not any(word in text for word in PROXY_WORDS)


PY_FILES = [p for p in FILES if p.suffix == ".py"]


@pytest.mark.parametrize("path", PY_FILES, ids=lambda p: str(p.relative_to(PACKAGE_ROOT)))
def test_every_python_file_parses_with_the_python_3_10_grammar(path):
    ast.parse(read(path), filename=str(path), feature_version=(3, 10))


@pytest.mark.parametrize("path", [p for p in PY_FILES if "tests" not in p.parts and p.name != "conftest.py"], ids=lambda p: p.name)
def test_the_package_source_never_calls_eval_exec_or_compile_and_never_imports_pickle(path):
    tree = ast.parse(read(path))
    called = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert not called & {"eval", "exec", "compile", "__import__"}
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level == 0}
    assert not imported & {"pickle", "marshal", "shelve", "ctypes"}


@pytest.mark.parametrize("path", [p for p in PY_FILES if "tests" not in p.parts and p.name != "conftest.py"], ids=lambda p: p.name)
def test_every_module_has_a_docstring_and_a_line_limit_of_160(path):
    assert ast.get_docstring(ast.parse(read(path)))
    lines = [re.sub(r"\s+# type: ignore.*$", "", line) for line in read(path).splitlines()]  # a trailing pragma does not count, as in ruff
    assert max(len(line) for line in lines) <= 160


@pytest.mark.parametrize("name", [n for n in genoarch_intake.__all__ if n != "__version__"])
def test_every_exported_name_is_documented_and_every_exported_function_is_typed(name):
    obj = getattr(genoarch_intake, name)
    assert inspect.getdoc(obj), name
    if inspect.isfunction(obj):
        hints = inspect.signature(obj)
        assert hints.return_annotation is not inspect.Signature.empty, name
        assert all(p.annotation is not inspect.Parameter.empty for p in hints.parameters.values()), name


def test_the_version_is_one_string_the_same_in_pyproject_and_the_module():
    match = re.search(r'^version = "([^"]+)"', read(PACKAGE_ROOT / "pyproject.toml"), re.MULTILINE)
    assert match and match.group(1) == genoarch_intake.__version__ == "0.1.0"


def test_pyproject_lists_the_runtime_dependencies_and_the_data_files():
    text = read(PACKAGE_ROOT / "pyproject.toml")
    for needle in ("pydantic>=2.5", "genoarch-schema", "PyYAML>=6", "data/*.yaml", 'requires-python = ">=3.10"'):
        assert needle in text


@pytest.mark.parametrize("name", ["s19_synthetic_checks.yaml"])
def test_the_synthetic_data_file_carries_its_label(name):
    assert yaml.safe_load(read(PACKAGE_ROOT / "genoarch_intake" / "data" / name))["label"].startswith("SYNTHETIC")


def test_every_json_fixture_is_labelled_synthetic():
    fixtures = sorted((PACKAGE_ROOT / "tests" / "fixtures").rglob("*.json"))
    assert len(fixtures) == 5
    for path in fixtures:
        assert "SYNTHETIC" in read(path)[:2000], path.name


def test_the_golden_files_are_tab_separated_text_with_a_synthetic_header():
    for path in sorted((PACKAGE_ROOT / "tests" / "golden").glob("*.tsv")):
        assert read(path).splitlines()[0].startswith("#") and "SYNTHETIC" in read(path).splitlines()[0], path.name
