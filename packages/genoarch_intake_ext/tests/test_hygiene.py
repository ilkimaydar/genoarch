"""Hygiene of the package files: no identifier, token, proxy host or workspace path; wording the scope guard allows; SYNTHETIC data; 3.10 grammar."""
import ast
import re
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".tsv", ".txt"}
FILES = sorted(p for p in PACKAGE_ROOT.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts)
CODE = [p for p in FILES if p.suffix == ".py"]
AT = chr(64)  # built at run time so that this file holds no address-shaped text
EMAIL = re.compile("[A-Za-z0-9._%+-]+" + re.escape(AT) + "[A-Za-z0-9-]+" + r"\.[A-Za-z]{2,}")
SECRET_PATTERNS = [  # fragments, so that the patterns are not literally in this file
    re.compile("gh" + "p_[A-Za-z0-9]{20,}"), re.compile("hf" + "_[A-Za-z0-9]{20,}"), re.compile("sk" + "-[A-Za-z0-9]{20,}"),
    re.compile("AK" + "IA[0-9A-Z]{16}"),
    re.compile("Bear" + "er [A-Za-z0-9._-]{20,}"), re.compile("-----BEGIN [A-Z ]*PRIVATE" + " KEY-----"), re.compile("https?://[^\\s/]*:[^\\s/]*" + AT),
]
WORKSPACE = [r"/home" + "/claude", r"/ro" + "ot/", r"/tm" + "p/", "agent" + "-proxy", "HTTPS" + "_PROXY", "ccr" + "/ca-bundle", "idm" + ".oclc"]
# the wording the scope guard keeps out of anything the code can emit (R13 item 11); a reported class word is data, never code
FORBIDDEN = re.compile(r"diagnos|treatment|\bdose\b|\bdosing\b|patient-ready|clinical|\bsafe(ty)?\b|pathogenic call|therap|prescri", re.IGNORECASE)
CREDENTIAL_NAMES = re.compile(r"(?i)(api|secret|token|password|credential|access)[_-]?key")


def read(path):
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(PACKAGE_ROOT)))
def test_no_file_holds_an_address_a_token_or_a_workspace_path(path):
    text = read(path)
    assert not EMAIL.search(text)
    assert not [p.pattern for p in SECRET_PATTERNS if p.search(text)]
    assert not [w for w in WORKSPACE if w in text]


@pytest.mark.parametrize("path", [p for p in FILES if p.suffix in {".json", ".py"}], ids=lambda p: str(p.relative_to(PACKAGE_ROOT)))
def test_no_line_names_a_credential_next_to_a_long_value(path):
    for line in read(path).splitlines():
        if CREDENTIAL_NAMES.search(line):
            long_value = re.search(r"[A-Za-z0-9+/=_-]{10,}", line.split(":", 1)[-1].split("=", 1)[-1])
            assert not long_value or "def " in line or "import" in line or "re.compile" in line, line


@pytest.mark.parametrize("path", [p for p in CODE if "tests" not in p.parts], ids=lambda p: p.name)
def test_the_code_and_its_docstrings_use_no_forbidden_wording(path):
    assert not FORBIDDEN.search(read(path)), FORBIDDEN.search(read(path))


EXAMPLES = [PACKAGE_ROOT / "examples" / "example_incomplete.golden.json", PACKAGE_ROOT / "examples" / "example_incomplete.synthetic.json"]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_the_emitted_example_text_uses_no_forbidden_wording(path):
    assert not FORBIDDEN.search(read(path))


@pytest.mark.parametrize("path", CODE, ids=lambda p: str(p.relative_to(PACKAGE_ROOT)))
def test_python_310_grammar_and_no_dynamic_code(path):
    tree = ast.parse(read(path), feature_version=(3, 10))
    for node in ast.walk(tree):
        assert not isinstance(node, ast.Match)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"eval", "exec", "compile"} or path.name == "test_readme.py", (path.name, node.func.id)


def test_every_public_function_and_class_of_the_package_has_a_docstring():
    for path in sorted((PACKAGE_ROOT / "genoarch_intake_ext").glob("*.py")):
        tree = ast.parse(read(path))
        if path.name != "__init__.py":
            assert ast.get_docstring(tree), path.name
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                assert ast.get_docstring(node), (path.name, node.name)


def test_the_project_file_lists_dependencies_only():
    text = read(PACKAGE_ROOT / "pyproject.toml")
    assert 'version = "0.1.0"' in text and 'name = "genoarch-intake-ext"' in text and "dependencies = [" in text
