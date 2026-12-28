"""Tests for identifier hygiene, Python 3.10 compatibility, documentation and the README examples.

Patterns that look like an email address, a key or a proxy host are built from fragments here, so this file never matches itself.
"""

import ast
import contextlib
import enum
import inspect
import io
import re
import runpy
import shlex
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

import genoarch_resources
import pytest
from genoarch_resources.cli import main
from genoarch_resources.fetch import USER_AGENT
from genoarch_resources.hygiene import scan_text
from pydantic import BaseModel

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_resources"
SKIP_DIRS = {"__pycache__", ".hypothesis", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
AT = "@"


def package_files(suffixes: Optional[Set[str]] = None) -> List[Path]:
    found = []
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and not (set(path.relative_to(PACKAGE_DIR).parts) & SKIP_DIRS):
            if suffixes is None or path.suffix in suffixes:
                found.append(path)
    return found


def python_files() -> List[Path]:
    return package_files({".py"})


def relative(path: Path) -> str:
    return str(path.relative_to(PACKAGE_DIR))


# the scanner


def test_scan_text_finds_an_email_address() -> None:
    assert scan_text("write to someone" + AT + "example.org about it") == ["email address"]


@pytest.mark.parametrize("text", ["Drugs" + AT + "FDA", "user" + AT + "localhost", AT + "handle", "a@b", "price 3 " + AT + " 5 each"])
def test_scan_text_leaves_things_that_are_not_addresses_alone(text: str) -> None:
    assert scan_text(text) == []


def test_scan_text_finds_a_library_proxy_host_in_any_case() -> None:
    host = "idm" + ".oclc" + ".org"
    assert scan_text("https://" + host + "/login") == ["library-proxy host"]
    assert scan_text(host.upper()) == ["library-proxy host"]


@pytest.mark.parametrize("prefix", ["hf" + "_", "sk" + "-", "ghp" + "_", "gho" + "_", "AIza"])
def test_scan_text_finds_key_prefixes_followed_by_a_long_string(prefix: str) -> None:
    assert scan_text(f"token = {prefix}{'A1' * 10}") == ["api-key prefix"]


@pytest.mark.parametrize(
    "text", ["hf" + "_short", "sk" + "-short", "task-specific-annotation-pipeline", "risk-assessment-framework-for-diagnosis", "hf and sk"]
)
def test_scan_text_does_not_flag_short_or_ordinary_hyphenated_words(text: str) -> None:
    assert scan_text(text) == []


def test_scan_text_finds_a_web_token() -> None:
    assert scan_text("eyJ" + "a" * 12 + "." + "b" * 12) == ["web token"]


def test_scan_text_reports_every_class_once_and_never_the_string() -> None:
    found = scan_text("a" + AT + "example.org idm" + ".oclc" + ".org hf" + "_" + "x" * 20 + " eyJ" + "a" * 12 + "." + "b" * 12)
    assert found == ["email address", "library-proxy host", "api-key prefix", "web token"]
    assert all(" " in name for name in found)


def test_scan_text_of_empty_text_is_empty() -> None:
    assert scan_text("") == []


def test_no_file_in_the_package_holds_an_email_address_key_or_proxy_host() -> None:
    dirty = {relative(path): scan_text(path.read_text(encoding="utf-8")) for path in package_files({".py", ".md", ".tsv", ".toml", ".txt"})}
    assert {name: classes for name, classes in dirty.items() if classes} == {}


def test_the_user_agent_is_generic_and_tied_to_the_package_version() -> None:
    assert USER_AGENT == f"genoarch-resources/{genoarch_resources.__version__}"
    assert AT not in USER_AGENT and "mailto" not in USER_AGENT.lower()


def test_no_library_code_sets_a_from_or_referer_header_or_a_mailto_address() -> None:
    source = (LIBRARY / "fetch.py").read_text(encoding="utf-8").lower()
    assert "mailto" not in source
    assert '"from"' not in source and '"referer"' not in source and "authorization" not in source


# test data is labelled and points at example hosts only


def test_every_data_file_for_tests_and_examples_is_labelled_synthetic() -> None:
    unlabelled = []
    for folder in ("examples", "tests/fixtures"):
        for path in sorted((PACKAGE_DIR / folder).glob("*.tsv")):
            lines = path.read_text(encoding="utf-8").splitlines()
            if len(lines) > 1 and "SYNTHETIC" not in path.name:
                unlabelled.append(relative(path))
    assert unlabelled == []


def test_every_row_of_the_example_register_says_it_is_synthetic(example_path: Path) -> None:
    rows = [line.split("\t") for line in example_path.read_text(encoding="utf-8").splitlines()[1:]]
    assert len(rows) == 10
    assert all("SYNTHETIC" in row[1] for row in rows)


def test_urls_in_tests_examples_and_the_readme_use_example_hosts_only() -> None:
    allowed = ("example.org", "example.net", "example.com")
    outside = []
    for path in package_files({".py", ".md", ".tsv", ".txt"}):
        name = relative(path)
        if name.startswith(("seed/", "genoarch_resources/")):
            continue
        for host in re.findall(r"https?://([A-Za-z0-9.\-]+)", path.read_text(encoding="utf-8")):
            if not host.endswith(allowed):
                outside.append((name, host))
    assert outside == []


# Python 3.10 compatibility


@pytest.mark.parametrize("path", python_files(), ids=relative)
def test_every_python_file_parses_with_the_python_3_10_grammar(path: Path) -> None:
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))


NAMES_NEWER_THAN_3_10 = {
    "Str" + "Enum",
    "Se" + "lf",
    "LiteralStr" + "ing",
    "Ne" + "ver",
    "assert_" + "never",
    "reveal_" + "type",
    "assert_" + "type",
    "NotRe" + "quired",
    "Un" + "pack",
    "TypeVar" + "Tuple",
    "dataclass_" + "transform",
    "file_" + "digest",
    "Exception" + "Group",
    "BaseException" + "Group",
    "Task" + "Group",
    "bat" + "ched",
    "toml" + "lib",
}


def names_used(tree: ast.AST) -> Set[str]:
    """Names, attributes and imported names that appear in code (not in strings or comments)."""
    found: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, ast.alias):
            found.update(node.name.split("."))
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.update(node.module.split("."))
    return found


@pytest.mark.parametrize("path", python_files(), ids=relative)
def test_no_python_file_uses_a_name_that_python_3_10_lacks(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert sorted(names_used(tree) & NAMES_NEWER_THAN_3_10) == []
    utc_import = any(isinstance(n, ast.ImportFrom) and n.module == "datetime" and any(a.name == "UTC" for a in n.names) for n in ast.walk(tree))
    utc_attribute = any(isinstance(n, ast.Attribute) and n.attr == "UTC" for n in ast.walk(tree))
    assert not utc_import and not utc_attribute


# code quality


def test_no_marker_for_unfinished_work_is_left_in_any_file() -> None:
    marker = re.compile(r"\b(?:TO" + "DO|FIX" + "ME|HA" + "CK|X" + "XX)\b")
    assert [relative(p) for p in package_files({".py", ".md", ".toml"}) if marker.search(p.read_text(encoding="utf-8"))] == []


@pytest.mark.parametrize("path", sorted(LIBRARY.glob("*.py")), ids=lambda p: p.name)
def test_library_modules_have_a_docstring_and_never_print(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert ast.get_docstring(tree), f"{path.name} needs a module docstring"
    prints = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print"]
    assert prints == []


def public_members() -> Iterator[Tuple[str, Any]]:
    for name in genoarch_resources.__all__:
        yield name, getattr(genoarch_resources, name)


def public_callables() -> List[Tuple[str, Callable[..., Any]]]:
    """Every exported function and every public method defined in an exported plain class (pydantic models, enums and exceptions are left out)."""
    found: List[Tuple[str, Callable[..., Any]]] = []
    for name, obj in public_members():
        if inspect.isfunction(obj):
            found.append((name, obj))
        elif inspect.isclass(obj) and not issubclass(obj, (Exception, enum.Enum, BaseModel)):
            for attr, value in vars(obj).items():
                if attr.startswith("_") and attr != "__call__":
                    continue
                func = value.fget if isinstance(value, property) else getattr(value, "__func__", value)
                if inspect.isfunction(func):
                    found.append((f"{name}.{attr}", func))
    return found


def test_the_package_exports_what_it_lists() -> None:
    assert len(set(genoarch_resources.__all__)) == len(genoarch_resources.__all__)
    assert [name for name in genoarch_resources.__all__ if not hasattr(genoarch_resources, name)] == []


def test_every_exported_class_and_function_has_a_docstring() -> None:
    missing = [name for name, obj in public_members() if (inspect.isclass(obj) or inspect.isfunction(obj)) and not inspect.getdoc(obj)]
    assert missing == []


def test_every_public_method_has_a_docstring() -> None:
    missing = [name for name, func in public_callables() if not inspect.getdoc(func) and not name.endswith(".__call__")]
    assert missing == []


def test_every_public_function_and_method_is_fully_annotated() -> None:
    gaps = []
    callables = public_callables()
    assert len(callables) >= 40, "the list of public callables looks too short to mean anything"
    for name, func in callables:
        signature = inspect.signature(func)
        for parameter in signature.parameters.values():
            if parameter.name in ("self", "cls"):
                continue
            if parameter.annotation is inspect.Parameter.empty:
                gaps.append(f"{name}({parameter.name})")
        if signature.return_annotation is inspect.Signature.empty:
            gaps.append(f"{name} -> ?")
    assert gaps == []


def test_the_version_matches_the_package_metadata() -> None:
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(rf'^version = "{re.escape(genoarch_resources.__version__)}"$', text, re.MULTILINE)
    assert re.search(r'^name = "genoarch-resources"$', text, re.MULTILINE)


def test_the_only_runtime_dependencies_are_pydantic_and_httpx() -> None:
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^dependencies = \[(.*?)\]", text, re.MULTILINE | re.DOTALL)
    assert block is not None
    names = sorted(re.match(r"[A-Za-z0-9_.\-]+", item).group(0) for item in re.findall(r'"([^"]+)"', block.group(1)))  # type: ignore[union-attr]
    assert names == ["httpx", "pydantic"]


def test_the_data_files_are_declared_as_package_data() -> None:
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert '"genoarch_resources.data" = ["*.tsv"]' in text
    assert sorted(p.name for p in (LIBRARY / "data").glob("*.tsv")) == ["l02_overrides.tsv", "licence_rules.tsv"]


# the README


README = PACKAGE_DIR / "README.md"
FENCE = re.compile(r"^```(\w*)\n(.*?)\n```$", re.MULTILINE | re.DOTALL)


def readme_blocks() -> List[Tuple[str, str]]:
    return [(match.group(1), match.group(2)) for match in FENCE.finditer(README.read_text(encoding="utf-8"))]


def test_the_readme_has_the_sections_the_brief_asks_for() -> None:
    text = README.read_text(encoding="utf-8")
    for heading in ("## Safety rules built in", "## A first run", "## What this does not do", "## Tests", "## Public API", "## Licence conflicts"):
        assert heading in text
    assert "Research use only" in text and "not legal advice" in text


def test_the_readme_names_every_exported_symbol() -> None:
    text = README.read_text(encoding="utf-8")
    assert [name for name in genoarch_resources.__all__ if not re.search(rf"\b{re.escape(name)}\b", text)] == []


def test_the_readme_python_examples_run_and_print_what_the_readme_shows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(PACKAGE_DIR)
    blocks = readme_blocks()
    namespace: Dict[str, Any] = {"__name__": "__readme__"}
    ran = 0
    for index, (language, code) in enumerate(blocks):
        if language != "python":
            continue
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            exec(compile(code, "README.md", "exec"), namespace)  # noqa: S102 - the README's own example
        ran += 1
        assert index + 1 < len(blocks) and blocks[index + 1][0] == "output", "each python example is followed by its output"
        assert out.getvalue().rstrip("\n") == blocks[index + 1][1]
    assert ran >= 3


def test_the_readme_console_examples_print_what_the_readme_shows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(PACKAGE_DIR)
    checked = 0
    for language, text in readme_blocks():
        if language != "console":
            continue
        first, _, shown = text.partition("\n")
        assert first.startswith("$ "), first
        command = shlex.split(first[2:])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            if command[:3] == ["python", "-m", "genoarch_resources"]:
                main(command[3:])
            elif command == ["python", "examples/offline_demo.py"]:
                runpy.run_path(command[1], run_name="__main__")
            else:
                pytest.fail(f"the README shows a command that this test does not know how to run: {first}")
        assert out.getvalue().rstrip("\n") == shown
        checked += 1
    assert checked >= 5
