"""The project table says in one line what the package is, like the other packages of its group (VER23-025)."""

import pytest

from ._support import PKG


def test_the_project_table_has_a_one_line_description_that_says_research_use_only():
    tomllib = pytest.importorskip("tomllib")  # Python 3.11 and later; the package itself supports 3.10
    project = tomllib.loads((PKG / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    description = project.get("description", "")
    assert description.strip() and "\n" not in description and len(description) <= 400
    assert "research use only" in description.lower()
