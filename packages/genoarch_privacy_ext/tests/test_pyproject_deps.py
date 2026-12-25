"""VER19-008: the pyproject of genoarch_privacy_ext names every sibling distribution that its source imports.

A sibling import that pyproject does not declare works inside the repository (conftest.py puts the sibling on sys.path) and fails after an install.
The check reads the declared names with a regular expression because `tomllib` needs Python 3.11 and the package supports 3.10.
"""

import ast
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
OWN = "genoarch_privacy_ext"


def declared_distributions():
    text = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^dependencies\s*=\s*(\[.*?\])", text, re.M | re.S)
    assert block is not None, "no dependencies list"
    return {re.split(r"[<>=~! ]", spec, maxsplit=1)[0].lower().replace("-", "_") for spec in ast.literal_eval(block.group(1))}


def modules_imported_by(node):
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        return [node.module]
    return []


def imported_siblings():
    found = set()
    for path in sorted((PACKAGE / OWN).rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            found |= {name.split(".")[0] for name in modules_imported_by(node) if name.startswith("genoarch_")}
    return found - {OWN}


def test_every_sibling_the_source_imports_is_declared():
    imported = imported_siblings()
    assert imported, "the scan found no sibling import: the check is broken"
    assert sorted(imported - declared_distributions()) == []


def test_the_declared_siblings_are_the_expected_ones_and_pydantic_stays():
    declared = declared_distributions()
    assert "pydantic" in declared
    assert {name for name in declared if name.startswith("genoarch_")} == {"genoarch_gov", "genoarch_privacy", "genoarch_prov", "genoarch_variants"}


def test_the_readme_no_longer_says_that_pydantic_is_the_only_dependency():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    assert "the only dependency" not in readme
    assert all(name in readme for name in ("genoarch-privacy", "genoarch-gov", "genoarch-prov", "genoarch-variants"))
