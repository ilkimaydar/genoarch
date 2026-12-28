"""Hygiene of the package: no identifiers, secrets or workspace paths in any file, the research-use-only wording line in every string the code can emit,
fixtures
that say they are synthetic, and refusal sentences that never echo input."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest
from genoarch_handoff_chain import REFUSALS, HandoffRefused, reason_register
from handoff_chain_helpers import FIXTURES, SYNTHETIC_NOTICE

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_handoff_chain"
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".txt", ".cfg", ".ini", ".yml", ".yaml", ".tsv"}


def package_files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and not {"__pycache__", ".pytest_cache", ".ruff_cache"} & set(path.parts):
            yield path


def test_no_file_holds_a_workspace_path():
    needles = ["/ho" + "me/", "/ro" + "ot/", "/ro" + "ot\"", "/tm" + "p/", "/Us" + "ers/", "/mn" + "t/", "C:" + "\\\\Users"]
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        for needle in needles:
            assert needle not in text, (path.name, needle)


def test_no_file_holds_an_email_address_a_token_or_a_proxy_name():
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
    token_starts = [
        "gh" + "p_", "gh" + "s_", "AK" + "IA", "-----" + "BEGIN", "xo" + "xb-", "sk" + "-ant", "sk" + "-proj", "Bear" + "er ", "ses" + "sion_", "pro" + "xy.",
    ]
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        assert not email.search(text), path.name
        for start in token_starts:
            assert start not in text, (path.name, start)


def test_no_ignore_file_and_no_hash_field_named_like_a_credential():
    assert not list(PACKAGE_DIR.rglob(".gitleaksignore"))
    for path in sorted(LIBRARY.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            name = node.id if isinstance(node, ast.Name) else node.arg if isinstance(node, ast.arg) else None
            assert not (name and re.search(r"(?:hash|digest|sha)\w*_(?:key|secret|token)$", name)), (path.name, name)


FORBIDDEN = re.compile(
    r"diagnos|treatment|therap|\bdos(?:e|age)\b|patient-ready|clinical|\bsafe(?:ly|ty)?\b|prescri|pathogenic call|\bcure\b|medical advice|\bpatients?\b", re.I,
)


def library_strings():
    for path in sorted(LIBRARY.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield path.name, node.value


def test_no_string_the_code_can_emit_uses_scope_guard_wording():
    for name, text in library_strings():
        assert not FORBIDDEN.search(text), (name, FORBIDDEN.search(text).group(0))
    for sentence in REFUSALS.values():
        assert not FORBIDDEN.search(sentence)
    golden = (PACKAGE_DIR / "examples" / "chain_output.golden.json").read_text(encoding="utf-8")
    assert not FORBIDDEN.search(golden), FORBIDDEN.search(golden).group(0)


def test_every_register_source_and_reason_is_free_of_scope_guard_wording():
    assert all(not FORBIDDEN.search(row.source) and not FORBIDDEN.search(row.reason) for row in reason_register())


def test_the_readme_says_research_use_only_and_synthetic():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    assert "Research use only" in text and SYNTHETIC_NOTICE in text


def test_every_fixture_and_the_example_input_carry_the_synthetic_notice():
    files = sorted(FIXTURES.glob("*.json")) + [PACKAGE_DIR / "examples" / "chain_input.synthetic.json", PACKAGE_DIR / "examples" / "chain_output.golden.json"]
    assert len(files) >= 7
    for path in files:
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == SYNTHETIC_NOTICE, path.name


@pytest.mark.parametrize("code", sorted(REFUSALS))
def test_a_refusal_has_a_fixed_sentence_with_no_placeholder_and_the_cause_is_not_in_the_message(code):
    error = HandoffRefused(code, cause="SOME_CODE")
    assert "{" not in REFUSALS[code] and str(error) == f"{code}: {REFUSALS[code]}" and "SOME_CODE" not in str(error) and error.cause == "SOME_CODE"


def test_an_unknown_refusal_code_is_a_programming_error():
    with pytest.raises(KeyError):
        HandoffRefused("NOT_A_CODE")


def test_the_pyproject_names_the_package_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-handoff-chain"' in text and 'version = "0.1.0"' in text and "dependencies" in text
    for name in ("schema", "interop", "intake", "annotate", "evidence", "pedigree", "phenotyping", "reconcile", "svcnv", "variants"):
        assert f'"genoarch-{name}>=0.1.0"' in text, name
    assert "[tool." not in text.replace("[tool.setuptools", "")  # no tool settings of the repository are repeated here
