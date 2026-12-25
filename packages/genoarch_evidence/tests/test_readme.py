"""The README's worked example runs and prints what the README says; the README keeps the notice, the synthetic marker and clean wording."""

from __future__ import annotations

import contextlib
import io
import re

import genoarch_evidence as ge
from genoarch_evidence import wording

from ._helpers import PACKAGE_DIR

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def blocks(kind: str) -> list[str]:
    return re.findall(r"```" + kind + r"\n(.*?)```", README, re.S)


def test_the_worked_example_prints_what_the_readme_says(monkeypatch):
    section = README.split("## Worked example", 1)[1].split("## Public API", 1)[0]
    code = re.search(r"```python\n(.*?)```", section, re.S).group(1)
    expected = re.search(r"```text\n(.*?)```", section, re.S).group(1)
    monkeypatch.chdir(PACKAGE_DIR)
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        exec(compile(code, "README worked example", "exec"), {"__name__": "readme_example"})
    assert buffer.getvalue() == expected


def test_the_readme_holds_the_notice_word_for_word_and_the_synthetic_marker():
    flat = re.sub(r"\s+", " ", README.replace("**", ""))
    assert wording.RUO_NOTICE in flat
    assert "SYNTHETIC" in README


def test_the_readme_has_none_of_the_forbidden_wording_classes():
    assert wording.find_forbidden(README) == []


def test_every_name_in_the_api_table_is_exported():
    table = README.split("## Public API", 1)[1].split("## Rules in brief", 1)[0]
    names = set()
    for row in table.splitlines():
        if row.startswith("| `"):
            names.update(re.findall(r"`([A-Za-z_][A-Za-z_0-9]*)", row.split("|")[1]))
    assert {"assess", "S04Input", "EvidenceItem", "screen_user_evidence", "posterior", "fit_table", "to_stage_result", "RUO_NOTICE", "parse_ruleset"} <= names
    assert names <= set(ge.__all__), sorted(names - set(ge.__all__))


def test_the_readme_lists_the_integration_shims_and_the_extension_points():
    for needle in ("integration shim", "S03Variant", "Extension points", "4a/4c/4d", "4b/4e/4f/4g", "UNVERIFIED", "Spec conflicts"):
        assert needle in README, needle
