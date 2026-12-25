"""IMP84 steward tests: each test is named after the review finding it makes permanent (see the commit message of its fix for the run on the base tree).

SYNTHETIC data only: nothing here is a real person's data.
"""

from __future__ import annotations

import ast
from pathlib import Path

from ._helpers import EXAMPLES, PACKAGE_DIR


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
