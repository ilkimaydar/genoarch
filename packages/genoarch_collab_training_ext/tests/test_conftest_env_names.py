"""The docstring of conftest.py names only environment variables that code reads (VER24-IMP81-010).

A stale sentence said that tests skip unless GENOARCH_SPEC_DIR is set, while no test in the package reads it and the README says that no environment
variable is needed.
"""

import ast
import re

from ._helpers import PACKAGE_DIR

ENV_NAME = re.compile(r"GENOARCH_[A-Z0-9_]+")


def docstring_names(source: str) -> set[str]:
    """The GENOARCH_* names that the module docstring of a source text mentions."""
    return set(ENV_NAME.findall(ast.get_docstring(ast.parse(source), clean=False) or ""))


def names_read_by_code(source: str) -> set[str]:
    """The GENOARCH_* names that appear in a string constant outside the module docstring, which is how `os.environ.get(...)` receives a name."""
    tree = ast.parse(source)
    first = tree.body[0].value if tree.body and isinstance(tree.body[0], ast.Expr) else None
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node is not first:
            found.update(ENV_NAME.findall(node.value))
    return found


def test_the_conftest_docstring_names_no_environment_variable_that_nothing_reads():
    source = (PACKAGE_DIR / "conftest.py").read_text(encoding="utf-8")
    own = "test_conftest_env_names.py"
    others = [path for path in sorted((PACKAGE_DIR / "tests").glob("test_*.py")) if path.name != own]
    readers = [source] + [path.read_text(encoding="utf-8") for path in others]
    read = set().union(*(names_read_by_code(text) for text in readers))
    assert docstring_names(source) - read == set()
    assert "GENOARCH_ALLOW_NETWORK" in docstring_names(source) & read  # the one variable the setup does read stays named


def test_the_check_finds_a_stale_sentence_in_a_constructed_docstring():
    stale = '"""Setup.\n\n* Tests skip unless GENOARCH_SPEC_DIR names a folder.\n"""\nimport os\nos.environ.get("GENOARCH_ALLOW_NETWORK")\n'
    assert docstring_names(stale) == {"GENOARCH_SPEC_DIR"}
    assert names_read_by_code(stale) == {"GENOARCH_ALLOW_NETWORK"}
    assert docstring_names(stale) - names_read_by_code(stale) == {"GENOARCH_SPEC_DIR"}
