"""Which fields of `decisions.Settings` change an output (VER20-05). The README says one test per choice shows that another value changes the output; two
settings are never read by any code, and `lift_failure_max` is read but no test passed another value. Every case here is SYNTHETIC (invented counts)."""

from __future__ import annotations

import ast
import dataclasses
import re
from pathlib import Path

from genoarch_refdata_runtime_ext import Settings
from genoarch_refdata_runtime_ext.liftover import LiftRecord, build_report

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SOURCE_DIR = PACKAGE_DIR / "genoarch_refdata_runtime_ext"
# D-SF5-4 (row-date gate) and D-SF6-2 (credits as quota units) are stored and read by no code. Where they act is the owner's choice; they are not wired here.
RECORDED_NOT_CONSUMED = frozenset({"row_date_gate", "credits_are_quota_units"})
MARK = "recorded, not yet consumed"
ROUTE = {"route": "ucsc_chain", "src_build": "GRCh37", "dst_build": "GRCh38", "chain_sha256": None}


def _records(failed: int, total: int) -> list[LiftRecord]:
    return [LiftRecord("unmapped", False, None)] * failed + [LiftRecord("mapped", False, None)] * (total - failed)


def _fields_read_by_code() -> set[str]:
    """Every attribute name that some module of the package other than decisions.py reads or writes (docstrings and comments do not count)."""
    seen: set[str] = set()
    for path in sorted(SOURCE_DIR.glob("*.py")):
        if path.name != "decisions.py":
            seen |= {node.attr for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, ast.Attribute)}
    return seen


def test_another_lift_failure_max_changes_the_abstention():
    at_the_limit = _records(2, 100)  # 2 percent, the default limit
    assert build_report(at_the_limit, **ROUTE).abstain is False
    assert build_report(at_the_limit, settings=Settings(lift_failure_max=0.01), **ROUTE).abstain is True
    four_in_ten = _records(40, 100)
    assert build_report(four_in_ten, **ROUTE).abstain is True
    assert build_report(four_in_ten, settings=Settings(lift_failure_max=0.5), **ROUTE).abstain is False


def test_exactly_the_two_listed_settings_are_read_by_no_code():
    names = {f.name for f in dataclasses.fields(Settings)}
    assert RECORDED_NOT_CONSUMED <= names
    assert names - _fields_read_by_code() == RECORDED_NOT_CONSUMED, (
        "a setting gained or lost its reader: update RECORDED_NOT_CONSUMED here and the README table, and add a test that passes another value if it is read"
    )


def test_the_readme_marks_each_unread_setting_as_recorded_not_yet_consumed():
    lines = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8").splitlines()
    for name in sorted(RECORDED_NOT_CONSUMED):
        table_rows = [line for line in lines if line.startswith("|") and f"`{name}`" in line]
        assert len(table_rows) == 1 and MARK in table_rows[0]
    claim = [line for line in lines if re.search(r"One test per .*choice shows that another value changes the output", line)]
    assert claim and all("consumed" in line for line in claim)


def test_the_settings_source_marks_each_unread_setting_as_recorded_not_yet_consumed():
    source = (SOURCE_DIR / "decisions.py").read_text(encoding="utf-8").splitlines()
    for name in sorted(RECORDED_NOT_CONSUMED):
        field_lines = [line for line in source if line.startswith(f"    {name}:")]
        assert len(field_lines) == 1 and MARK in field_lines[0]
    docstring = source[: source.index('"""', 1)]
    assert MARK in " ".join(docstring)
