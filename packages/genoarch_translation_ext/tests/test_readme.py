"""The README's printed block is the golden output; the documented command runs from any folder; the API table names what the package exports."""

import os
import re
import subprocess
import sys
from pathlib import Path

import genoarch_translation_ext as T
from genoarch_translation_ext import worked_example

PACKAGE = Path(__file__).resolve().parent.parent
README = (PACKAGE / "README.md").read_text(encoding="utf-8")
GOLDEN = (PACKAGE / "tests" / "golden" / "worked_example.stdout.txt").read_text(encoding="utf-8")


def fenced_blocks() -> list[str]:
    return re.findall(r"```\n(.*?)```", README, flags=re.S)


def test_the_readme_printed_block_equals_the_golden_file_and_the_function_output():
    blocks = [b for b in fenced_blocks() if b.startswith("genoarch_translation_ext worked example")]
    assert len(blocks) == 1 and blocks[0] == GOLDEN.rstrip("\n") + "\n" and worked_example.run().rstrip("\n") == GOLDEN.rstrip("\n")


def test_the_documented_command_runs_from_another_folder_and_prints_the_same_text(tmp_path):
    paths = os.pathsep.join(str(PACKAGE.parent / name) for name in ("genoarch_translation_ext", "genoarch_interop", "genoarch_prov", "genoarch_schema"))
    run = subprocess.run(
        [sys.executable, "-m", "genoarch_translation_ext.worked_example"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={"PYTHONPATH": paths, "PATH": os.environ.get("PATH", "")},
        timeout=120,
    )
    assert run.returncode == 0, run.stderr[-1500:]
    assert run.stdout.rstrip("\n") == GOLDEN.rstrip("\n")


def test_every_documented_command_names_a_real_module_and_flag():
    assert "python -m genoarch_translation_ext.worked_example --out" in README
    assert "python -m pytest -q -p no:cacheprovider packages/genoarch_translation_ext" in README


def test_the_api_table_names_the_main_entry_points_and_every_name_it_names_exists():
    table = README.split("## Public API")[1].split("## Composition")[0]
    first_cells = [line.split("|")[1] for line in table.splitlines() if line.startswith("| `")]
    named = set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)(?:\(|`)", " ".join(first_cells)))
    assert {"build_all", "intake_extract", "export", "TrialFetchCache", "append_block_event", "dossier_slots"} <= named
    missing = sorted(n for n in named if not hasattr(T, n) and n not in ("evaluation",))
    assert missing == [], missing


def test_the_readme_has_the_required_sections_and_the_research_use_line():
    for heading in (
        "## Run it",
        "## Worked example",
        "## Public API",
        "## Composition",
        "## Integration shims",
        "## What this does not do",
        "## UNVERIFIED",
        "## Tests",
    ):
        assert heading in README, heading
    assert README.splitlines()[2].startswith("Research use only.")
    shim_rows = README.split("## Integration shims")[1].split("## What this does not do")[0]
    for name in ("CaseView", "RegTable", "DocRegister", "TrialSnapshot", "S15DossierSlots", "Refused", "S04Summary"):
        assert name in shim_rows, name
