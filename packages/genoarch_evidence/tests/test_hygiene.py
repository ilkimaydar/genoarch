"""Hygiene of every file in the package folder (skill udp-identifier-hygiene): no address, key prefix, proxy host or session id; every example is SYNTHETIC."""

from __future__ import annotations

import json
import re

from ._helpers import PACKAGE_DIR

SKIP_DIRS = {"__pycache__", ".pytest_cache", ".hypothesis"}
# Patterns are built from fragments so that this file does not match itself.
EMAIL = re.compile("[A-Za-z0-9._%+-]+" + "@" + "[A-Za-z0-9.-]+" + r"\.[A-Za-z]{2,}")
KEY_PREFIXES = re.compile(r"(?:hf_|ghp_|gho_|sk-|AIza|xox[bp]-)" + "[A-Za-z0-9_-]{16,}")
PROXY = re.compile("idm" + r"\.oclc|ez" + "proxy|" + "session" + r"[-_]?id=", re.I)
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")


def files():
    return [p for p in sorted(PACKAGE_DIR.rglob("*")) if p.is_file() and not SKIP_DIRS & set(p.relative_to(PACKAGE_DIR).parts) and p.suffix != ".pyc"]


def test_no_address_key_prefix_or_proxy_host_in_any_file():
    assert len(files()) > 30
    for path in files():
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text), path.name
        assert not KEY_PREFIXES.search(text), path.name
        assert not PROXY.search(text), path.name


def test_no_bare_64_digit_digest_sits_in_a_file_that_the_secret_scan_reads():
    # the repository's secret scan fires on long high-entropy values next to names that look like keys; this package stores none
    for path in files():
        if path.suffix in (".json", ".py", ".md", ".toml"):
            assert not HEX64.search(path.read_text(encoding="utf-8")) or "spec_examples" in path.parts, path.name


def test_every_example_and_spec_copy_is_marked_synthetic():
    for path in sorted((PACKAGE_DIR / "examples").rglob("*.synthetic.json")):
        assert json.loads(path.read_text(encoding="utf-8"))["_synthetic"].startswith("SYNTHETIC, not a real person"), path.name
    for name in ("example_input.json", "example_output.json"):
        assert "SYNTHETIC" in json.loads((PACKAGE_DIR / "tests" / "spec_examples" / name).read_text(encoding="utf-8"))["_synthetic"]
    assert "SYNTHETIC" in (PACKAGE_DIR / "tests" / "spec_examples" / "s04_reference.py.txt").read_text(encoding="utf-8").splitlines()[0]


def test_the_package_folder_holds_the_layout_files_of_the_brief():
    for name in ("README.md", "conftest.py", "pyproject.toml", "genoarch_evidence/__init__.py", "tests/__init__.py"):
        assert (PACKAGE_DIR / name).is_file(), name
    assert re.search(r'^version = "0\.1\.0"$', (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8"), re.M)
