"""The worked example, its golden output, and the README (its API table and its sections stay true)."""

from __future__ import annotations

import json
import re
import subprocess
import sys

import genoarch_governance_ext as ext
import pytest
from genoarch_governance_ext import SYNTHETIC_NOTICE, walkthrough
from genoarch_governance_ext.examples_data import ExampleRefused, example_record, load_example

from tests._helpers import EXAMPLES, PACKAGE, read


def test_walkthrough_matches_the_golden_file_byte_for_byte():
    golden = read(EXAMPLES / "intake_to_purge.expected.txt")
    assert golden.splitlines()[0] == SYNTHETIC_NOTICE
    assert "\n".join(walkthrough.run()) + "\n" == golden  # the module test below runs it in a second process, which is the repeatability check


def test_walkthrough_runs_as_a_module_and_prints_the_same_text():
    command = [sys.executable, "-m", "genoarch_governance_ext.walkthrough"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120, cwd=PACKAGE, check=False, env={"PYTHONPATH": ":".join(sys.path), "PATH": ""})
    assert result.returncode == 0, result.stderr[-300:]
    assert result.stdout == read(EXAMPLES / "intake_to_purge.expected.txt")


def test_the_example_input_carries_the_notice_and_a_record_that_loads():
    data = load_example()
    assert data["synthetic_notice"] == SYNTHETIC_NOTICE and example_record()["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"


def test_an_example_without_the_notice_is_refused(tmp_path):
    path = tmp_path / "x.json"
    path.write_text(json.dumps({"record": {}}), encoding="utf-8")
    with pytest.raises(ExampleRefused):
        load_example(path)
    path.write_text(json.dumps([1]), encoding="utf-8")
    with pytest.raises(ExampleRefused):
        load_example(path)


README = read(PACKAGE / "README.md")


def test_readme_has_the_required_sections():
    for heading in (
        "## Run it",
        "## What is built",
        "## Public API",
        "## Worked example",
        "## Owner decisions",
        "## Spec conflicts",
        "## Integration shims",
        "## Limits and UNVERIFIED items",
    ):
        assert heading in README


def test_every_name_in_the_readme_api_table_is_exported():
    section = README.split("## Public API", 1)[1].split("## Worked example", 1)[0]
    first_cells = [line.split("|")[1] for line in section.splitlines() if line.startswith("| `")]
    names = {name for cell in first_cells for name in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", cell)}
    assert len(first_cells) >= 12 and len(names) >= 50
    missing = sorted(n for n in names if n not in ext.__all__)
    assert missing == []


def test_every_pool_task_appears_in_the_readme_table():
    table = README.split("## What is built", 1)[1].split("## Public API", 1)[0]
    for task in (
        "SF1 1",
        "SF1 2",
        "SF1 3",
        "SF1 4",
        "SF1 6",
        "SF1 8",
        "SF1 9",
        "SF1 11",
        "SF1 12",
        "SF1 13",
        "SF1 14",
        "SF1 15",
        "SF2 1",
        "SF2 5",
        "SF2 10",
        "SF2 17",
        "SF2 18",
    ):
        assert "| %s " % task in table


def test_readme_numbers_match_the_run():
    assert "SUMMARY 22 checks: 17 PASS, 0 FAIL, 5 NOT_RUN" in README
    assert "57 of the 60" in README
    assert "18 rows removed" in README


def test_the_denial_words_outside_the_sf2_code_list_are_marked_unverified_in_the_readme():
    """VER28A-004: the evaluator returns two words that the SF2 section 2 code list lacks; the README lists both as UNVERIFIED reference words."""
    from genoarch_governance_ext.access_matrix import decide
    from genoarch_governance_ext.audit import CODES

    words = {decide("zzz-not-a-principal", "see_case_content")[1], decide("owner", "zzz-not-an-action")[1]}
    assert words == {"unknown_principal", "unknown_action"} and not words & set(CODES)
    lines = [row for row in README.split("## Limits and UNVERIFIED items", 1)[1].splitlines() if all(f"`{word}`" in row for word in sorted(words))]
    assert len(lines) == 1 and "UNVERIFIED" in lines[0] and "SF2 section 2" in lines[0]
