"""Repository hygiene for this package (udp-identifier-hygiene, udp-repo-release-hygiene): no address, credential-like string, proxy host or live
URL in any file;
no field named like a secret; every example SYNTHETIC; pyproject lists dependencies only."""

import re

from .helpers import PACKAGE_DIR

SKIP_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".hypothesis"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
# credential prefixes are written in two pieces so that this file does not contain one
PREFIXES = [
    a + b
    for a, b in (
        ("gh", "p_"),
        ("github", "_pat_"),
        ("sk", "-ant"),
        ("sk", "-proj"),
        ("xox", "b-"),
        ("AK", "IA"),
        ("AI", "za"),
        ("ey", "J"),
        ("-----BEGIN ", "PRIVATE"),
    )
]
SECRET_NAMED = re.compile(r"""["']?[A-Za-z0-9]+_(?:secret|token|password|passwd|apikey)["']?\s*[:=]""", re.I)
URL = re.compile(r"https?://[^\s\"')>]+")
ALLOWED_URL_HOSTS = ("example.invalid", "host.invalid")


def text_files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and not any(part in SKIP_DIRS for part in path.parts) and path.suffix in {".py", ".json", ".md", ".toml", ".txt", ".tsv", ".cfg"}:
            yield path


def test_there_are_files_to_scan():
    assert len(list(text_files())) > 30


def test_no_file_holds_an_address_or_a_credential_like_string():
    for path in text_files():
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text), path.name
        for prefix in PREFIXES:
            assert prefix not in text, (path.name, prefix[:3])


def test_no_field_is_named_like_a_secret():
    for path in text_files():
        assert not SECRET_NAMED.search(path.read_text(encoding="utf-8")), path.name


def test_no_file_names_a_live_url_except_the_invalid_host():
    for path in text_files():
        for match in URL.finditer(path.read_text(encoding="utf-8")):
            assert any(host in match.group(0) for host in ALLOWED_URL_HOSTS), (path.name, match.group(0)[:40])


def test_no_file_holds_a_proxy_host_or_a_session_marker():
    markers = ["ccr" + "-", "agent-" + "proxy", "HTTPS_" + "PROXY", "session_" + "id", "/root/." + "ccr"]
    for path in text_files():
        text = path.read_text(encoding="utf-8")
        for marker in markers:
            assert marker not in text, (path.name, marker[:4])


def test_pyproject_lists_dependencies_only_and_no_dev_tool_pins():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'dependencies = ["pydantic' in text
    for banned in ("[tool.ruff", "[tool.black", "[tool.mypy", "[tool.pytest"):
        assert banned not in text
