"""The core package imports only the standard library and numpy (ENG-005, pipeline P09).

core/genoarch_core is the part that runs in a browser-equivalent form and in every environment; a new import there is a
review tier 1 decision (a new runtime dependency), so it must show up as a failing test, not as a surprise in production.
"""
from __future__ import annotations

import ast
import re
import sys

from guard_support import ROOT

CORE = ROOT / "core"
ALLOWED_THIRD_PARTY = {"numpy"}
OWN_PACKAGES = {"genoarch_core"}


def imported_modules(source: str) -> set[str]:
    """Top-level names of every absolute import in the source, wherever it sits (module level, function, try block)."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found


def disallowed(source: str) -> list[str]:
    allowed = set(sys.stdlib_module_names) | ALLOWED_THIRD_PARTY | OWN_PACKAGES | {"__future__"}
    return sorted(imported_modules(source) - allowed)


def test_core_modules_import_only_the_standard_library_and_numpy():
    files = sorted(CORE.rglob("*.py"))
    assert len(files) >= 5, "core/ lost its modules?"
    bad = {p.relative_to(ROOT).as_posix(): disallowed(p.read_text(encoding="utf-8")) for p in files if disallowed(p.read_text(encoding="utf-8"))}
    assert bad == {}


def test_the_package_declares_numpy_as_its_only_runtime_dependency():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    declared = ast.literal_eval(re.search(r"^dependencies\s*=\s*(\[.*?\])", text, re.M | re.S).group(1))  # tomllib needs Python 3.11
    assert [re.split(r"[<>=~! ]", spec, maxsplit=1)[0].lower() for spec in declared] == ["numpy"]


def test_the_checker_flags_a_third_party_import_in_any_position():
    allowed = "import numpy as np\nfrom genoarch_core import engine\nimport json, re\nfrom .sibling import x\nfrom __future__ import annotations\n"
    assert disallowed(allowed) == []
    assert disallowed("import requests\n") == ["requests"]
    assert disallowed("from scipy.stats import norm\n") == ["scipy"]
    assert disallowed("def f():\n    import pandas as pd\n") == ["pandas"]
    assert disallowed("try:\n    import yaml\nexcept ImportError:\n    yaml = None\n") == ["yaml"]
    assert disallowed("import os.path, httpx.sync\n") == ["httpx"]
