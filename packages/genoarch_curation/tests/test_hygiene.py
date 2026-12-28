"""Hygiene of everything the package ships: synthetic markers, no personal identifier, no secret-shaped field, no forbidden clinical wording, no emoji, and the
public interface table of the README (SB4-19 G1 to G3, repository hygiene skills)."""

from __future__ import annotations

import json
import math
import re

import genoarch_curation
import pytest

from .helpers import EXAMPLES, FIXTURES, PACKAGE_DIR, REGISTER_SEED

SHIPPED = sorted(p for p in PACKAGE_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md", ".json", ".txt", ".toml"))
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
URL_WITH_USER = re.compile(r"https?://[^/\s]*@")
SECRET_SHAPES = (
    r"\bhf_[A-Za-z0-9]{20,}",
    r"\bghp_[A-Za-z0-9]{20,}",
    r"\bsk-[A-Za-z0-9]{20,}",
    r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"\beyJ[A-Za-z0-9_-]{20,}\.",
)
WORD_LISTS = ("test_hygiene.py", "test_vocab_lint_shims.py", "test_docs_example.py")  # test files that name the forbidden words in order to test for them
FORBIDDEN_WORDS = ("diagnosis", "diagnostic", "pathogenic call for care", "patient-ready", "treatment recommendation")
# built from pieces, so that an identifier scan of the package does not match its own test (review VER12-020); the scan below covers this file too
MACHINE_PATHS = ("/ro" + "ot/", "/home" + "/claude")
RELAY_HOST_WORD = "pro" + "xy"
EMOJI = re.compile("[\U0001f300-\U0001faff\u2600-\u27bf\u2b50\u2705\u274c]")
# the field-name rule of the repository's secret scan: no field whose name holds one of these words may carry a long value
SECRET_NAME = re.compile(r"(api|key|secret|token|password|passwd|auth|credential|access)", re.IGNORECASE)


def test_the_package_ships_the_files_the_task_asks_for():
    names = {p.relative_to(PACKAGE_DIR).as_posix() for p in SHIPPED}
    for required in (
        "README.md",
        "pyproject.toml",
        "conftest.py",
        "genoarch_curation/__init__.py",
        "examples/case_syn0420.synthetic.json",
        "examples/case_syn0420.golden.txt",
    ):
        assert required in names, required
    assert not [n for n in names if n.endswith((".env", ".pem", ".key", ".pkl"))]


@pytest.mark.parametrize("path", SHIPPED, ids=[p.relative_to(PACKAGE_DIR).as_posix() for p in SHIPPED])
def test_no_shipped_file_holds_an_address_a_secret_shape_forbidden_wording_or_an_emoji(path):
    text = path.read_text(encoding="utf-8")
    assert not EMAIL.search(text), "an address-shaped string"
    assert not URL_WITH_USER.search(text), "a URL with a user part"
    for shape in SECRET_SHAPES:
        assert not re.search(shape, text), shape
    low = text.lower()
    if path.name not in WORD_LISTS:
        assert not any(w in low for w in FORBIDDEN_WORDS), [w for w in FORBIDDEN_WORDS if w in low]
    assert not EMOJI.search(text)
    assert not any(word in text for word in MACHINE_PATHS) and RELAY_HOST_WORD not in low, "a machine path or a relay-host word"


def test_every_json_example_and_fixture_is_marked_synthetic():
    docs = sorted(FIXTURES.glob("*.json")) + sorted(EXAMPLES.glob("*.json"))
    assert len(docs) >= 5
    for path in docs:
        data = json.loads(path.read_text(encoding="utf-8"))
        marker = data.get("_header") or data.get("_note") or ""
        assert "SYNTHETIC" in marker, path.name
    assert json.loads((EXAMPLES / "case_syn0420.synthetic.json").read_text(encoding="utf-8"))["_header"] == "SYNTHETIC, not a real person"
    assert next(iter(json.loads((EXAMPLES / "case_syn0420.synthetic.json").read_text(encoding="utf-8")))) == "_header"


def test_the_golden_output_starts_with_the_synthetic_header_and_the_notice():
    first, second = (EXAMPLES / "case_syn0420.golden.txt").read_text(encoding="utf-8").splitlines()[:2]
    assert first.startswith("SYNTHETIC, not a real person") and second == genoarch_curation.RUO_NOTICE


def _walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield path + "/" + k, k, v
            yield from _walk(v, path + "/" + k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{path}[{i}]")


def _entropy(text: str) -> float:
    return -sum(text.count(c) / len(text) * math.log2(text.count(c) / len(text)) for c in set(text))


def test_no_json_field_name_looks_like_a_credential_field_that_carries_a_long_high_entropy_value():
    """The scanner's own rule: a name holding one of the words, a value of 10 characters or more, entropy above 3.5 bits. The copied reference fixture keeps its
    field `citation_key`; its values (such as SYN-CASE-1) are far below the entropy line, and the package itself uses `citation_ref`."""
    checked = 0
    for path in sorted(FIXTURES.glob("*.json")) + sorted(EXAMPLES.glob("*.json")):
        for where, name, value in _walk(json.loads(path.read_text(encoding="utf-8"))):
            if SECRET_NAME.search(name):
                checked += 1
                assert not (isinstance(value, str) and len(value) >= 10 and _entropy(value) > 3.5), (path.name, where)
    assert checked >= 1
    assert "citation_key" not in (PACKAGE_DIR / "genoarch_curation" / "workspace.py").read_text(encoding="utf-8")


def test_the_seed_register_the_tests_read_is_the_one_in_the_repository():
    assert REGISTER_SEED.exists() and REGISTER_SEED.parent.name == "seed"
