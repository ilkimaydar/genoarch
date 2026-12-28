"""The structure viewer's code under Node: parsers, camera maths, key map, text alternatives, renderer with a fake canvas, contrast, fixtures.

tests/js/structview_check.mjs holds the checks (one per id: P parsers, C camera and keys, R renderer, T text and states, F fixtures, A accessibility);
this file runs the script once and makes one pytest item per check, so a failure names the check and shows its message. No browser, no jsdom, no
network: the inputs are the SYNTHETIC files in web/data/structure_fixtures and strings written in the script.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tests" / "js" / "structview_check.mjs"
CHECK_IDS = re.findall(r'^check\("([A-Z]\d{2})"', SCRIPT.read_text(encoding="utf-8"), re.M)


@pytest.fixture(scope="session")
def structview_results(node) -> dict[str, dict]:
    proc = subprocess.run([node, str(SCRIPT), "--json"], capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr[-3000:]
    return {r["id"]: r for r in json.loads(proc.stdout)}


def test_the_script_lists_the_checks_it_runs(node):
    proc = subprocess.run([node, str(SCRIPT), "--list"], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert proc.stdout.split() == CHECK_IDS
    assert len(CHECK_IDS) == len(set(CHECK_IDS)) >= 40


@pytest.mark.parametrize("check_id", CHECK_IDS)
def test_structview_check(structview_results, check_id):
    result = structview_results[check_id]
    assert result["ok"], f"{check_id} {result['name']}\n{result['detail']}"


def test_every_check_group_is_present():
    assert {i[0] for i in CHECK_IDS} == {"P", "C", "R", "T", "F", "A"}
