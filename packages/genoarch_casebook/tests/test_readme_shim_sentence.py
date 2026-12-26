"""The first sentence under "Integration shims" of the README (VER29C-001): every package it names exists, none is imported by this package, and a package named
as holding a store defines a store class. The sentence once named genoarch_dossier (the Step 17 renderer, which defines no store) for the dossier store."""

from __future__ import annotations

import ast
import re

from .helpers import PACKAGE_DIR

PACKAGES = PACKAGE_DIR.parent
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def _named_items() -> list[tuple[str, str]]:
    paragraph = README.split("## Integration shims", 1)[1].split("\n\n", 2)[1]
    inside = " ".join(paragraph.split()).split("(", 1)[1].split("), but", 1)[0]
    return re.findall(r"`(genoarch_[a-z0-9_]+)` for (.+?)(?=, `genoarch_| and `genoarch_|$)", inside)


def _source(package: str) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted((PACKAGES / package / package).glob("*.py")))


def test_the_sentence_names_the_three_stage_packages_that_exist_and_nothing_else():
    items = _named_items()
    assert sorted(package for package, _ in items) == ["genoarch_phenotyping", "genoarch_report", "genoarch_training"]
    assert all((PACKAGES / package).is_dir() for package, _ in items)


def test_this_package_imports_none_of_the_packages_the_sentence_names():
    imported: set[str] = set()
    for path in sorted((PACKAGE_DIR / "genoarch_casebook").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
    assert not {package for package, _ in _named_items()} & imported


def test_a_package_named_as_a_store_defines_a_store_class():
    for package, what in _named_items():
        if "store" in what.lower():
            assert re.search(r"^class \w*Store\b", _source(package), re.M), f"{package} is named for {what!r} but defines no store class"
