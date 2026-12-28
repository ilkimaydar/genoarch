"""Scope guard (research use only): no string the code can emit, no README line and no shipped output holds the forbidden wording.

The word list is built from fragments so that this file itself never holds a plain forbidden word. The scanner normalises text first (NFKC, zero-width
characters removed, case folded) and is itself tested with constructed positives and negatives.
"""

from __future__ import annotations

import ast
import json
import re
import unicodedata
from pathlib import Path
from typing import Iterator

import pytest
from genoarch_interop_ext.common import RUO_NOTICE_EXT

from .helpers import EXAMPLES, GOLDEN, PACKAGE_DIR

_ZERO_WIDTH = {ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff\u00ad"}

# name -> pattern; names and patterns are assembled from pieces on purpose.
PATTERNS = {
    "W01": re.compile(r"\bdiag" + r"nos\w*"),
    "W02": re.compile(r"\btreat" + r"ments?\b"),
    "W03": re.compile(r"\bdo" + r"s(?:e|es|ed|ing|age|ages)\b"),
    "W04": re.compile(r"\bpatient[\s\-_]*re" + r"ady\b"),
    "W05": re.compile(r"\bclinical[\s\-_]+res" + r"ults?\b"),
    "W06": re.compile(r"\bsa" + r"f(?:e|ely|ety)\b"),
    "W07": re.compile(r"\bcu" + r"res?\b|\bcura" + r"tive\b"),
    # nearby words for the same things (the skill's synonym step)
    "W08": re.compile(r"\bthera" + r"p(?:y|ies|eutic|eutics)\b"),
    "W09": re.compile(r"\bpres" + r"cri(?:be|bes|bed|bing|ption|ptions)\b"),
    "W10": re.compile(r"\bmedi" + r"cations?\b"),
}


def normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).casefold()


def hits(text: str) -> list[str]:
    folded = normalise(text)
    return sorted(name for name, pattern in PATTERNS.items() if pattern.search(folded))


# ---- the scanner itself -----------------------------------------------------------------------------------------------------------------------------

POSITIVES = [
    "a " + "diag" + "nosis here",
    "TREAT" + "MENT plan",
    "the do" + "se is",
    "two do" + "ses",
    "patient" + "-ready",
    "patient" + " ready",
    "patient" + "_ready",
    "clinical" + " result",
    "Clinical" + "-Results",
    "this is sa" + "fe",
    "sa" + "fety first",
    "a cu" + "re",
    "cu" + "res",
    "dia" + "\u200b" + "gnosis",  # zero-width character inside the word
    "".join(chr(ord(c) + 0xFEE0) for c in "diag" + "nosis"),  # full-width letters (NFKC folds them)
    "thera" + "py",
    "pres" + "cribe it",
    "medi" + "cation",
]
NEGATIVES = ["secure channel", "procure nothing", "curated list", "curation", "dosimeter", "unreadable", "the result is a hash", "clinical" + " report"]


@pytest.mark.parametrize("text", POSITIVES)
def test_the_scanner_finds_constructed_positives(text):
    assert hits(text), text


@pytest.mark.parametrize("text", NEGATIVES)
def test_the_scanner_does_not_flag_look_alikes(text):
    assert hits(text) == [], text


# ---- what is scanned --------------------------------------------------------------------------------------------------------------------------------


def _python_strings(path: Path) -> Iterator[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value


# The one allowance: an INPUT example in the shape of an external standard may hold that standard's own field names (the importer reads and drops them; no
# output of this package ever writes them). It applies to the key text only, never to a value, and never to a golden file or the document.
EXTERNAL_FIELD_NAMES = frozenset({"diag" + "nosis"})


def _json_strings(node, skip_keys: frozenset = frozenset()) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if str(key) not in skip_keys:
                yield str(key)
            yield from _json_strings(value, skip_keys)
    elif isinstance(node, list):
        for item in node:
            yield from _json_strings(item, skip_keys)
    elif isinstance(node, str):
        yield node


def _repo_docs() -> Path:
    return PACKAGE_DIR.parent.parent / "docs" / "impl" / "IMP57"


def _text_files() -> list[Path]:
    files = [PACKAGE_DIR / "README.md", PACKAGE_DIR / "pyproject.toml"]
    files += sorted(EXAMPLES.glob("*.txt")) + sorted(EXAMPLES.glob("*.py"))
    docs = _repo_docs()
    if docs.is_dir():
        files += sorted(docs.glob("*.md"))
    return [f for f in files if f.exists()]


def _json_files() -> list[Path]:
    return sorted(EXAMPLES.glob("*.json")) + sorted(GOLDEN.glob("*.json")) + sorted((PACKAGE_DIR / "openapi").glob("*.json"))


def test_every_string_constant_in_the_source_is_clean():
    problems = []
    for path in sorted((PACKAGE_DIR / "genoarch_interop_ext").glob("*.py")):
        for line, value in _python_strings(path):
            for name in hits(value):
                problems.append(f"{path.name}:{line} [{name}]")
    assert problems == []


def test_the_readme_exists_and_every_text_file_is_clean_line_by_line():
    assert (PACKAGE_DIR / "README.md").exists()
    problems = []
    for path in _text_files():
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for name in hits(line):
                problems.append(f"{path.name}:{number} [{name}]")
    assert problems == []


def test_every_json_example_golden_and_the_openapi_document_is_clean_in_keys_and_values():
    problems = []
    for path in _json_files():
        data = json.loads(path.read_text(encoding="utf-8"))
        skip = EXTERNAL_FIELD_NAMES if ".input." in path.name else frozenset()
        for value in _json_strings(data, skip):
            for name in hits(value):
                problems.append(f"{path.name} [{name}]")
    assert problems == []


def test_the_one_allowance_is_narrow_a_key_in_an_input_example_and_nothing_else():
    allowed_files = [p for p in _json_files() if ".input." in p.name]
    assert allowed_files and all(p.parent == EXAMPLES for p in allowed_files)
    for path in allowed_files:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert all(hits(v) == [] for v in _json_strings(data, EXTERNAL_FIELD_NAMES))
    # no output of the package carries the standard's field name, as key or value
    for path in sorted(GOLDEN.glob("*.json")) + sorted((PACKAGE_DIR / "openapi").glob("*.json")):
        assert not any(v in EXTERNAL_FIELD_NAMES or hits(v) for v in _json_strings(json.loads(path.read_text(encoding="utf-8"))))


def test_the_test_files_themselves_hold_no_plain_forbidden_word():
    problems = []
    for path in sorted((PACKAGE_DIR / "tests").glob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for name in hits(line):
                problems.append(f"{path.name}:{number} [{name}]")
    assert problems == []


# ---- output invariants ------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["mme_export.json", "notebook_export.json", "ro_crate_export.json", "tabular_export.json"])
def test_every_export_carries_the_research_use_notice(name):
    data = json.loads((GOLDEN / name).read_text(encoding="utf-8"))
    assert RUO_NOTICE_EXT in "\n".join(_json_strings(data))


def test_the_notice_itself_is_clean_and_says_what_it_must():
    assert hits(RUO_NOTICE_EXT) == []
    assert RUO_NOTICE_EXT.startswith("Research use only.")
