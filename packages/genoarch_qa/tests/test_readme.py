"""The README stays true: its example runs and prints what it says, its command table matches the parser, and its numbers match the data."""
from __future__ import annotations

import contextlib
import io
import re
from pathlib import Path

import pytest
from genoarch_qa import cli
from genoarch_qa.abstain import load_map
from genoarch_qa.registry import load_registry

README = Path(__file__).resolve().parent.parent / "README.md"
TEXT = README.read_text(encoding="utf-8")
BLOCK = re.compile(r"```(\w+)\n(.*?)```", re.S)
WORDS = {"ten": 10, "twelve": 12}


def blocks():
    return [(m.group(1), m.group(2)) for m in BLOCK.finditer(TEXT)]


def test_the_example_prints_what_the_readme_says():
    found = blocks()
    pairs = [(found[i][1], found[i + 1][1]) for i in range(len(found) - 1) if found[i][0] == "python" and found[i + 1][0] == "text"]
    assert len(pairs) == 1
    code, expected = pairs[0]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(code, "README.md", "exec"), {"__name__": "__readme__"})
    assert out.getvalue() == expected


def test_the_command_table_lists_exactly_the_subcommands_of_the_parser():
    rows = re.findall(r"^\| `([a-z0-9-]+)[ `]", TEXT, re.M)
    parser = cli.build_parser()
    choices = next(a for a in parser._actions if a.dest == "command").choices
    assert sorted(rows) == sorted(choices)


def test_help_runs():
    with pytest.raises(SystemExit) as stop:
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["--help"])
    assert stop.value.code == 0


def test_the_registry_size_in_the_readme_is_right():
    assert int(re.search(r"holds (\d+) criteria", TEXT).group(1)) == len(load_registry().criteria)


def test_the_number_of_map_pairings_in_the_readme_is_right():
    word = re.search(r"the (\w+) pairings a source gives", TEXT).group(1)
    assert WORDS[word] == len(load_map().entries)


def test_the_bindings_listed_in_the_readme_exist_in_the_registry_and_are_counted_right():
    found = re.search(r"(\w+) criteria have a binding \(([^)]*)\)", TEXT)
    ids = [part.strip() for part in found.group(2).split(",")]
    assert WORDS[found.group(1).lower()] == len(ids) == len(set(ids))
    known = load_registry().by_id()
    assert all(i in known and known[i].test_exists for i in ids)


def test_the_four_readings_are_listed_and_match_the_rules_module():
    from genoarch_qa import rules
    section = TEXT.split("these four choices", 1)[1].split("The engine also", 1)[0]
    assert len(re.findall(r"^[1-4]\. ", section, re.M)) == 4
    assert len(re.findall(r"^[1-4]\. ", rules.__doc__, re.M)) == 4


def test_the_limits_the_brief_requires_are_stated():
    limits = TEXT.split("## What this does not do", 1)[1]
    for phrase in ("No CI wiring", "No live canaries", "No T2 or T3 fetching", "No SBOM, no signing, no Zenodo deposit"):
        assert phrase in limits


def test_the_environment_switches_named_in_the_readme_are_the_ones_the_tests_read():
    here = Path(__file__).resolve().parent
    assert "GENOARCH_QA_REGEN" in (here / "test_golden_files.py").read_text(encoding="utf-8")
    assert "GENOARCH_SPEC_DIR" in (here.parent / "conftest.py").read_text(encoding="utf-8")


def test_the_readme_has_no_email_address_no_emoji_and_no_home_path():
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}", TEXT)
    assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]", TEXT)
    assert "/home/" not in TEXT


def test_the_readme_says_research_use_only_and_synthetic():
    assert "Research use only" in TEXT and "every fixture is invented" in TEXT
