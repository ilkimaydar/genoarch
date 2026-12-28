"""R15 pin for the command line of the resource register: the width at which a resource name is cut in the tables (PIN15-resources-015).

The registers are written into a temporary folder from invented rows (SYNTHETIC, not a real person; the names are letters only). No network, no key and
no machine path is needed.
"""

from pathlib import Path

import pytest
from genoarch_resources.cli import main


def long_name(length: int) -> str:
    """An invented resource name of exactly ``length`` characters whose every prefix is the name of the shorter length."""
    return ("SYNTHETIC " + "abcdefghij" * 10)[:length]


def test_list_cuts_a_resource_name_to_forty_four_characters(tmp_path: Path, ds_table: object, capsys: pytest.CaptureFixture) -> None:
    """NAME_LIMIT (cli.py) is the number of characters of a resource name that the list table shows; a longer name is cut, a shorter or equal one is
    kept whole. No spec or README states the number: the test pins the current value (a change is an owner decision, not a bug). The old suite only
    checks that a very long name does not fail."""
    rows = [ds_table.row(dataset_id=f"T-{n}", name=long_name(n)) for n in (43, 44, 45, 70)]  # type: ignore[attr-defined]
    path = ds_table.write(tmp_path / "names.tsv", rows)  # type: ignore[attr-defined]
    assert main(["list", "--register", str(path), "--format", "tsv"]) == 0
    lines = capsys.readouterr().out.splitlines()
    cells = {line.split("\t")[0]: line.split("\t")[1] for line in lines[1:]}
    assert cells == {"T-43": long_name(43), "T-44": long_name(44), "T-45": long_name(44), "T-70": long_name(44)}


def test_owner_actions_cuts_a_resource_name_to_the_same_width(tmp_path: Path, ds_table: object, capsys: pytest.CaptureFixture) -> None:
    """The owner-action table reads the same NAME_LIMIT (cli.py). A candidate row whose licence class is unresolved waits for a person to read the
    terms, so it is listed there; its name is cut at the same width as in the list table. The test pins the current value, as above."""
    row = ds_table.row(  # type: ignore[attr-defined]
        dataset_id="T-45", name=long_name(45), status="CANDIDATE", licence_class="UNKNOWN", cost="UNKNOWN", commercial_use="UNKNOWN"
    )
    path = ds_table.write(tmp_path / "waiting.tsv", [row])  # type: ignore[attr-defined]
    assert main(["owner-actions", "--register", str(path)]) == 0
    out = capsys.readouterr().out
    assert "T-45" in out
    assert long_name(44) in out and long_name(45) not in out
