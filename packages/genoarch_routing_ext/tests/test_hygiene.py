"""Scope guard, identifier hygiene and source rules, checked on the package files and on what the code emits."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from genoarch_routing_ext.common_ext import scan_words, wording_findings
from genoarch_routing_ext.walkthrough import run

PACKAGE = Path(__file__).resolve().parents[1]
MODULES = sorted((PACKAGE / "genoarch_routing_ext").glob("*.py"))
TEXT_SUFFIXES = {".py", ".md", ".json", ".tsv", ".toml", ".txt"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
SECRETS = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|xox[bap]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|Bearer [A-Za-z0-9._-]{20,})"
)
WORKSPACE_PATH = re.compile(
    "(" + "|".join(["/" + "home/claude", "/" + "root/", "/" + "tmp/", "/" + "Users/", "[A-Za-z]:" + chr(92) * 2]) + ")"
)  # built from parts: this file must not match itself
BAD_FIELD_NAME = re.compile(r"^[a-z][a-z0-9_]*_(key|secret|token|password)$")


def own_files():
    return [
        p for p in sorted(PACKAGE.rglob("*")) if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts and ".hypothesis" not in p.parts
    ]


def emitted_strings(path: Path):
    """String constants of a module that are not docstrings (what the code can put into an output)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docs.add(id(first.value))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


def test_no_string_the_code_can_emit_holds_a_forbidden_scope_word():
    problems = {}
    for path in MODULES:
        found = wording_findings(emitted_strings(path))
        if found:
            problems[path.name] = found
    assert problems == {}


def test_the_scan_catches_what_it_is_meant_to_catch():
    for bad in ("a clinical grade result", "patient-ready report", "this variant is safe", "dose adjustment", "diagnosis confirmed", "treatment plan"):
        assert scan_words([bad]), bad
    for good in ("clinician review", "ClinVar release", "classification as signed", "Research use only"):
        assert not scan_words([good]), good


def test_the_walkthrough_text_passes_the_scan():
    example = json.loads((PACKAGE / "examples" / "walkthrough_ext.synthetic.json").read_text(encoding="utf-8"))
    assert wording_findings([run(example)]) == []


def test_no_file_holds_an_email_address_a_secret_or_a_workspace_path():
    problems = []
    for path in own_files():
        text = path.read_text(encoding="utf-8")
        for pattern, label in ((EMAIL, "email"), (SECRETS, "secret"), (WORKSPACE_PATH, "path")):
            if pattern.search(text):
                problems.append(path.name + ": " + label)
    assert problems == []


def test_no_emitted_field_name_ends_in_key_secret_or_token():
    names = set()
    for path in MODULES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Dict):
                names.update(k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str))
            elif isinstance(node, ast.keyword) and node.arg:
                names.add(node.arg)
    assert sorted(n for n in names if BAD_FIELD_NAME.match(n)) == []


def test_every_example_file_carries_the_synthetic_notice():
    notice = "SYNTHETIC, not a real person"
    for path in sorted((PACKAGE / "tests" / "fixtures").rglob("*.json")) + sorted((PACKAGE / "examples").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        label = data.get("synthetic_notice") or data.get("_label") or ""
        assert notice in label or label.startswith("SYNTHETIC"), path.name
    for path in sorted((PACKAGE / "tests" / "fixtures").rglob("*.tsv")) + [PACKAGE / "examples" / "walkthrough_ext.golden.txt"]:
        assert path.read_text(encoding="utf-8").splitlines()[0] == notice, path.name


def test_no_module_reads_the_clock():
    calls = []
    for path in MODULES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"now", "today", "utcnow", "time", "monotonic", "perf_counter"}
            ):
                calls.append(path.name + ":" + node.func.attr)
    assert calls == []


def test_only_the_deposit_gates_import_the_socket_module_and_none_imports_a_client_library():
    banned = {"requests", "urllib", "http", "httpx", "aiohttp", "ftplib", "smtplib", "subprocess", "urllib3"}
    seen = {}
    for path in MODULES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = (
                [a.name.split(".")[0] for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module.split(".")[0]]
                if isinstance(node, ast.ImportFrom) and node.module and node.level == 0
                else []
            )
            for name in names:
                if name in banned:
                    seen.setdefault(path.name, []).append(name)
                if name == "socket" and path.name != "deposit_gates.py":
                    seen.setdefault(path.name, []).append(name)
    assert seen == {}


def test_every_task_label_in_a_note_is_default_assumed_with_a_decision_id():
    from genoarch_routing_ext import settings as S

    for name in dir(S):
        value = getattr(S, name)
        if name.startswith("DEFAULT_") and name != "DEFAULT_ASSUMED":
            note = value.note() if "task_id" not in value.note.__code__.co_varnames[1:2] else value.note("T-0")
            assert note["label"] == "DEFAULT_ASSUMED" and note["decision_ids"] and all(note["decision_ids"])


def test_every_python_file_parses_with_python_310_syntax():
    for path in [p for p in own_files() if p.suffix == ".py"]:
        ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 10))


def test_pyproject_holds_only_name_version_and_dependencies():
    import sys

    if sys.version_info < (3, 11):
        return
    import tomllib

    data = tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    assert set(project) == {"name", "version", "dependencies"} and project["name"] == "genoarch-routing-ext" and project["version"] == "0.1.0"
    assert set(data) == {"project"}
