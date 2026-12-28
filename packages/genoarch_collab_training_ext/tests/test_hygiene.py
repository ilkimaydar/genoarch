"""Scope guard, wording, identifiers, example and README checks (R13 brief items 6, 7, 11; D-SL11-6).

The scan reads every string the code can emit (all string constants except docstrings), every wording item, every label, every README line and every doc file
for the words that would make a research tool sound like a care tool. `forbidden_hits` is the one scanner; its own tests build constructed positives.
"""

import ast
import json
import os
import re
import subprocess
import sys

import genoarch_collab_training_ext as pkg
from genoarch_collab_training_ext import DECISIONS, INBOX_LABELS, WORDING, example, forbidden_hits, render_pack_markdown

from ._helpers import EXAMPLES, FIXTURES, LIBRARY, PACKAGE_DIR, example_input, source_files

REPO = PACKAGE_DIR.parent.parent
DOCS = REPO / "docs" / "impl" / "IMP81"
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
BRIEF_WORDS = ("diag" + "nosis", "treat" + "ment", "do" + "se", "patient" + "-ready", "clinical " + "result", "sa" + "fe", "cu" + "re")


def emitted_strings(path):
    """Every string constant of a source file that is not a docstring (comments are not strings and are not emitted)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr):
            value = node.body[0].value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                docstrings.add(id(value))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]


def test_no_string_the_code_can_emit_holds_a_forbidden_word():
    found = {path.name: forbidden_hits(text) for path in source_files() for text in emitted_strings(path) if forbidden_hits(text)}
    assert found == {}


def test_wording_labels_and_decision_text_hold_no_forbidden_word():
    texts = [i.text for i in WORDING.values()] + list(INBOX_LABELS.values()) + [t for rec in DECISIONS.values() for t in rec[1:]]
    texts += [label.line() for d in DECISIONS for label in pkg.ExtSettings().labels(d)]
    assert [t for t in texts if forbidden_hits(t)] == []


def test_the_scanner_covers_the_words_of_the_brief():
    for word in BRIEF_WORDS:
        assert forbidden_hits(f"a sentence with {word} in it"), word


def test_the_readme_and_the_doc_files_hold_no_forbidden_word_and_the_notice_is_the_one_allowed_place():
    texts = {"README.md": README} | {p.name: p.read_text(encoding="utf-8") for p in DOCS.glob("*.md")}
    assert {name: forbidden_hits(t) for name, t in texts.items() if forbidden_hits(t)} == {}
    assert "Research use only" in README


def test_no_absolute_workspace_path_no_address_and_no_credential_shape_in_any_committed_file():
    roots = [PACKAGE_DIR] + ([DOCS] if DOCS.exists() else [])
    paths = [
        p for root in roots for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in {".py", ".md", ".json", ".txt", ".toml"}
    ]
    assert paths
    bad_path = ("/home/" + "claude", "/ro" + "ot", "/tm" + "p/")
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert not any(b in text for b in bad_path), path.name
        assert re.search(r"[^\s@]+@[^\s@]+\.[a-z]{2,}", text) is None, path.name
        assert re.search(r"(?i)(api|secret|token|password|credential)\w*\s*[=:]\s*['\"][A-Za-z0-9+/_-]{16,}", text) is None, path.name


def test_every_text_example_starts_with_the_synthetic_line_and_every_json_carries_the_notice():
    for path in [*EXAMPLES.glob("*"), *FIXTURES.glob("*")]:
        if path.suffix == ".txt" and path.name.endswith(".synthetic.txt"):
            assert path.read_text(encoding="utf-8").splitlines()[0] == "SYNTHETIC, not a real person", path.name
        if path.suffix == ".json":
            assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == "SYNTHETIC, not a real person", path.name
    golden_lines = (EXAMPLES / "session.golden.txt").read_text(encoding="utf-8").splitlines()
    # R13 brief item 7: a text example starts with the notice line (INT10 moved the scope line to line 2)
    assert golden_lines[0] == "SYNTHETIC, not a real person" and golden_lines[1].startswith("Research use only.")


def test_the_example_matches_its_golden_file_twice_and_the_readme_shows_the_same_text():
    golden = (EXAMPLES / "session.golden.txt").read_text(encoding="utf-8")
    first = "\n".join(example.run(example_input())) + "\n"
    assert first == golden == "\n".join(example.run(example_input())) + "\n"
    assert golden.strip() in README


def test_the_readme_example_command_runs_and_prints_the_golden_text():
    paths = [str(p) for p in sys.path if p]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(paths)}
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_collab_training_ext.example", "examples/session.synthetic.json"],
        cwd=PACKAGE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-300:]
    assert done.stdout == (EXAMPLES / "session.golden.txt").read_text(encoding="utf-8")
    refused = subprocess.run(
        [sys.executable, "-m", "genoarch_collab_training_ext.example", "pyproject.toml"],
        cwd=PACKAGE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert refused.returncode != 0


def test_the_wording_pack_file_equals_the_generated_table_and_the_readme_holds_it():
    stored = (DOCS / "WORDING_PACK.md").read_text(encoding="utf-8")
    assert render_pack_markdown() in stored and render_pack_markdown() in README
    assert stored.count("DRAFT_PENDING_COUNSEL_REVIEW") == len(WORDING)


def test_every_public_name_is_listed_in_the_readme_and_resolves():
    for name in pkg.__all__:
        assert hasattr(pkg, name), name
        if name != "__version__":
            assert name in README, name


def test_the_pyproject_holds_a_name_a_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-collab-training-ext"' in text and 'version = "0.1.0"' in text
    assert "[project.optional-dependencies]" not in text and "[tool.pytest" not in text and "package-data" not in text


def test_the_package_imports_only_what_the_brief_allows():
    allowed_roots = {"__future__", "ast", "collections", "dataclasses", "json", "random", "re", "sys", "typing", "urllib", "pathlib", "unicodedata"} | {
        "genoarch_prov",
        "genoarch_resources",
        "genoarch_review",
        "genoarch_routing",
        "genoarch_schema",
        "genoarch_training",
        "pydantic",  # noqa: E501
    }
    for path in LIBRARY.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                roots = {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = {node.module.split(".")[0]}
            else:
                continue
            assert roots <= allowed_roots, (path.name, roots - allowed_roots)
