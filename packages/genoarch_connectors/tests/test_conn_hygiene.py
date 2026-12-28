"""Identifier hygiene and structure: no email, token, proxy address or session id in any package file; no network code outside the transports.

The scan patterns are built from fragments, so this file does not match its own patterns. A finding is reported by file and class, never by value.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest
from conn_helpers import FIXTURES_DIR, PACKAGE_DIR, all_fixture_files
from genoarch_connectors import ADAPTERS, PREPARERS
from genoarch_connectors.fixtures_io import SAFE_RESPONSE_HEADERS
from genoarch_connectors.hosts import NCBI_TOOL, USER_AGENT
from genoarch_connectors.wire import ALLOWED_REQUEST_HEADERS, build_url

AT = "@"
EMAIL = re.compile(r"[\w.+-]+" + AT + r"[\w-]+(?:\.[\w-]+)+")
MAILTO = re.compile("mail" + "to:", re.I)
KEY_PREFIXES = ("sk" + "-", "gh" + "p_", "gh" + "o_", "gith" + "ub_pat_", "AK" + "IA", "AI" + "za", "xo" + "xb-", "hf" + "_", "ya" + "29.")
TOKEN = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(p) for p in KEY_PREFIXES) + r")[A-Za-z0-9_.-]{16,}")
BEARER = re.compile("bear" + r"er\s+[A-Za-z0-9._-]{16,}", re.I)
PROXY = re.compile(r"(?:ez" + r"proxy|lib" + r"proxy|\.proxy\.|idm\.oclc|127\.0\.0\.1:[0-9]{4,5}|localhost:[0-9]{4,5})", re.I)
SESSION = re.compile(r"(?:JSESSION" + r"ID|ncbi_" + r"sid|Set-" + r"Cookie|WebEnv=|api[_-]?key=[A-Za-z0-9]{6,}|[?&]key=[A-Za-z0-9]{6,})", re.I)
PRIVATE_IP = re.compile(r"\b(?:10\.[0-9]{1,3}|192\.168|172\.(?:1[6-9]|2[0-9]|3[01]))\.[0-9]{1,3}\.[0-9]{1,3}\b")

SCANNED_SUFFIXES = {".py", ".json", ".md", ".toml", ".txt"}
SKIPPED_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".hypothesis"}


def package_files() -> list[Path]:
    return sorted(p for p in PACKAGE_DIR.rglob("*") if p.is_file() and p.suffix in SCANNED_SUFFIXES and not SKIPPED_DIRS & set(p.parts))


FILES = package_files()
CLASSES = {
    "email address": EMAIL,
    "mailto link": MAILTO,
    "key or token": TOKEN,
    "bearer credential": BEARER,
    "proxy address": PROXY,
    "session or key parameter": SESSION,
    "private address": PRIVATE_IP,
}


SENTINEL_CLASS = "session or key parameter"
"""The tests use obviously fake sentinel strings (a made-up key value, a cookie header name) to prove that secrets and cookies are dropped.

So this class is not applied to test files.
"""


def findings(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    in_tests = "tests" in path.relative_to(PACKAGE_DIR).parts[:1]
    return [name for name, pattern in CLASSES.items() if pattern.search(text) and not (in_tests and name == SENTINEL_CLASS)]


def test_the_scan_covers_the_sources_the_tests_the_fixtures_the_manifest_and_the_golden_files() -> None:
    names = {p.name for p in FILES}
    assert {"transports.py", "manifest.json", "pyproject.toml", "conftest.py", "refresh_fixtures.py"} <= names
    assert len(FILES) >= 60


@pytest.mark.parametrize("path", FILES, ids=[str(p.relative_to(PACKAGE_DIR)) for p in FILES])
def test_no_package_file_holds_an_email_token_proxy_address_or_session_id(path: Path) -> None:
    assert findings(path) == []


def test_the_scanner_itself_detects_each_class_it_claims_to_detect() -> None:
    samples = {
        "email address": "someone" + AT + "example.org",
        "mailto link": "mail" + "to:x",
        "key or token": "gh" + "p_" + "a" * 20,
        "bearer credential": "Bear" + "er " + "a" * 20,
        "proxy address": "http://127.0.0.1:" + "39343",
        "session or key parameter": "api_key=" + "abcdef123",
        "private address": "10." + "1.2.3",
    }
    assert set(samples) == set(CLASSES)
    for name, text in samples.items():
        assert [n for n, pattern in CLASSES.items() if pattern.search(text)] == [name], name


def test_the_user_agent_is_generic_and_the_ncbi_tool_name_is_the_registers() -> None:
    assert USER_AGENT == "genoarch-research/0.1" and AT not in USER_AGENT and "http" not in USER_AGENT
    assert NCBI_TOOL == "udp-research" and AT not in NCBI_TOOL


def test_adapters_may_set_only_representation_headers() -> None:
    assert ALLOWED_REQUEST_HEADERS == {"accept", "content-type"}


def test_no_fixture_stores_a_request_header_other_than_accept_and_content_type_or_a_response_header_off_the_allow_list() -> None:
    for fixture in all_fixture_files():
        assert {name for name, _ in fixture.request.headers} <= ALLOWED_REQUEST_HEADERS, fixture.fixture_id
        assert {name for name, _ in fixture.response.headers} <= set(SAFE_RESPONSE_HEADERS), fixture.fixture_id


def test_recorded_fixtures_hold_no_abstract_affiliation_or_author_identifier_text() -> None:
    forbidden = ("abstractText", "AbstractText", "authorAffiliation", "<Affiliation", "<AffiliationInfo", "<Identifier", "ORCID", "authorId", "CoiStatement")
    for fixture in (f for f in all_fixture_files() if f.kind == "RECORDED"):
        text = fixture.path.read_text(encoding="utf-8")
        assert not [word for word in forbidden if word in text], fixture.fixture_id


def test_fixtures_and_the_manifest_never_mention_an_api_key_parameter() -> None:
    for path in [*FIXTURES_DIR.rglob("*.json")]:
        assert "api_key" not in path.read_text(encoding="utf-8"), path.name


def test_every_request_an_adapter_builds_is_free_of_identifiers() -> None:
    from genoarch_connectors.refresh import build_entry_request, load_manifest

    for entry in load_manifest(FIXTURES_DIR / "manifest.json"):
        request = build_entry_request(entry)
        text = build_url(request, include_secrets=False) + (request.body or b"").decode()
        assert AT not in text and "email" not in text.lower() and "mailto" not in text.lower(), entry.fixture_id
        assert {name for name, _ in request.headers} <= ALLOWED_REQUEST_HEADERS


def test_ncbi_requests_carry_the_tool_parameter_and_no_email_parameter() -> None:
    from genoarch_connectors.refresh import build_entry_request, load_manifest

    ncbi = [build_entry_request(e) for e in load_manifest(FIXTURES_DIR / "manifest.json") if e.adapter.startswith("ncbi.")]
    assert len(ncbi) >= 7
    for request in ncbi:
        params = dict(request.params)
        assert params["tool"] == "udp-research" and "email" not in params and "api_key" not in params


# ----- no network code outside the transports -----------------------------------------------------------------------------------------


NETWORK_MODULES = {
    "socket",
    "ssl",
    "http",
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "telnetlib",
    "subprocess",
    "webbrowser",
    "asyncio",
    "xmlrpc",
    "selectors",
}
SOURCE_FILES = sorted((PACKAGE_DIR / "genoarch_connectors").rglob("*.py"))


def imports_of(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module)
    return names


def test_only_the_transports_module_imports_urllib_request_or_http_client() -> None:
    owners = {p.name for p in SOURCE_FILES if {"urllib.request", "http.client"} & imports_of(p)}
    assert owners == {"transports.py"}


def test_no_source_module_imports_a_socket_ssl_subprocess_or_third_party_http_library() -> None:
    for path in SOURCE_FILES:
        roots = {name.split(".")[0] for name in imports_of(path)}
        banned = (roots & NETWORK_MODULES) - ({"http"} if path.name == "transports.py" else set())
        assert not banned, f"{path.name}: {sorted(banned)}"


def test_the_transports_module_uses_only_the_standard_library_urllib_and_http_client_to_connect() -> None:
    names = imports_of(PACKAGE_DIR / "genoarch_connectors" / "transports.py")
    assert {"urllib.request", "http.client", "urllib.error"} <= names
    assert not {"socket", "ssl", "requests", "httpx", "subprocess"} & names


def test_the_package_has_no_runtime_dependencies() -> None:
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r"^dependencies = \[\]$", text, re.M) and 'name = "genoarch-connectors"' in text and 'version = "0.1.0"' in text


def test_there_is_no_eval_exec_or_dynamic_import_in_the_sources() -> None:
    for path in SOURCE_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        assert not called & {"eval", "exec", "compile", "__import__"}, path.name


def test_every_adapter_and_preparer_policy_cites_a_plan_section_or_register_row() -> None:
    policies = [cls.policy for cls in ADAPTERS.values()] + [cls.policy for cls in PREPARERS.values()]
    assert len(policies) == 14
    for policy in policies:
        assert policy.plan_sections and all(isinstance(s, str) and s for s in policy.plan_sections)
        assert policy.unverified, policy.source


def test_the_manifest_holds_no_case_data_only_public_identifiers() -> None:
    manifest = json.loads((FIXTURES_DIR / "manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["entries"]:
        for value in json.dumps(entry["params"]).split('"'):
            assert not EMAIL.search(value) and not re.search(r"\b(?:patient|proband|mrn|dob)\b", value, re.I)
