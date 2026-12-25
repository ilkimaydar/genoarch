"""Hygiene of the package files: no address, token, proxy host or URL; SYNTHETIC headers on the examples; hash fields named as hashes."""

from __future__ import annotations

import json
import re
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SKIPPED_DIRS = {"__pycache__", ".ruff_cache", ".pytest_cache", ".hypothesis"}  # tool caches: never committed (each carries its own ignore file)
FILES = [path for path in sorted(PACKAGE_DIR.rglob("*")) if path.is_file() and not SKIPPED_DIRS & set(path.parts)]
TOKEN_PREFIXES = [
    "gh" + "p_",
    "gh" + "o_",
    "gh" + "s_",
    "github" + "_pat_",
    "sk" + "-ant",
    "sk" + "-proj",
    "AK" + "IA",
    "xox" + "b-",
    "xox" + "p-",
    "AI" + "za",
    "ya29" + ".",
    "eyJ" + "hbGci",
]
HOST_WORDS = ["proxy", "ccr", "corp.", "internal.", "intranet", "localhost", "127.0.0.1"]
SECRET_ASSIGNMENT = re.compile(
    r"""["']?[A-Za-z0-9_]*(?:api[_-]?key|secret|passw(?:or)?d|token|credential)[A-Za-z0-9_]*["']?\s*[:=]\s*["'][^"']{12,}["']""", re.IGNORECASE
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_the_package_has_files_to_scan():
    assert len(FILES) > 25


def test_no_email_address_token_prefix_url_or_internal_host_in_any_file():
    problems = []
    for path in FILES:
        text = text_of(path)
        if EMAIL.search(text):
            problems.append((path.name, "address"))
        for prefix in TOKEN_PREFIXES:
            if prefix in text:
                problems.append((path.name, "token prefix"))
        if path.name != "test_hygiene.py" and (re.search(r"https?://", text) or "www." in text):  # this file holds the patterns themselves
            problems.append((path.name, "url"))
        if path.suffix in (".json", ".md") and any(word in text.lower() for word in HOST_WORDS):
            problems.append((path.name, "host word"))
        if path.name != "test_hygiene.py" and SECRET_ASSIGNMENT.search(text):
            problems.append((path.name, "secret-like assignment"))
    assert problems == []


def test_the_scanner_can_fail():
    assert EMAIL.search("a" + "@" + "example.org") and SECRET_ASSIGNMENT.search('api_key = "' + "x" * 20 + '"')


def test_the_example_files_carry_the_synthetic_notice():
    examples = PACKAGE_DIR / "examples"
    bundle = json.loads(text_of(examples / "s18_example.synthetic.json"))
    golden = json.loads(text_of(examples / "s18_example.golden.json"))
    assert bundle["_label"].startswith("SYNTHETIC") and golden["_label"].startswith("SYNTHETIC")
    assert text_of(examples / "s18_example.golden.md").startswith("SYNTHETIC")
    assert "SYNTHETIC" in text_of(PACKAGE_DIR / "tests" / "fixtures" / "s18_vocab.synthetic.json")[:200]
    assert "SYNTHETIC" in text_of(PACKAGE_DIR / "tests" / "fixtures" / "modality_fit_s09_reference.synthetic.py")[:200]


def walk_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from walk_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk_keys(item)


def test_no_json_key_in_the_examples_is_named_like_a_secret_and_hash_fields_are_named_as_hashes():
    for path in sorted((PACKAGE_DIR / "examples").glob("*.json")):
        keys = set(walk_keys(json.loads(text_of(path))))
        # `keys` is the note's own field that lists the closed retrieval key names of an outbound query (S18 section 2); it holds no secret.
        assert not [key for key in keys - {"keys"} if re.search(r"(?:^|_)(?:key|secret|token|password|credential)s?$", key, re.IGNORECASE)], path.name
        assert "s09_sha256" in keys or path.name.endswith("golden.json")
    assert "sha256" in set(walk_keys(json.loads(text_of(PACKAGE_DIR / "examples" / "s18_example.synthetic.json"))))


def test_the_example_identifiers_are_invented():
    text = text_of(PACKAGE_DIR / "examples" / "s18_example.synthetic.json")
    assert not re.search(r"ENSG\d{11}", text) and not re.search(r"\bNCT\d{8}\b", text) and not re.search(r"\b(?:PMID|PMC)\d+", text)


def test_no_python_cache_or_build_directory_is_inside_the_package_tree_for_commit():
    ignored = {"__pycache__", ".pytest_cache", "build", "dist"}
    tracked_like = [path for path in FILES if ignored & set(path.parts) or path.suffix == ".pyc" or path.name.endswith(".egg-info")]
    assert tracked_like == [] and not (PACKAGE_DIR / "genoarch_feasibility.egg-info").exists()
