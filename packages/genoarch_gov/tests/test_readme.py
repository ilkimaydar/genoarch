"""The README: its worked example runs and prints what it says, and the sections the brief requires are there and say what the code does."""

from __future__ import annotations

import contextlib
import io
import re
from pathlib import Path

import genoarch_gov as gov
import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def block(language: str, index: int = 0) -> str:
    blocks = re.findall(r"```%s\n(.*?)```" % language, README, re.DOTALL)
    return blocks[index]


def section(title: str) -> str:
    match = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(title), README, re.DOTALL | re.MULTILINE)
    assert match is not None, title
    return match.group(1)


def test_the_worked_example_runs_and_prints_exactly_the_expected_output(monkeypatch):
    monkeypatch.chdir(PACKAGE_DIR)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(block("python"), "README.md", "exec"), {"__name__": "readme_example"})
    expected = block("text", 0)
    assert out.getvalue() == expected


def test_the_worked_example_only_uses_names_the_package_exports():
    code = block("python")
    for name in re.findall(r"\bgov\.([A-Za-z_]+)", code):
        assert name in gov.__all__, name


def test_the_readme_says_what_the_package_does_not_do():
    text = section("What this does not do")
    for phrase in ("attestation service", "user interface", "database table", "legal determination", "not legal advice", "access register", "key management"):
        assert phrase in text, phrase
    assert text.count("\n- ") >= 6


def test_the_decision_table_has_one_row_per_owner_decision_and_the_status_string():
    text = section("Owner decisions")
    rows = [line for line in text.splitlines() if line.startswith("| D-SF1-")]
    assert [row.split("|")[1].strip() for row in rows] == ["D-SF1-%d" % n for n in range(1, 9)]
    assert "RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED" in text and "not decided" in text
    assert gov.D_SF1_3.value in text and "non_commercial_org" in text


def test_the_duo_section_states_the_attribution_and_what_is_unverified():
    text = section("DUO use limits")
    for phrase in ("CC BY 4.0", "UNVERIFIED", "OLS4", "DUO:00000044", "not a compliance tool", "PINNED_TABLE_SHA256", "release 2021-02-23"):
        assert phrase in text, phrase
    assert gov.PINNED_RELEASE == "2021-02-23" and "23 terms" in text and len(gov.GATE_TABLE) == 23


def test_the_guard_section_lists_the_blind_spots_and_the_allow_comment_syntax():
    text = section("The egress-call guard")
    assert "# gov-guard: allow <reason>" in text and "not a security boundary" in text
    assert text.count("\n- ") >= 7
    for phrase in ("instance", "computed name", "control flow", "same function", "spoof", "excluded"):
        assert phrase in text, phrase


def test_the_readme_names_the_branch_it_depends_on_and_the_syntax_floor():
    assert "impl-imp01-2026-12-23" in README and "Python 3.10 or later" in README and "genoarch_schema" in README


def test_the_readme_has_no_test_count_that_could_go_stale_except_the_original_harness_rows():
    numbers = re.findall(r"\b(\d+) (?:tests|passed|checks)\b", README)
    assert set(numbers) <= {"126"}


@pytest.mark.parametrize(
    "name", ["check", "check_amendment", "project", "GovernanceLog", "verify_chain", "sign_operator_profile", "decision_table", "GATE_TABLE"]
)
def test_the_api_table_names_exported_things_only(name):
    assert name in gov.__all__ and name in section("Public API")
