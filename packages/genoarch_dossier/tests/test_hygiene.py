import ast
import importlib
import inspect
import os
import pkgutil
import re
import socket
from pathlib import Path

import genoarch_dossier
import pytest

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".hypothesis", ".ruff_cache"}
TEXT_SUFFIXES = {".py", ".json", ".md", ".html", ".toml", ".txt"}
FILES = sorted(p for p in PACKAGE_ROOT.rglob("*") if p.is_file() and not SKIP_DIRS & set(p.parts) and p.suffix in TEXT_SUFFIXES)
MODULE_FILES = sorted((PACKAGE_ROOT / "genoarch_dossier").glob("*.py"))
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
SECRETS = [
    re.compile(p)
    for p in (
        r"ghp_[A-Za-z0-9]{20,}",
        r"github_pat_[A-Za-z0-9_]{20,}",
        r"sk-[A-Za-z0-9]{20,}",
        r"AKIA[0-9A-Z]{16}",
        r"xox[baprs]-[A-Za-z0-9-]{10,}",
        r"hf_[A-Za-z0-9]{30,}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"(?i)bearer\s+[A-Za-z0-9._-]{20,}",
        r"(?i)https?_proxy\s*=",
        r"(?i)(?:password|passwd|api[_-]?key|secret)\s*[:=]\s*['\"][^'\"]{6,}",
    )
]
EMOJI_RANGES = ((0x1F300, 0x1FAFF), (0x2600, 0x27BF), (0x1F000, 0x1F2FF))


def has_emoji(text: str) -> bool:
    """True when `text` holds a character from the pictograph blocks (compared by code point, not by a pattern)."""
    return any(low <= ord(char) <= high for char in text for low, high in EMOJI_RANGES)
NETWORK_MODULES = {
    "socket",
    "urllib",
    "http",
    "requests",
    "httpx",
    "ftplib",
    "smtplib",
    "ssl",
    "telnetlib",
    "xmlrpc",
    "aiohttp",
    "asyncio",
    "subprocess",
    "webbrowser",
}
CLOCK_AND_RANDOM = (
    "datetime.now",
    "utcnow",
    "time.time",
    "time.sleep",
    "import random",
    "import uuid",
    "import secrets",
    "os.urandom",
    "date.today",
    "perf_counter",
)


def test_the_scan_covers_every_kind_of_file_in_the_package():
    suffixes = {p.suffix for p in FILES}
    assert {".py", ".json", ".md", ".html", ".toml"} <= suffixes and len(FILES) > 40


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(PACKAGE_ROOT)))
def test_no_file_holds_an_email_address_a_credential_or_an_emoji(path):
    text = path.read_text(encoding="utf-8")
    assert not EMAIL.search(text), "email-shaped text"
    assert not any(pattern.search(text) for pattern in SECRETS), "credential-shaped text"
    assert not has_emoji(text), "emoji"
    assert ("TO" + "DO") not in text and ("FIX" + "ME") not in text


@pytest.mark.parametrize(
    "path", [p for p in FILES if "tests" not in p.parts or p.suffix == ".json" or "golden" in p.parts], ids=lambda p: str(p.relative_to(PACKAGE_ROOT))
)
def test_no_shipped_file_names_a_url_or_a_proxy_host(path):
    text = path.read_text(encoding="utf-8")
    assert "http://" not in text and "https://" not in text and "proxy" not in text.lower()


@pytest.mark.parametrize("path", sorted(PACKAGE_ROOT.rglob("*.py")), ids=lambda p: str(p.relative_to(PACKAGE_ROOT)))
def test_every_python_file_is_valid_python_3_10_syntax(path):
    if SKIP_DIRS & set(path.parts):
        pytest.skip("cache")
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))


@pytest.mark.parametrize("path", MODULE_FILES, ids=lambda p: p.name)
def test_the_package_imports_no_network_module_and_reads_no_clock_or_random_source(path):
    text = path.read_text(encoding="utf-8")
    imported = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
    assert not imported & NETWORK_MODULES, imported & NETWORK_MODULES
    assert not any(token in text for token in CLOCK_AND_RANDOM)


def test_the_package_has_no_runtime_dependency():
    stdlib = set(__import__("sys").stdlib_module_names)
    for path in MODULE_FILES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                assert node.module.split(".")[0] in stdlib, (path.name, node.module)
            elif isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] in stdlib for alias in node.names), path.name
    assert "dependencies = []" in (PACKAGE_ROOT / "pyproject.toml").read_text(encoding="utf-8")


@pytest.mark.skipif(os.environ.get("GENOARCH_ALLOW_NETWORK") == "1", reason="the network is allowed by the environment")
def test_every_test_runs_with_outgoing_connections_refused():
    with pytest.raises(OSError, match="refuse network access"):
        socket.create_connection(("example.invalid", 80), timeout=1)
    with pytest.raises(OSError, match="refuse network access"):
        socket.socket().connect(("127.0.0.1", 9))
    with pytest.raises(OSError, match="refuse network access"):
        socket.getaddrinfo("example.invalid", 80)


def test_the_pipeline_runs_with_the_network_refused():
    from genoarch_dossier import build, load_json, render

    data = load_json((PACKAGE_ROOT / "examples" / "full_reported.input.json").read_text(encoding="utf-8"))
    for fmt in genoarch_dossier.FORMATS:
        assert render(build(data), fmt)


def test_the_switch_that_lifts_the_network_refusal_is_named_in_the_conftest_and_the_readme():
    assert "GENOARCH_ALLOW_NETWORK" in (PACKAGE_ROOT / "conftest.py").read_text(encoding="utf-8")
    assert "GENOARCH_ALLOW_NETWORK" in (PACKAGE_ROOT / "README.md").read_text(encoding="utf-8")


def _public_members():
    for info in pkgutil.iter_modules(genoarch_dossier.__path__):
        if info.name == "__main__":
            continue
        module = importlib.import_module(f"genoarch_dossier.{info.name}")
        for name, member in vars(module).items():
            if name.startswith("_") or getattr(member, "__module__", None) != module.__name__:
                continue
            if inspect.isfunction(member) or inspect.isclass(member):
                yield f"{info.name}.{name}", member


def test_every_public_function_and_class_has_a_docstring_and_every_public_function_has_type_hints():
    checked = 0
    for label, member in _public_members():
        assert member.__doc__ and member.__doc__.strip(), f"{label} has no docstring"
        if inspect.isfunction(member):
            signature = inspect.signature(member)
            for name, parameter in signature.parameters.items():
                assert parameter.annotation is not inspect.Parameter.empty, f"{label}: parameter {name} has no type hint"
            assert signature.return_annotation is not inspect.Signature.empty, f"{label} has no return type hint"
        checked += 1
    assert checked >= 60


def test_the_public_names_are_exported_and_documented():
    for name in genoarch_dossier.__all__:
        assert hasattr(genoarch_dossier, name)
    assert genoarch_dossier.__version__ == "0.1.0"
    assert (genoarch_dossier.__doc__ or "").startswith("Genoarch research findings dossier generator")


def test_the_pyproject_names_the_package_and_ships_the_data_file():
    text = (PACKAGE_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-dossier"' in text and 'version = "0.1.0"' in text and "data/*.json" in text
