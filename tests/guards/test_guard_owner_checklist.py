"""scripts/owner_settings_checklist.py only prints, lists the owner-only console steps of ENG-003, and carries no address or identifier."""
from __future__ import annotations

import ast
import importlib.util
import re
import subprocess
import sys

import pytest
from guard_support import ROOT

SCRIPT = ROOT / "scripts" / "owner_settings_checklist.py"
ALLOWED_IMPORTS = {"__future__", "argparse", "sys", "dataclasses"}
FORBIDDEN_CALLS = {"open", "exec", "eval", "compile", "__import__", "input", "system", "popen", "run", "Popen", "call", "write_text", "write_bytes", "mkdir",
                   "unlink", "remove", "rename", "urlopen", "connect", "send"}
PUBLIC_ADDRESSES = ("ilkimaydar" + ".github.io", "genoarch" + ".ai")


@pytest.fixture(scope="module")
def checklist():
    spec = importlib.util.spec_from_file_location("owner_settings_checklist", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_script_imports_nothing_that_could_reach_the_network_or_the_disk():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported <= ALLOWED_IMPORTS, sorted(imported - ALLOWED_IMPORTS)
    calls = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            calls.add(func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else "")
    assert calls & FORBIDDEN_CALLS == set()


def test_running_the_script_prints_the_checklist_and_exits_zero(checklist):
    run = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, cwd=ROOT)
    assert run.returncode == 0 and run.stderr == ""
    assert run.stdout == checklist.render_text()
    md = subprocess.run([sys.executable, str(SCRIPT), "--markdown"], capture_output=True, text=True, cwd=ROOT)
    assert md.returncode == 0 and md.stdout == checklist.render_markdown()
    assert md.stdout.count("| [ ] |") == len(checklist.STEPS)


def test_every_owner_step_of_eng_003_is_listed_with_what_it_protects(checklist):
    text = checklist.render_text().lower()
    for needle in ("two-factor", "push protection", "dependabot", "branch ruleset", "read-only", "code owners", "separate identity",
                   "private vulnerability reporting", "pages source", "custom domain", "release tag"):
        assert needle in text, needle
    for step in checklist.STEPS:
        assert re.fullmatch(r"(?:OS|ENG)-\d{3}", step.ident), step.ident
        assert step.title and step.where and step.protects and step.needed_by
        assert step.status in ("VERIFIED", "UNVERIFIED", "n/a")
    assert {"OS-052", "OS-053", "OS-054", "OS-055", "OS-057", "OS-058", "OS-060"} <= {s.ident for s in checklist.STEPS}


def test_the_checklist_holds_no_address_email_token_or_emoji(checklist):
    for text in (checklist.render_text(), checklist.render_markdown(), SCRIPT.read_text(encoding="utf-8")):
        for address in PUBLIC_ADDRESSES:
            assert address not in text
        assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b", text)
        assert not re.search("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]", text)
