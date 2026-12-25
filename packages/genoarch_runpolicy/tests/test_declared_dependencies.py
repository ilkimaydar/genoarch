"""VER15-10: the dependencies of pyproject.toml name every sibling package that the library imports, so that an install of this package alone can import it.

The check reads the source with `ast` (module level, inside functions and in optional adapters alike) and the `dependencies` list with a regular
expression (the `tomllib` module is not in Python 3.10). The names are in-repository packages, not PyPI projects.
"""

import ast
import re
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SOURCE_DIR = PACKAGE_DIR / "genoarch_runpolicy"
OWN_NAME = "genoarch_runpolicy"
EXPECTED = {"genoarch_dag", "genoarch_interop", "genoarch_prov", "genoarch_resources", "genoarch_schema"}


def imported_siblings() -> set:
    """The `genoarch_*` packages other than this one that any source file of the library imports."""
    found = set()
    for path in sorted(SOURCE_DIR.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            found.update(name.split(".")[0] for name in names if name.startswith("genoarch_") and name.split(".")[0] != OWN_NAME)
    return found


def declared_dependencies() -> set:
    """The names in the `dependencies` list of pyproject.toml, with hyphens read as underscores and version bounds dropped."""
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r"^dependencies\s*=\s*\[(.*?)\]", text, re.DOTALL | re.MULTILINE)
    assert match is not None, "no dependencies list"
    return {re.split(r"[<>=!~ ;\[]", item)[0].replace("-", "_") for item in re.findall(r'"([^"]+)"', match.group(1))}


def test_the_library_imports_exactly_the_siblings_the_finding_counted():
    assert imported_siblings() == EXPECTED


def test_every_imported_sibling_is_a_declared_dependency():
    assert imported_siblings() - declared_dependencies() == set()
