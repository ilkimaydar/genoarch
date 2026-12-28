"""Hygiene and scope guard: no personal identifier, proxy host, token, workspace path or forbidden wording in any file or any string the code can emit."""

from __future__ import annotations

import ast
import re

from ._helpers import PACKAGE

ROOT = PACKAGE
FILES = [p for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in {".py", ".md", ".json", ".toml", ".txt"}]
# patterns are built from fragments so that this file does not match itself
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}")
PATHS = [("/home" + "/claude"), ("/ro" + "ot/"), ("/tm" + "p/"), ("/mn" + "t/"), "C:" + "\\\\Users"]
PROXY = re.compile("idm" + r"\.oclc|ez" + r"proxy|session" + r"id=|jsession" + "id", re.I)
TOKENS = re.compile(
    r"\b(?:hf" + r"_[A-Za-z0-9]{16,}|gh[pousr]" + r"_[A-Za-z0-9]{16,}|sk" + r"-[A-Za-z0-9]{16,}|AI" + r"za[0-9A-Za-z_-]{16,}|xox[bap]" + r"-[A-Za-z0-9-]{10,})"
)
# wording that must not be emitted (research-use-only guard); a regex per family, case-insensitive
FORBIDDEN = re.compile(
    r"\b(?:diagnos\w*|treatment\w*|therap\w*|dos(?:e|es|age)|patient[- ]ready|clinical\w*|safe|safety|pathogenic|prescri\w*|medical advice)\b", re.I
)


def test_no_file_holds_an_email_address_proxy_host_token_or_workspace_path():
    assert FILES
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT)
        assert not EMAIL.search(text), f"email-like text in {rel}"
        assert not PROXY.search(text), f"proxy or session text in {rel}"
        assert not TOKENS.search(text), f"token-like text in {rel}"
        for fragment in PATHS:
            assert fragment not in text, f"workspace path in {rel}"


def _emitted_strings(path):
    """String constants of a module that are not docstrings (docstrings are documentation, not output)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docstrings.add(id(first.value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            yield node.value


def test_no_string_the_code_can_emit_uses_forbidden_wording():
    checked = 0
    for path in sorted((ROOT / "genoarch_release_gate").glob("*.py")):
        for text in _emitted_strings(path):
            checked += 1
            assert not FORBIDDEN.search(text), f"{path.name}: {text[:60]}"
    assert checked > 100


def test_the_golden_report_the_example_input_and_the_spec_copies_use_no_forbidden_wording():
    for path in [ROOT / "examples" / "worked_example.golden.txt", ROOT / "examples" / "release_candidate.synthetic.json"]:
        assert not FORBIDDEN.search(path.read_text(encoding="utf-8")), path.name


def test_the_forbidden_pattern_catches_constructed_positives():
    for phrase in ("a diagnosis", "Treatment plan", "the dose", "patient-ready", "Clinical use", "this is safe", "pathogenic call"):
        assert FORBIDDEN.search(phrase), phrase
    for phrase in ("research use only", "release gate", "rows"):
        assert not FORBIDDEN.search(phrase), phrase


def test_every_json_example_carries_the_synthetic_notice_and_every_text_example_starts_with_it():
    import json

    notice = "SYNTHETIC, not a real person"
    for path in sorted((ROOT / "examples").glob("*.json")) + sorted((ROOT / "tests" / "fixtures").glob("*.json")):
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == notice, path.name
    for path in [ROOT / "tests" / "fixtures" / "release_notes_synthetic.md", ROOT / "examples" / "worked_example.golden.txt"]:
        assert path.read_text(encoding="utf-8").splitlines()[0] == notice, path.name
