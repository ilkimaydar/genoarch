"""Models and services page (IMP21): the Node checks for the data schema, key handling, gate cards, run reasons and credit preview, and the jsdom checks.

The first file needs only Node. The second also needs jsdom, which is not a dependency of the repository: it is skipped with a message when jsdom is missing
(see tests/js/conftest.py for how to install it outside the repository).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_node_tests(node: str, script: str, env: dict | None = None) -> dict:
    proc = subprocess.run([node, "--test", str(ROOT / "tests" / "js" / script)], capture_output=True, text=True, cwd=ROOT, env=env, timeout=240)
    counts = {k: int(v) for k, v in re.findall(r"^# (tests|pass|fail|skipped|cancelled) (\d+)$", proc.stdout, re.M)}
    counts["returncode"] = proc.returncode
    counts["tail"] = proc.stdout[-3000:] + proc.stderr[-1000:]
    return counts


def test_data_schema_key_handling_gate_cards_run_reasons_and_credit_preview(node):
    c = run_node_tests(node, "modelhub_check.mjs")
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 50 and c["pass"] == c["tests"], c["tail"]


def test_page_in_jsdom_key_flow_run_button_credits_and_hand_off(node, jsdom_prefix):
    env = dict(os.environ, GENOARCH_JSDOM_PREFIX=jsdom_prefix)
    c = run_node_tests(node, "modelhub_dom_check.mjs", env)
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 22 and c["pass"] == c["tests"], c["tail"]
