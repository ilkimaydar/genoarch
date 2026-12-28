"""The README stays true: its worked example runs and prints what it shows, and it names every module, command and switch."""
import re
from pathlib import Path

import genoarch_intake
import pytest

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
README = (PACKAGE_ROOT / "README.md").read_text(encoding="utf-8")
MODULES = ("expr", "table", "engine", "equivalence", "synth", "bridge", "corpus", "ledger", "priors", "handoff", "onset")


def fenced(language):
    return re.findall(rf"```{language}\n(.*?)```", README, re.DOTALL)


def test_the_worked_example_runs_from_the_package_folder_and_prints_what_the_readme_shows(monkeypatch, capsys):
    monkeypatch.chdir(PACKAGE_ROOT)
    code, shown = fenced("python")[0], fenced("text")[0]
    exec(compile(code, "README.md", "exec"), {"__name__": "readme_example"})  # the README's own example, run on purpose
    assert capsys.readouterr().out == shown


def test_the_example_reads_a_synthetic_file():
    fixture = PACKAGE_ROOT / "tests/fixtures/s19_reference/example_incomplete.input.json"
    assert "SYNTHETIC" in fenced("python")[0] and "SYNTHETIC" in fixture.read_text(encoding="utf-8")


@pytest.mark.parametrize("module", MODULES)
def test_the_readme_has_a_row_for_each_module_and_the_module_exists(module):
    assert re.search(rf"^\| `{module}` \|", README, re.MULTILINE), module
    assert (PACKAGE_ROOT / "genoarch_intake" / f"{module}.py").is_file()


def test_every_module_file_of_the_package_is_in_the_readme_table():
    files = {p.stem for p in (PACKAGE_ROOT / "genoarch_intake").glob("*.py") if not p.stem.startswith("_")}
    assert files == set(MODULES)


@pytest.mark.parametrize("name", genoarch_intake.__all__)
def test_the_readme_names_every_exported_name(name):
    assert name == "__version__" or re.search(rf"\b{re.escape(name)}\b", README), f"{name} is not in the README"


def test_the_readme_lists_each_environment_switch_the_package_and_its_tests_read():
    switches = set()
    for path in [PACKAGE_ROOT / "conftest.py", *sorted((PACKAGE_ROOT / "tests").glob("*.py")), *sorted((PACKAGE_ROOT / "genoarch_intake").glob("*.py"))]:
        switches |= set(re.findall(r"GENOARCH_[A-Z_]+", path.read_text(encoding="utf-8")))
    assert switches and all(switch in README for switch in switches), switches


def test_the_readme_has_the_required_sections_and_says_what_it_does_not_do():
    for heading in ("## Run it", "## What is in it", "## What this does not do", "## UNVERIFIED and owner decisions", "## Packages"):
        assert heading in README
    section = README.split("## What this does not do")[1].split("## UNVERIFIED")[0]
    for phrase in ("clinical judgement", "no browser form", "no Phenopacket exporter", "no tracker edits"):
        assert phrase in section


def test_the_readme_has_no_emoji_no_link_to_a_service_and_no_address():
    assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", README)
    assert "http" not in README and chr(64) not in README
