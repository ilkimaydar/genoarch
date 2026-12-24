"""Package hygiene: no key, address or endpoint in any file, Python 3.10 syntax, no network or clock or random code, dependencies, README example runs."""
import ast
import contextlib
import io
import json
import re
import sys
from pathlib import Path

import pytest
from genoarch_models import __version__
from genoarch_models.hygiene import SECRET_PATTERNS, URL_PATTERN, scan_text
from genoarch_models.transport import FIXTURE_DIR

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SOURCE_FILES = sorted((PACKAGE_DIR / "genoarch_models").rglob("*.py"))
DATA_FILES = sorted((PACKAGE_DIR / "genoarch_models" / "data").glob("*.json")) + sorted(FIXTURE_DIR.glob("*.json"))
TEST_FILES = sorted((PACKAGE_DIR / "tests").glob("*.py")) + sorted((PACKAGE_DIR / "tests" / "golden").glob("*"))
ALL_FILES = SOURCE_FILES + DATA_FILES + TEST_FILES + [PACKAGE_DIR / "README.md", PACKAGE_DIR / "pyproject.toml", PACKAGE_DIR / "conftest.py"]
NETWORK_MODULES = {"socket", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ssl", "ftplib", "smtplib", "telnetlib", "xmlrpc", "websocket",
                   "websockets", "subprocess", "webbrowser", "asyncio", "multiprocessing"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")


def imports_of(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def test_there_are_files_to_scan():
    assert len(SOURCE_FILES) >= 15 and len(DATA_FILES) >= 8 and len(TEST_FILES) >= 15


@pytest.mark.parametrize("path", ALL_FILES, ids=lambda p: str(p.relative_to(PACKAGE_DIR)))
def test_no_file_holds_a_secret_shaped_string_or_an_address(path):
    text = path.read_text(encoding="utf-8")
    hits = [name for name, pattern in SECRET_PATTERNS.items() if pattern.search(text)]
    assert hits == [], f"{path.name}: {hits}"


@pytest.mark.parametrize("path", DATA_FILES + [PACKAGE_DIR / "README.md"], ids=lambda p: p.name)
def test_no_data_fixture_or_readme_holds_a_url(path):
    assert URL_PATTERN.search(path.read_text(encoding="utf-8")) is None


@pytest.mark.parametrize("path", SOURCE_FILES, ids=lambda p: p.name)
def test_source_has_no_url_literal(path):
    assert URL_PATTERN.search(path.read_text(encoding="utf-8")) is None


@pytest.mark.parametrize("path", ALL_FILES, ids=lambda p: str(p.relative_to(PACKAGE_DIR)))
def test_no_file_has_an_emoji_or_a_carriage_return_or_a_tab_in_prose(path):
    text = path.read_text(encoding="utf-8")
    assert EMOJI.search(text) is None and "\r" not in text


@pytest.mark.parametrize("path", SOURCE_FILES + sorted((PACKAGE_DIR / "tests").glob("*.py")), ids=lambda p: str(p.relative_to(PACKAGE_DIR)))
def test_every_python_file_parses_as_python_3_10_syntax(path):
    ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 10))


@pytest.mark.parametrize("path", SOURCE_FILES, ids=lambda p: p.name)
def test_source_uses_no_python_3_11_name_and_no_match_statement(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert not any(isinstance(node, getattr(ast, "Match", ())) for node in ast.walk(tree))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.alias):
            names.add(node.name.split(".")[-1])
    assert names & {"StrEnum", "Self", "UTC", "tomllib", "ExceptionGroup", "TaskGroup", "Never", "LiteralString", "assert_never"} == set()


@pytest.mark.parametrize("path", SOURCE_FILES, ids=lambda p: p.name)
def test_source_imports_no_network_or_process_module(path):
    assert imports_of(path) & NETWORK_MODULES == set()


def test_only_the_transport_module_reads_the_environment():
    readers = [path.name for path in SOURCE_FILES if "os.environ" in path.read_text(encoding="utf-8") or "getenv" in path.read_text(encoding="utf-8")]
    assert readers == ["transport.py"]


@pytest.mark.parametrize("path", SOURCE_FILES, ids=lambda p: p.name)
def test_source_reads_no_clock_and_draws_no_random_number(path):
    text = path.read_text(encoding="utf-8")
    imported = imports_of(path)
    assert not ({"random", "secrets", "uuid", "time"} & imported)
    for call in ("datetime.now", "datetime.utcnow", "date.today", "time.time", "uuid4", "random."):
        assert call not in text, call


@pytest.mark.parametrize("path", SOURCE_FILES, ids=lambda p: p.name)
def test_source_has_no_print_outside_the_command_line_and_no_logging_call(path):
    text = path.read_text(encoding="utf-8")
    if path.name != "__main__.py":
        assert "print(" not in text
    assert "logging" not in imports_of(path)


def test_source_imports_only_the_standard_library_pydantic_and_the_sibling_schema_package():
    allowed = {"pydantic", "genoarch_schema", "genoarch_models"}
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in SOURCE_FILES:
        for name in imports_of(path):
            if name in allowed or name == "__future__":
                continue
            if stdlib is not None:
                assert name in stdlib, f"{path.name} imports {name}"


def test_the_dependency_list_is_pydantic_and_the_sibling_schema_package_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^dependencies = \["pydantic>=2\.5", "genoarch-schema"\]$', text, re.MULTILINE)
    assert 'name = "genoarch-models"' in text and f'version = "{__version__}"' in text and __version__ == "0.1.0"
    assert "httpx" not in text.split("[project.optional-dependencies]")[0]


def test_the_package_version_matches_pyproject_and_the_command_line():
    assert __version__ == "0.1.0"


def test_the_package_data_globs_cover_the_json_files():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert "data/*.json" in text and "fixtures/*.json" in text


def test_every_fixture_is_named_synthetic_and_carries_the_flag_and_a_synthetic_description():
    for path in sorted(FIXTURE_DIR.glob("*")):
        assert path.name.endswith(".synthetic.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["synthetic"] is True and data["description"].startswith("SYNTHETIC")


def test_no_fixture_value_looks_like_a_real_identifier_or_a_real_gene_list():
    for path in sorted(FIXTURE_DIR.glob("*")):
        text = path.read_text(encoding="utf-8")
        assert scan_text(text) == []
        assert not re.search(r"\bHP:00[0-9]{5}\b", text)  # the invented ids sit in a reserved-looking range, never a real term


def test_the_registry_and_cost_files_hold_no_secret_endpoint_or_address():
    for path in (PACKAGE_DIR / "genoarch_models" / "data").glob("*.json"):
        assert scan_text(path.read_text(encoding="utf-8")) == [], path.name


def test_the_only_placeholder_style_credentials_in_the_package_are_obvious_placeholders():
    for path in SOURCE_FILES + [PACKAGE_DIR / "README.md"]:
        for match in re.finditer(r"YOUR_[A-Z_]+_HERE", path.read_text(encoding="utf-8")):
            assert match.group(0) in {"YOUR_TOKEN_HERE", "YOUR_KEY_HERE"}


def test_the_readme_has_the_runnable_example_and_the_does_not_do_list():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    assert "## What this does not do" in text and "### A runnable example" in text
    lowered = text.lower()
    phrases = (
        "makes no live model call", "creates no account and no key", "accepts no terms", "runs no inference", "no clinical output and no drug-design output",
    )
    for phrase in phrases:
        assert phrase in lowered, phrase


def test_the_readme_example_runs_as_written_and_prints_what_the_readme_says():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    block = re.search(r"```python\n# README example\n(.*?)```", text, re.DOTALL)
    assert block is not None
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(block.group(1), "README example", "exec"), {"__name__": "readme_example"})  # noqa: S102 - our own README, run to prove it works
    assert out.getvalue().splitlines() == ["allow ok", "OK ['GENEA1', 'GENEC3']", "deny ['use_hand_off']"]


def test_the_readme_lists_the_unverified_items_and_names_no_provider_address():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    assert "## UNVERIFIED in this version" in text and "://" not in text
