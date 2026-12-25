"""Repository hygiene for the files this package ships: no personal identifiers, no credentials, no workspace paths, synthetic headers, hash field names."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Iterator

import pytest

from .helpers import EXAMPLES, GOLDEN, PACKAGE_DIR, SYNTHETIC

SKIP_PARTS = {"__pycache__", ".hypothesis", ".pytest_cache"}
TEXT_SUFFIXES = {".py", ".json", ".md", ".txt", ".toml", ".tsv", ".ipynb"}


def _docs_dir() -> Path:
    return PACKAGE_DIR.parent.parent / "docs" / "impl" / "IMP57"


def shipped_files(*, with_tests: bool = True) -> list[Path]:
    roots = [PACKAGE_DIR]
    if _docs_dir().is_dir():
        roots.append(_docs_dir())
    files = []
    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.suffix in TEXT_SUFFIXES and not (SKIP_PARTS & set(path.parts)):
                if with_tests or "tests" not in path.relative_to(root).parts:
                    files.append(path)
    return files


def lines_of(path: Path) -> Iterator[tuple[int, str]]:
    yield from enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)


def entropy(text: str) -> float:
    counts = Counter(text)
    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


# ---- no personal identifiers, credentials or workspace paths -------------------------------------------------------------------------------------------

# Built from pieces so that this file does not trip a scanner itself.
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+" + "@" + r"[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
TOKEN_PREFIXES = re.compile(r"\b(?:gh[pousr]_|github_pat_|sk-|xox[abprs]-|AK" + r"IA|AIza|ya29\.)[A-Za-z0-9_\-]{8,}")
PRIVATE_BLOCK = re.compile("-----BEGIN [A-Z ]*" + "PRIVATE KEY-----")
WORKSPACE_PATH = re.compile("(?:/ho" + "me/|/ro" + r"ot\b|/tm" + r"p\b|/mn" + "t/|/Us" + "ers/|[A-Za-z]:" + r"\\\\Us" + "ers)")
SESSION_OR_PROXY = re.compile(r"(?i)(?:session[_-]?id\s*[=:]|proxy[_-]?(?:host|url)\s*[=:]|https?_proxy\s*=|mail" + "to:)")


@pytest.mark.parametrize(
    "pattern,label",
    [
        (EMAIL, "an email address"),
        (TOKEN_PREFIXES, "a token prefix"),
        (PRIVATE_BLOCK, "a private key block"),
        (WORKSPACE_PATH, "an absolute workspace path"),
        (SESSION_OR_PROXY, "a session id, proxy setting or mailto"),
    ],
)
def test_no_file_holds_a_forbidden_pattern(pattern, label):
    found = [f"{path.name}:{number}" for path in shipped_files() for number, line in lines_of(path) if pattern.search(line)]
    assert found == [], f"{label}: {found}"


def test_the_scanner_patterns_find_constructed_positives():
    assert EMAIL.search("a" + "@" + "b.example")
    assert TOKEN_PREFIXES.search("gh" + "p_" + "A" * 20) and WORKSPACE_PATH.search("/ho" + "me/x") and WORKSPACE_PATH.search("/tm" + "p/x")
    assert PRIVATE_BLOCK.search("-----BEGIN RSA " + "PRIVATE KEY-----") and SESSION_OR_PROXY.search("session_" + "id=abc")
    assert not EMAIL.search("a plain sentence") and not WORKSPACE_PATH.search("a relative/path.txt")


# URLs in shipped (non-test) files are namespace or identifier URLs or reserved example hosts; nothing in this package fetches any of them.
ALLOWED_HOSTS = {"w3id.org", "www.w3.org", "purl.obolibrary.org"}


def test_urls_in_shipped_files_are_identifiers_or_reserved_example_hosts():
    problems = []
    for path in shipped_files(with_tests=False):
        for number, line in lines_of(path):
            for match in re.finditer(r"https?://([A-Za-z0-9.\-]+)", line):
                host = match.group(1)
                if host not in ALLOWED_HOSTS and not host.endswith(".invalid") and host != "example.invalid":
                    problems.append(f"{path.name}:{number} {host}")
    assert problems == []


# ---- hash fields and long hex ----------------------------------------------------------------------------------------------------------------------

HEX_RUN = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{32,}(?![0-9A-Za-z])")
LABELLED_HEX = re.compile(r"\b\w*(?:hash|sha256|digest|fingerprint)\w*[ :=]+(?:sha256:)?[0-9a-f]{32,}")  # "spec_hash <hex>" inside a text blob
HASH_KEY = re.compile(r"(?:_digests?|_hash(?:es)?|_sha256|_fingerprints?)$|^(?:sha256|digests?|hash(?:es)?|fingerprints?)$")
SENSITIVE_KEY = re.compile(r"(?i)(?:key|secret|token|passw|auth|credential|access)")


def json_pairs(node, parent: str = "") -> Iterator[tuple[str, object, str, str]]:
    """Every (key, value, parent key, name) of a JSON document; list items keep the key of the list as their parent.

    `name` is the text of a sibling `name` or `propertyID` member, because an RO-Crate property is a {name, value} pair and a hash is named by its `name`.
    """
    if isinstance(node, dict):
        label = next((str(node[k]) for k in ("name", "propertyID") if isinstance(node.get(k), str)), "")
        for key, value in node.items():
            yield str(key), value, parent, label
            yield from json_pairs(value, str(key))
    elif isinstance(node, list):
        for item in node:
            yield from json_pairs(item, parent)


def json_files() -> list[Path]:
    return [p for p in shipped_files() if p.suffix in {".json", ".ipynb"}]


def test_long_hex_values_sit_only_under_hash_field_names():
    problems = []
    for path in json_files():
        for key, value, parent, label in json_pairs(json.loads(path.read_text(encoding="utf-8"))):
            # a mapping of artefact names to hashes names its entries by artefact; a {name, value} property names the hash in `name`
            named = HASH_KEY.search(key) or HASH_KEY.search(parent) or HASH_KEY.search(label)
            if isinstance(value, str) and HEX_RUN.search(LABELLED_HEX.sub("", value.removeprefix("sha256:"))) and not named and not value.startswith("sha256:"):
                problems.append(f"{path.name}:{key}")
    assert problems == []


def test_no_value_under_a_sensitive_looking_name_is_a_long_random_looking_string():
    problems = []
    for path in json_files():
        for key, value, _, _ in json_pairs(json.loads(path.read_text(encoding="utf-8"))):
            if SENSITIVE_KEY.search(key) and isinstance(value, str) and len(value) >= 16 and entropy(value) > 3.5:
                problems.append(f"{path.name}:{key}")
    assert problems == []


def test_no_field_in_any_shipped_json_is_named_like_a_credential():
    names = {key.lower() for path in json_files() for key, _, _, _ in json_pairs(json.loads(path.read_text(encoding="utf-8")))}
    assert not {n for n in names if n.endswith(("_secret", "_token", "_password", "_api_key"))}


# ---- synthetic headers -----------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.json")) + sorted(GOLDEN.glob("*.json")), ids=lambda p: p.name)
def test_every_json_example_and_golden_carries_the_synthetic_notice(path):
    assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == SYNTHETIC


def test_every_text_example_starts_with_the_synthetic_line():
    for path in sorted(EXAMPLES.glob("*.txt")):
        assert path.read_text(encoding="utf-8").splitlines()[0] == SYNTHETIC
    first = (EXAMPLES / "worked_example.py").read_text(encoding="utf-8").splitlines()[0]
    assert first == "# " + SYNTHETIC


def test_the_example_identifiers_are_placeholders_not_registry_accessions():
    crosswalk = json.loads((EXAMPLES / "crosswalk.synthetic.json").read_text(encoding="utf-8"))
    text = json.dumps(crosswalk)
    # fake accessions all sit in the 999xxxx range on purpose
    assert re.findall(r"(?:HGNC|MIM|Orphanet|MONDO):(\d+)", text) and all(n.startswith("999") for n in re.findall(r"(?:HGNC|MIM|Orphanet|MONDO):(\d+)", text))
