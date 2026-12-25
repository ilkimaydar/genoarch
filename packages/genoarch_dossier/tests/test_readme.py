"""The README stays true: its worked example runs and prints what it shows, and it names every export, rule, section, exit code and example file."""

import re
from pathlib import Path

import genoarch_dossier
import pytest
from genoarch_dossier import constants as C
from genoarch_dossier import wording
from genoarch_dossier.cli import main

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
README = (PACKAGE_ROOT / "README.md").read_text(encoding="utf-8")


def fenced(language):
    return re.findall(rf"```{language}\n(.*?)```", README, re.DOTALL)


def test_the_worked_example_runs_from_the_package_folder_and_prints_what_the_readme_shows(monkeypatch, capsys):
    monkeypatch.chdir(PACKAGE_ROOT)
    code, shown = fenced("python")[0], fenced("text")[1]
    exec(compile(code, "README.md", "exec"), {"__name__": "readme_example"})  # the README's own example, run on purpose
    assert capsys.readouterr().out == shown


def test_the_command_line_examples_in_the_readme_run(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(PACKAGE_ROOT)
    lines = [line for line in fenced("bash")[0].split("\n") if line.startswith("python -m genoarch_dossier")]
    assert len(lines) == 2
    for line in lines:
        args = line.split()[3:]
        args = [str(tmp_path / "out") if arg == "out" else arg for arg in args]
        assert main(args) == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["dossier.html", "dossier.md"]
    assert "ok:" in capsys.readouterr().out


@pytest.mark.parametrize("name", genoarch_dossier.__all__)
def test_the_readme_names_every_exported_name(name):
    assert name == "__version__" or re.search(rf"\b{re.escape(name)}\b", README), f"{name} is not in the README"


def test_the_readme_names_every_validation_rule_every_wording_rule_and_every_section():
    for number in range(1, 18):
        assert re.search(rf"^\| V{number:02d} \|", README, re.MULTILINE), number
    for rule in wording.load_rules().rules:
        assert rule.id in README, rule.id
    for _, title, _ in C.SECTIONS:
        assert title in README, title


def test_the_readme_table_of_rule_families_matches_the_rules_table():
    table = dict(re.findall(r"^\| ([a-z_]+) \| ([a-z_, ]+) \|$", README, re.MULTILINE))
    expected = {}
    for rule in wording.load_rules().rules:
        expected.setdefault(rule.family, []).append(rule.id)
    assert {family: ids.split(", ") for family, ids in table.items() if family in expected} == expected


def test_the_readme_lists_every_exit_code_and_every_state_mapping():
    for code in range(7):
        assert re.search(rf"^\| {code} \|", README, re.MULTILINE), code
    for upstream, state in C.UPSTREAM_STATUS.items():
        assert upstream in README and state in README


def test_the_readme_names_every_example_and_golden_file_family_and_the_network_switch():
    for name in ("full_reported", "abstained_ranking", "denied_stage"):
        assert (PACKAGE_ROOT / "examples" / f"{name}.input.json").exists() and f"examples/{name}.input.json" in README
    assert (PACKAGE_ROOT / "tests" / "golden").is_dir() and "tests/golden/" in README and "GENOARCH_ALLOW_NETWORK" in README


def test_the_readme_has_the_required_sections_and_no_emoji():
    for heading in (
        "## What a dossier is not",
        "## What this package does not do",
        "## UNVERIFIED and owner decisions",
        "## Quick start",
        "## Local types and IMP01",
    ):
        assert heading in README, heading
    assert not re.search("[\U0001f300-\U0001faff\u2600-\u27bf]", README)
    assert "SYNTHETIC" in README and "Research use only" in README


def test_the_readme_owner_decisions_are_the_ones_the_package_documents():
    assert set(re.findall(r"D-IMP07-\d", README)) == {f"D-IMP07-{n}" for n in range(1, 7)}
