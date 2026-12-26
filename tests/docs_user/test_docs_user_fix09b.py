"""FIX09B: statements of docs/ARCHITECTURE.md and README.md checked against the tree by script.

Each test ties a clause of a package row to what the package source shows (an ast scan, no import of the package). No network, no clock, no planning folder.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
ARCHITECTURE = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
ROW = re.compile(r"^\| `packages/(genoarch_[a-z0-9_]+)/` \|(.*)\|$", re.M)


def imported_top_level_modules(package: str) -> set[str]:
    """The top-level module names that the source of a package imports (an ast scan of packages/<package>/<package>/**/*.py; tests and examples are
    not read)."""
    found: set[str] = set()
    for path in sorted((PACKAGES / package / package).rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return found


def third_party_imports(package: str) -> set[str]:
    names = imported_top_level_modules(package)
    return {name for name in names if name not in sys.stdlib_module_names and not name.startswith("genoarch_") and name != package}


def claimed_third_party(row: str):
    only = re.search(r"(\w+) is the only third-party import", row)
    if only:
        return {only.group(1)}
    listed = re.search(r"third-party imports are ((?:\w+, )*\w+(?: and \w+)?)", row)
    return set(re.split(r", | and ", listed.group(1))) if listed else None


def test_every_third_party_clause_of_an_architecture_row_equals_an_ast_scan_of_the_package():
    checked = []
    for package, row in ROW.findall(ARCHITECTURE):
        names = claimed_third_party(row)
        if names is not None:
            checked.append(package)
            assert names == third_party_imports(package), f"{package}: the row says {sorted(names)}, the source imports {sorted(third_party_imports(package))}"
    assert len(checked) >= 6, checked
