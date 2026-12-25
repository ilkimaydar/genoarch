"""The worked example (golden, byte-stable) and the hygiene checks of the package: no network, no clock, no workspace path, scope wording, synthetic headers."""

import ast
import json
import re
from pathlib import Path

from genoarch_entry_ext import corpus, decisions
from genoarch_entry_ext.example import render, run_example

PKG = Path(__file__).resolve().parents[1]
SRC = PKG / "genoarch_entry_ext"
EXAMPLES = PKG / "examples"
NOTICE = "SYNTHETIC, not a real person"
BANNED_IMPORTS = {"socket", "urllib", "http", "requests", "httpx", "subprocess", "random", "secrets", "ftplib", "smtplib", "ssl", "asyncio"}
FORBIDDEN_WORDING = re.compile(r"\b(diagnos\w*|treatment|therap\w*|dos(?:e|es|ing|age)|patient-ready|clinical|safe|safety|prescri\w*|pathogenic call)\b", re.I)


def example_report():
    data = json.loads((EXAMPLES / "ext_example_input.synthetic.json").read_text(encoding="utf-8"))
    return run_example(data, corpus.load_corpus(EXAMPLES / "second_author_corpus.synthetic.json"))


def test_the_example_matches_its_golden_file_byte_for_byte_and_is_repeatable():
    first, second = render(example_report()), render(example_report())
    assert first == second
    assert first == (EXAMPLES / "golden" / "ext_example_output.json").read_text(encoding="utf-8")


def test_the_example_reports_research_use_only_and_the_labels_of_every_default_it_used():
    report = example_report()
    assert report["research_use_only"] is True and report["synthetic_notice"] == NOTICE
    assert set(report["labels_used"]) >= {
        "DEFAULT_ASSUMED " + i for i in ("SX1-D6(a)", "SX1-D7(a)", "SX1-D8(a)", "SX2-D1(b)", "SX2-D4(b)", "SX2-D5(b)", "TH25(a)")
    }
    assert all(label.startswith("DEFAULT_ASSUMED ") for label in report["labels_used"])


def test_every_example_file_carries_the_synthetic_notice():
    files = sorted(p for p in EXAMPLES.rglob("*.json"))
    assert len(files) == 3
    for path in files:
        if path.parent.name == "golden":
            assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE
        else:
            assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE


def _sources():
    return sorted(SRC.glob("*.py"))


def test_no_module_imports_a_network_or_process_library_and_none_reads_a_clock_or_the_environment():
    for path in _sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert not {a.name.split(".")[0] for a in node.names} & BANNED_IMPORTS, path.name
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in BANNED_IMPORTS, path.name
            if isinstance(node, ast.Attribute) and node.attr in ("now", "utcnow", "today", "environ", "getenv", "urandom"):
                raise AssertionError("%s reads a clock, the environment or randomness: %s" % (path.name, node.attr))


def test_no_absolute_workspace_path_in_any_package_file():
    for path in PKG.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix in (".py", ".json", ".md", ".toml"):
            text = path.read_text(encoding="utf-8")
            assert not re.search("|".join(("/" + "home/claude", "/" + "root/", "/" + "tmp/")), text), path.name


def _emitted_strings(path):
    """String constants of a module that are not docstrings (what the code could emit or compare against)."""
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


def test_no_string_the_code_can_emit_uses_care_or_diagnosis_wording():
    hits = []
    for path in _sources():
        if path.name == "decisions.py":
            continue  # the decision table quotes the specification's own option words; it is read by tests below
        for text in _emitted_strings(path):
            if FORBIDDEN_WORDING.search(text):
                hits.append((path.name, text[:60]))
    assert hits == []


def test_the_decision_table_states_that_nothing_is_decided():
    assert decisions.STATUS == "DEFAULT_ASSUMED"
    for decision in decisions.DECISIONS.values():
        assert decision.label().startswith("DEFAULT_ASSUMED ") and decision.id in decision.label()
    assert "UNVERIFIED" in decisions.DECISIONS["OD-108"].default and "UNVERIFIED" in decisions.DECISIONS["OD-053"].default
