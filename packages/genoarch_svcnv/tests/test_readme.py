"""The README's printed output, status table and API table match the code."""

import re

import genoarch_svcnv
from genoarch_svcnv.example import run_example, summary_lines

from ._helpers import PACKAGE_DIR, bundle

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def block(name: str) -> list:
    match = re.search(r"<!-- BEGIN " + name + r" -->\n```\n(.*?)\n```\n<!-- END " + name + " -->", README, re.S)
    assert match, name
    return match.group(1).split("\n")


def test_worked_example_block_equals_the_program_output():
    assert block("worked-example-summary") == summary_lines(run_example(bundle()))


def test_backlog_table_lists_every_task_once_with_a_known_status():
    rows = re.findall(r"^\| (S20-\d\d) \| (BUILT|PARTIAL|NOT BUILT) \| (.+) \|$", README, re.M)
    assert [r[0] for r in rows] == [f"S20-{n:02d}" for n in range(1, 17)] and all(r[2].strip() for r in rows)


def test_every_public_name_is_in_the_api_table():
    table = README.split("## Public API")[1].split("## Stages")[0]
    missing = [n for n in genoarch_svcnv.__all__ if n not in table and n != "__version__"]
    assert missing == [] and "__version__" in table


def test_the_readme_carries_the_scope_labels():
    head = README[:700]
    assert "Research use only" in head or "research use only" in head.lower()
    assert "SYNTHETIC" in head and "not a diagnosis" in head
    for section in ("## Integration shims", "## Spec conflicts", "## UNVERIFIED", "## Decisions for the owner", "## What this does not do"):
        assert section in README
