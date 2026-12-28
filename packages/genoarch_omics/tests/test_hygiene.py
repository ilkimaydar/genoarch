"""Hygiene of every file in the package: no address, token, key, proxy host or personal identifier, no forbidden clinical wording, no network URL.
The patterns are built from fragments, so this file does not trip the scanners it imitates."""

import re

from helpers import PACKAGE_DIR

AT = chr(64)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + AT + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}")
SECRET_SHAPES = [
    re.compile(p)
    for p in (
        "gh" + "[pousr]_[A-Za-z0-9]{20,}",
        "AK" + "IA[0-9A-Z]{16}",
        "-----BEGIN [A-Z ]*PRIV" + "ATE KEY-----",
        "xo" + "x[baprs]-[A-Za-z0-9-]{10,}",
        "Bear" + "er\\s+[A-Za-z0-9._-]{20,}",
        "s" + "k-[A-Za-z0-9]{20,}",
        "(?i)(api[_-]?key|sec" + "ret|tok" + "en|pass" + "word)\\s*[:=]\\s*[\"'][^\"'\\s]{10,}[\"']",
    )
]
HOSTS = re.compile(r"(?i)(proxy|session[_-]?id|jwt|cookie)\s*[:=]")
URL = re.compile(r"https?://[^\s\"')>]+")
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".hypothesis"}
WORDS = [
    "dia" + "gnos",
    "patient" + "-ready",
    "pathogen" + "ic call for care",
    "treat" + "ment recommend",
    "prescri" + "be",
]


def package_files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and not (set(path.parts) & SKIP_DIRS) and path.suffix not in (".pyc",):
            yield path


def test_no_address_token_key_or_proxy_in_any_file():
    checked = 0
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        checked += 1
        assert not EMAIL.search(text), path.name
        assert not HOSTS.search(text) or path.name == "test_hygiene.py", path.name
        for shape in SECRET_SHAPES:
            assert not shape.search(text), (path.name, shape.pattern[:12])
    assert checked > 40


def test_no_network_url_in_the_package():
    for path in package_files():
        found = [u for u in URL.findall(path.read_text(encoding="utf-8")) if "json-schema.org" not in u]
        assert found == [], (path.name, found[:2])


def test_no_clinical_wording_in_any_file():
    for path in package_files():
        low = path.read_text(encoding="utf-8").lower()
        for word in WORDS:
            assert word not in low or path.name in ("test_hygiene.py",), (path.name, word)


def test_every_python_file_states_its_research_scope_or_is_a_test_or_support_module():
    for path in sorted((PACKAGE_DIR / "genoarch_omics").glob("*.py")):
        assert path.read_text(encoding="utf-8").lstrip().startswith(('"""', "from __future__", "__version__")), path.name
    readme = PACKAGE_DIR / "README.md"
    if readme.exists():
        assert "Research use only" in readme.read_text(encoding="utf-8")


def test_lines_are_at_most_160_characters():
    for path in package_files():
        if path.suffix in (".py", ".md", ".toml"):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                assert len(line) <= 160 or path.suffix == ".md", (path.name, number)
