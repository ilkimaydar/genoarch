"""IMP84 steward tests: each test is named after the review finding it makes permanent (see the commit message of its fix for the run on the base tree).

SYNTHETIC data only: nothing here is a real person's data.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from genoarch_evidence import assess

from ._helpers import EXAMPLES, PACKAGE_DIR, make_input, variant


# ---- VER12-021: type hints on the public functions of the package and of its example script --------------------------------------------------------
def _unhinted_public_functions(path: Path) -> list[str]:
    """`file:function` for each public module-level function or method (not a nested one) with a parameter or a return value that has no annotation."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    nodes: list[ast.AST] = list(tree.body)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            nodes.extend(node.body)
    found = []
    for node in nodes:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name.startswith("_"):
            continue
        args = node.args
        params = [*args.posonlyargs, *args.args, *args.kwonlyargs, *[a for a in (args.vararg, args.kwarg) if a is not None]]
        if node.returns is None or any(a.annotation is None for a in params if a.arg not in ("self", "cls")):
            found.append(f"{path.name}:{node.name}")
    return found


def _public_function_count(path: Path) -> int:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    nodes: list[ast.AST] = list(tree.body)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            nodes.extend(node.body)
    return sum(1 for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_"))


def test_ver12_021_every_public_function_of_the_package_and_its_example_script_has_type_hints():
    files = sorted((PACKAGE_DIR / "genoarch_evidence").glob("*.py")) + [EXAMPLES / "make_cases.py"]
    assert sum(_public_function_count(p) for p in files) >= 60  # the scan is not empty (the review counted 66)
    assert [name for p in files for name in _unhinted_public_functions(p)] == []


# ---- VER12-022: the free text of the three HGVS fields is data and stays in one output field ----------------------------------------------------------
def _paths_holding(node: Any, needle: str, path: str = "$") -> list[str]:
    """Every path of a nested structure of dicts and lists at which a string holds `needle` (keys included)."""
    if isinstance(node, str):
        return [path] if needle in node else []
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            found += _paths_holding(key, needle, f"{path}.<key>")
            found += _paths_holding(value, needle, f"{path}.{key}")
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            found += _paths_holding(value, needle, f"{path}[{index}]")
    return found


def test_ver12_022_free_text_in_the_hgvs_fields_stays_in_variants_hgvs_and_the_readme_calls_it_data():
    typed = "free text typed by the caller"
    out = assess(make_input([variant(hgvsc=typed + " c", hgvsp=typed + " p", mane_select=typed + " t", scores={})]))
    assert sorted(_paths_holding(out, typed)) == ["$.variants[0].hgvs.c", "$.variants[0].hgvs.p", "$.variants[0].hgvs.transcript"]
    readme = " ".join((PACKAGE_DIR / "README.md").read_text(encoding="utf-8").split())
    assert "`vep.hgvsc`, `vep.hgvsp` and `vep.mane_select` is data" in readme
    assert "never as prose or as a message" in readme
