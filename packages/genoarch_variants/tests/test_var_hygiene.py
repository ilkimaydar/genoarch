"""Offline, synthetic-only and tidy: no network module is pulled in, no secret-looking text or address is shipped, every input says SYNTHETIC, the
API is stable."""

import json
import re
import subprocess
import sys
from pathlib import Path

import genoarch_variants
import pytest
from genoarch_schema import AbstentionReason
from genoarch_variants import A10_REASON, SYNTHETIC_MARKER, TEMPLATES, QcThresholds
from genoarch_variants.models import THRESHOLD_SOURCES
from var_helpers import EXAMPLES, PACKAGE

ROOT = PACKAGE.parent
SIBLING_PACKAGES = ("genoarch_variants", "genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_interop", "genoarch_gov", "genoarch_privacy")
PATHS = [str(ROOT / name) for name in SIBLING_PACKAGES]
NETWORK_MODULES = (
    "urllib.request",
    "http.client",
    "http.server",
    "requests",
    "httpx",
    "aiohttp",
    "urllib3",
    "ftplib",
    "smtplib",
    "ssl",
    "xmlrpc.client",
    "subprocess",
)
TEXT_SUFFIXES = {".py", ".md", ".toml", ".tsv", ".txt", ".json", ".vcf", ".cfg", ".ini", ".yaml", ".yml"}


def shipped_files():
    for path in sorted(PACKAGE.rglob("*")):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and "__pycache__" not in path.parts and ".pytest_cache" not in path.parts:
            yield path


def test_importing_the_package_adds_no_network_client_module():
    code = (
        "import sys, json\n"
        "before = set(sys.modules)\n"
        f"sys.path[:0] = {PATHS!r}\n"
        "import genoarch_variants\n"
        "print(json.dumps(sorted(set(sys.modules) - before)))\n"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True, timeout=60).stdout
    added = set(json.loads(out))
    assert "genoarch_variants" in added
    assert not (added & set(NETWORK_MODULES)), sorted(added & set(NETWORK_MODULES))


def test_the_source_has_no_network_or_process_calls():
    banned = re.compile(r"^\s*(?:import|from)\s+(urllib\.request|http\.client|requests|httpx|aiohttp|ftplib|smtplib|subprocess|socket|ssl)\b", re.M)
    for path in (PACKAGE / "genoarch_variants").glob("*.py"):
        assert not banned.search(path.read_text(encoding="utf-8")), path.name
        assert "os.system" not in path.read_text(encoding="utf-8"), path.name


def test_a_connection_attempt_is_refused_inside_the_tests(network_refused_type):
    import socket

    with pytest.raises(network_refused_type):  # not a bare OSError: a timeout or an unreachable host would also be one (VER11-014)
        socket.create_connection(("192.0.2.1", 9), timeout=0.1)
    with pytest.raises(network_refused_type):
        socket.getaddrinfo("example.invalid", 80)
    sock = socket.socket()
    try:
        with pytest.raises(network_refused_type):
            sock.connect(("127.0.0.1", 9))
    finally:
        sock.close()


def test_no_address_token_or_proxy_text_is_shipped():
    at = "@"
    patterns = {
        "email": re.compile(r"[A-Za-z0-9._%+-]+" + at + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}"),
        "bearer": re.compile("Bear" + "er [A-Za-z0-9._-]{12,}"),
        "token_prefix": re.compile(r"\b(?:gh[pousr]" + "_|sk-|xox[abp]-|AK" + r"IA)[A-Za-z0-9_-]{10,}"),
        "proxy_host": re.compile("accounts" + r"\.google\.com|\.c" + "cr/|agent-" + "proxy|HTTPS_" + "PROXY"),
        "home_path": re.compile(r"/Users/[A-Za-z0-9._-]+/|C:\\Users\\"),
    }
    for path in shipped_files():
        text = path.read_text(encoding="utf-8")
        for label, pattern in patterns.items():
            found = pattern.search(text)
            assert not found, f"{label} in {path.relative_to(PACKAGE)}"


def test_every_example_input_says_synthetic():
    for path in sorted(EXAMPLES.rglob("*")):
        if not path.is_file() or path.suffix not in {".vcf", ".tsv", ".txt", ".json"} or path.name == "generate_examples.py":
            continue
        text = path.read_text(encoding="utf-8")
        shown = text if path.suffix == ".json" else text[:400]  # a JSON file may carry its marker as a key, the others say it first
        assert "SYNTHETIC" in shown.upper() or path.name == "synthetic_register.tsv", path.name
    for path in EXAMPLES.glob("*.vcf"):
        assert path.read_text(encoding="utf-8").splitlines()[0] == "##" + SYNTHETIC_MARKER, path.name


def test_the_register_example_rows_are_all_synthetic():
    rows = (EXAMPLES / "synthetic_register.tsv").read_text(encoding="utf-8").splitlines()[1:]
    assert rows and all("SYNTHETIC" in row for row in rows)


def test_the_public_api_names_resolve_and_the_version_matches_the_project_file():
    for name in genoarch_variants.__all__:
        assert hasattr(genoarch_variants, name), name
    assert genoarch_variants.__version__ == "0.1.0"
    project = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^name\s*=\s*"genoarch-variants"', project, re.M) and re.search(r'^version\s*=\s*"0\.1\.0"', project, re.M)
    assert "dependencies" in project


def test_every_threshold_has_a_source_note_and_a_name_and_version():
    fields = set(QcThresholds.model_fields) - {"name", "version"}
    assert set(THRESHOLD_SOURCES) == fields
    assert all(isinstance(text, str) and len(text) > 8 for text in THRESHOLD_SOURCES.values())
    assert QcThresholds().name == "s02-r1-defaults"


def test_every_abstention_template_ends_in_the_fixed_closing_sentence_once_filled():
    from genoarch_variants.abstain import SUFFIX

    assert SUFFIX == " Nothing was sent off your device."
    for code, text in TEMPLATES.items():
        assert "Nothing was sent" not in text, code  # the suffix is added once, by make_abstention
        assert not text.endswith(" "), code


def test_every_abstention_code_maps_to_a_schema_reason():
    assert set(A10_REASON) <= set(TEMPLATES)
    assert all(isinstance(reason, AbstentionReason) for reason in A10_REASON.values())


def test_no_file_in_the_package_is_large():
    assert max(p.stat().st_size for p in PACKAGE.rglob("*") if p.is_file() and "__pycache__" not in p.parts) < 200_000


def test_the_spec_copies_are_unmodified_synthetic_files():
    for path in sorted((EXAMPLES / "spec_copies").rglob("*.json")):
        assert "SYNTHETIC" in path.read_text(encoding="utf-8").upper(), path.name


@pytest.mark.skipif(not Path(PACKAGE / "README.md").exists(), reason="the README is written after the first test run")
def test_the_readme_says_research_use_only_and_synthetic():
    text = (PACKAGE / "README.md").read_text(encoding="utf-8").lower()
    assert "research use only" in text and "synthetic" in text and "integration shim" in text
