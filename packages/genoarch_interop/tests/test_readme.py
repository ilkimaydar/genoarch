"""The README: its example runs and prints what the README says, and it names every exported name, switch and limit."""

import contextlib
import io
import re
from pathlib import Path

import genoarch_interop as g
import pytest

PACKAGE = Path(__file__).resolve().parent.parent
README = (PACKAGE / "README.md").read_text(encoding="utf-8")
FENCES = re.findall(r"```(\w+)\n(.*?)\n```", README, re.S)


def fence(kind):
    return [body for name, body in FENCES if name == kind]


def test_the_readme_has_one_example_and_one_printed_output():
    assert len(fence("python")) == 1 and len(fence("text")) == 1


def test_the_example_runs_and_prints_exactly_what_the_readme_shows():
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        exec(compile(fence("python")[0], "README.md", "exec"), {"__name__": "__readme__"})
    assert buffer.getvalue().rstrip("\n") == fence("text")[0]


@pytest.mark.parametrize("name", sorted(n for n in g.__all__ if not n.startswith("__")))
def test_the_readme_names_every_exported_name(name):
    assert re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", README), name


def test_the_readme_lists_every_switch_the_package_reads():
    used = set()
    for path in PACKAGE.rglob("*.py"):
        if "__pycache__" not in path.parts and path.name != "test_readme.py":
            used.update(re.findall(r"GENOARCH_[A-Z_]+", path.read_text(encoding="utf-8")))
    assert used and [name for name in sorted(used) if name not in README] == []


@pytest.mark.parametrize("item", ["Beacon", "FHIR", "VRS", "RO-Crate", "OpenAPI", "HGVS validation against a service", "clinical interpretation"])
def test_the_not_built_list_names_the_items_the_brief_excludes(item):
    section = README.split("## What this does not do")[1].split("\n## ")[0]
    assert item.lower() in section.lower()


def test_the_readme_says_what_is_unverified_and_what_is_synthetic():
    assert "UNVERIFIED" in README and "SYNTHETIC" in README and "Research use only" in README


def test_the_five_shapes_are_all_in_the_table():
    for shape in g.SHAPES:
        assert f"`{shape}`" in README
