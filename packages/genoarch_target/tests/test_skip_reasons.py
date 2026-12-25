"""A skip must say why: a missing optional library may not turn a check into a silent skip (VER16-28)."""

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def _importorskip_calls(path: Path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "importorskip":
            yield node


def _has_reason(call: ast.Call) -> bool:
    if len(call.args) >= 3:  # the third positional argument of pytest.importorskip is the reason
        return True
    return any(k.arg == "reason" and isinstance(k.value, ast.Constant) and isinstance(k.value.value, str) and k.value.value.strip() for k in call.keywords)


def test_every_importorskip_in_the_tests_of_this_package_gives_a_reason():
    bare = [f"{path.name}:{call.lineno}" for path in sorted(TESTS.glob("test_*.py")) for call in _importorskip_calls(path) if not _has_reason(call)]
    assert bare == []


def test_the_scan_finds_the_optional_libraries_the_tests_rely_on():
    """The scan is not vacuous: the two optional libraries are imported through importorskip somewhere in this package."""
    calls = [call for path in TESTS.glob("test_*.py") for call in _importorskip_calls(path)]
    named = {call.args[0].value for call in calls if call.args and isinstance(call.args[0], ast.Constant)}
    assert {"jsonschema", "hypothesis"} <= named
