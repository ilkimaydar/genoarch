"""Hygiene: research-use-only wording, no workspace path, no identifier, synthetic markings, packaging rules."""
import ast
import json
import re

import pytest
from conftest import PACKAGE_DIR, ROOT

LIBRARY = PACKAGE_DIR / "genoarch_phenotyping_ext"
DOCS = ROOT / "docs" / "impl" / "IMP53"
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".txt", ".tsv"}

# The words the research-use-only line forbids as claims (R13 brief item 11). A hit is allowed only in a sentence that negates it.
FORBIDDEN = re.compile(r"diagnos|treat|therap|dose|dosage|patient-ready|clinical|\bsafe\b|safety|pathogenic|prescri", re.IGNORECASE)
NEGATORS = re.compile(r"\b(not|no|never|nothing|without|neither|nor|none|cannot|does not|is not|are not)\b|n't", re.IGNORECASE)


def library_strings():
    """Every string constant the library can emit (docstrings left out), with its file."""
    out = []
    for path in sorted(LIBRARY.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node, clean=False) is not None:
                docstrings.add(id(node.body[0].value))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                out.append((path.name, node.value))
    return out


def walk_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from walk_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from walk_strings(v)


def test_no_string_the_library_can_emit_uses_forbidden_wording():
    hits = [(name, text) for name, text in library_strings() if FORBIDDEN.search(text)]
    assert hits == []


def test_no_string_of_the_example_output_uses_forbidden_wording_apart_from_the_spec_wording_of_the_phenotyping_package():
    golden = json.loads((PACKAGE_DIR / "examples" / "golden_output.json").read_text(encoding="utf-8"))
    hits = [t for t in walk_strings(golden) if FORBIDDEN.search(t)]
    assert hits == []


def test_the_readme_uses_forbidden_words_only_in_negated_sentences():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    sentences = re.split(r"(?<=[.!?])\s+|\n\s*\n|\n[-*|] ", text)
    bad = [s.strip()[:120] for s in sentences if FORBIDDEN.search(s) and not NEGATORS.search(s)]
    assert bad == []


def project_files():
    roots = [PACKAGE_DIR, DOCS]
    return [p for root in roots if root.exists() for p in sorted(root.rglob("*")) if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts]


def test_no_workspace_path_in_any_file():
    needles = ["/home/" + "claude", "/ro" + "ot/", "/tm" + "p/", "/sess" + "ions/", "/mn" + "t/user"]
    hits = [(p.name, n) for p in project_files() for n in needles if n in p.read_text(encoding="utf-8")]
    assert hits == []


def test_no_email_address_token_prefix_or_proxy_host_in_any_file():
    patterns = {
        "email": re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        "hf": re.compile("hf" + "_" + r"[A-Za-z0-9]{16,}"),
        "github": re.compile("gh" + "[pousr]_" + r"[A-Za-z0-9]{16,}"),
        "openai": re.compile("sk" + "-" + r"[A-Za-z0-9]{16,}"),
        "google": re.compile("AI" + "za" + r"[A-Za-z0-9_-]{16,}"),
        "proxy": re.compile(r"idm\.o" + "clc|ezp" + "roxy|session" + "id", re.IGNORECASE),
    }
    hits = [(p.name, label) for p in project_files() for label, rx in patterns.items() if rx.search(p.read_text(encoding="utf-8"))]
    assert hits == []


def test_no_key_of_a_json_file_looks_like_a_credential_name():
    risky = re.compile("api|key|secret|token|password|auth|credential|access", re.IGNORECASE)

    def keys(value):
        if isinstance(value, dict):
            for k, v in value.items():
                yield k
                yield from keys(v)
        elif isinstance(value, list):
            for v in value:
                yield from keys(v)

    bad = []
    for path in [p for p in project_files() if p.suffix == ".json"]:
        bad += [(path.name, k) for k in keys(json.loads(path.read_text(encoding="utf-8"))) if risky.search(k)]
    assert bad == []


def test_text_examples_start_with_the_synthetic_line():
    for path in (PACKAGE_DIR / "examples").glob("*"):
        if path.suffix in {".txt", ".tsv", ".md"}:
            assert path.read_text(encoding="utf-8").splitlines()[0] == "SYNTHETIC, not a real person", path.name


def test_the_pyproject_names_the_package_and_lists_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-phenotyping-ext"' in text and 'version = "0.1.0"' in text and re.search(r"^dependencies = \[", text, re.MULTILINE)
    assert "[tool.ruff" not in text and "[tool.pytest" not in text and "entry-points" not in text


def test_the_layout_follows_the_brief():
    for name in ("README.md", "conftest.py", "pyproject.toml", "tests", "genoarch_phenotyping_ext", "examples"):
        assert (PACKAGE_DIR / name).exists(), name


def test_no_output_field_is_named_like_a_hash_that_a_secret_scanner_flags():
    names = set(re.findall(r"\b([a-z_]*(?:hash|digest|sha256)[a-z_0-9]*)\b", (LIBRARY / "models.py").read_text(encoding="utf-8")))
    assert names and all(not re.search("key|secret|token", n) for n in names)


@pytest.mark.parametrize("fixture", sorted((PACKAGE_DIR / "tests" / "fixtures").glob("*.json")))
def test_fixtures_are_valid_json(fixture):
    assert isinstance(json.loads(fixture.read_text(encoding="utf-8")), dict)
