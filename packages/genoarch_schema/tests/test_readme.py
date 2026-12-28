"""The README stays true: its worked example runs and prints what it shows, and it names every export, rule, example and switch."""
import re
from pathlib import Path

import genoarch_schema
import pytest
from genoarch_schema.export import RULE_CATALOGUE
from genoarch_schema.intake import RULES

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
README = (PACKAGE_ROOT / "README.md").read_text(encoding="utf-8")


def fenced(language: str) -> list:
    return re.findall(rf"```{language}\n(.*?)```", README, re.DOTALL)


def test_the_worked_example_runs_from_the_package_folder_and_prints_what_the_readme_shows(monkeypatch, capsys):
    monkeypatch.chdir(PACKAGE_ROOT)
    code, shown = fenced("python")[0], fenced("text")[0]
    exec(compile(code, "README.md", "exec"), {"__name__": "readme_example"})  # the README's own example, run on purpose
    assert capsys.readouterr().out == shown


@pytest.mark.parametrize("name", genoarch_schema.__all__)
def test_the_readme_names_every_exported_name(name):
    assert name == "__version__" or re.search(rf"\b{re.escape(name)}\b", README), f"{name} is not in the README"


def test_the_readme_names_each_cs_in_st_and_ph_rule_and_the_rn_and_inv_ranges():
    for rule in RULE_CATALOGUE:
        if rule.startswith(("CS-", "IN-", "ST-", "PH-")):
            assert rule in README, rule
    assert "RN-01 to RN-11" in README and "INV-01 to INV-17" in README


def test_the_readme_table_of_triage_rules_matches_the_rule_table_in_the_code():
    pattern = r"^\| (R[0-9]{2}) \| ([A-Z_0-9]+) \| (BLOCKING|LIMITING|ADVISORY) \|"
    rows = {rule: (code, severity) for rule, code, severity in re.findall(pattern, README, re.MULTILINE)}
    assert sorted(rows) == sorted(RULES)
    assert {rule: rows[rule] for rule in RULES} == {rule: (RULES[rule][0], RULES[rule][1]) for rule in RULES}


def test_the_readme_lists_every_example_file_family_and_every_environment_switch_the_package_reads():
    for example in ("01_complete", "02_sparse", "03_conflicting_terms", "04_missing_governance_reference", "05_prior_negative_exome"):
        assert (PACKAGE_ROOT / "examples" / f"{example}.synthetic.json").exists() and example in README
    switches = set()
    for path in [PACKAGE_ROOT / "conftest.py", *sorted((PACKAGE_ROOT / "tests").glob("*.py"))]:
        switches |= set(re.findall(r"GENOARCH_[A-Z_]+", path.read_text(encoding="utf-8")))
    assert switches and all(switch in README for switch in switches), switches
    assert "32 files" in README and len(list((PACKAGE_ROOT / "examples" / "invalid").glob("*.json"))) == 32


def test_the_readme_has_a_what_this_does_not_do_section_and_no_emoji():
    assert "## What this does not do" in README and "## UNVERIFIED and owner decisions" in README
    assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", README)
