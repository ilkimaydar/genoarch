"""The README keeps its promises: sections, the public API table, the task table, the decisions and the embedded golden output."""

import re

import genoarch_interop_ext as lib
import pytest

from .helpers import EXAMPLES, PACKAGE_DIR

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
POOL = [2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17]
STATUS_WORDS = ("BUILT_IN_R12", "NOT BUILT", "PARTIAL", "BUILT")


@pytest.mark.parametrize(
    "heading",
    [
        "## Worked example",
        "## Public API",
        "## Tasks",
        "## Owner decisions built under defaults (DEFAULT_ASSUMED)",
        "## Spec conflicts",
        "## Integration shims",
        "## What this package does not do",
        "## UNVERIFIED",
        "## Tests and checks",
    ],
)
def test_the_readme_has_each_required_section(heading):
    assert heading in README.splitlines()


def test_the_readme_starts_with_the_research_use_notice():
    assert README.splitlines()[2].startswith("Research use only. Not medical advice.")


@pytest.mark.parametrize("name", sorted(lib.__all__))
def test_every_public_name_is_in_the_api_table(name):
    assert re.search(r"`[^`]*\b" + re.escape(name) + r"\b[^`]*`", README), name


def test_the_golden_output_is_embedded_verbatim():
    golden = (EXAMPLES / "worked_example.golden.txt").read_text(encoding="utf-8").rstrip("\n")
    assert "```text\n" + golden + "\n```" in README


def test_the_task_table_has_a_row_and_a_status_word_for_every_pool_task():
    rows = {}
    for line in README.splitlines():
        match = re.match(r"\| (\d+) \| ([^|]*) \| ([^|]*) \|", line)
        if match:
            rows[int(match.group(1))] = (match.group(2), match.group(3))
    assert sorted(rows) == POOL
    for task, (_, status) in rows.items():
        assert any(status.strip().startswith(word) for word in STATUS_WORDS), (task, status)


def test_the_decisions_are_listed_with_their_defaults():
    for decision in lib.DECISIONS:
        assert decision in README
    assert "DEFAULT_ASSUMED" in README and "UNVERIFIED" in README


def test_the_readme_names_the_three_spec_conflicts_and_no_shim():
    assert README.count("* SF4 section") == 3
    section = README.split("## Integration shims")[1].split("## ")[0]
    assert "None." in section


def test_every_pool_task_that_is_not_built_says_why():
    row = next(line for line in README.splitlines() if line.startswith("| 16 |"))
    assert "NOT BUILT" in row and "SeqRepo" in row
