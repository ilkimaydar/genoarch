"""VER12-019: where the package names a predictor it says "listed", never "recommended", and no string it can emit says "recommended". SYNTHETIC data only.

The scope-guard vocabulary of the project prefers "listed": a tool name beside the word "recommended" reads as advice, and this package gives none.
"""

import ast

import pytest
from genoarch_mito_validity import validate_form

from ._helpers import GOLDEN, PACKAGE_DIR

SOURCES = sorted((PACKAGE_DIR / "genoarch_mito_validity").glob("*.py"))


def emittable_strings(path):
    """Every string constant of a module that is not a docstring (an f-string contributes its fixed parts), with its line number."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docstrings.add(id(first.value))
    constants = [node for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    return [(node.lineno, node.value) for node in constants if id(node) not in docstrings]


def test_the_predictor_messages_say_listed():
    assert validate_form("PP3", {"predictor": "MitoTIP"}, "protein") == ["the listed predictor for a protein variant is APOGEE"]
    assert validate_form("BP4", {"predictor": "MitoTIP"}, "tRNA") == []  # the listed predictor for a tRNA variant is the one entered
    assert validate_form("BP4", {"predictor": "APOGEE"}, None) == ["no predictor is listed for locus unknown (BP4 stays unscored)"]
    assert validate_form("PP3", {"predictor": "APOGEE"}, "rRNA") == ["no predictor is listed for locus rRNA (PP3 stays unscored)"]


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_no_string_the_package_can_emit_says_recommended(path):
    assert [(line, text) for line, text in emittable_strings(path) if "recommend" in text.lower()] == []


def test_the_scan_sees_f_string_parts_and_skips_docstrings(tmp_path):
    sample = tmp_path / "sample.py"
    sample.write_text('"""A docstring that says recommended."""\nx = f"the recommended thing {1}"\ny = "fine"\n', encoding="utf-8")
    assert [text for _, text in emittable_strings(sample) if "recommend" in text] == ["the recommended thing "]


def test_the_golden_example_output_does_not_say_recommended():
    assert "recommend" not in GOLDEN.read_text(encoding="utf-8").lower()
