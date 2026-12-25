"""Case board preview (IMP35): runs the Node checks for the data schema, templates, register fidelity, status rules, cards, filtering and wording, and the jsdom checks.

The first file needs only Node. The second also needs jsdom, which is not a dependency of the repository: it is skipped with a message when jsdom is missing
(see tests/js/conftest.py for how to point the tests at an installation outside the repository). Both only read files; nothing is sent anywhere.
"""
# ruff: noqa: E501  (long docstring and assertion-message lines, as in tests/core/test_modelhub_static.py)
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NEW_JS = ["web/js/board.js", "web/js/board_data.js", "tests/js/board_check.mjs", "tests/js/board_dom_check.mjs"]


def run_node_tests(node: str, script: str, env: dict | None = None) -> dict:
    proc = subprocess.run([node, "--test", str(ROOT / "tests" / "js" / script)], capture_output=True, text=True, cwd=ROOT, env=env, timeout=240)
    counts = {k: int(v) for k, v in re.findall(r"^# (tests|pass|fail|skipped|cancelled) (\d+)$", proc.stdout, re.M)}
    counts["returncode"] = proc.returncode
    counts["tail"] = proc.stdout[-3000:] + proc.stderr[-1000:]
    return counts


def test_every_new_script_passes_the_node_syntax_check(node):
    for rel in NEW_JS:
        proc = subprocess.run([node, "--check", str(ROOT / rel)], capture_output=True, text=True, cwd=ROOT, timeout=60)
        assert proc.returncode == 0, rel + ": " + proc.stderr[-800:]


def test_data_schema_mutations_templates_register_status_rules_cards_filter_and_wording(node):
    c = run_node_tests(node, "board_check.mjs")
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    # one test compares with the planning copy of the register and is skipped, with its reason, when GENOARCH_PLANNING_DIR is not set
    assert c["tests"] >= 70 and c.get("skipped", 0) <= 1 and c["pass"] + c.get("skipped", 0) == c["tests"], c["tail"]


def test_page_in_jsdom_cards_catalogue_filter_inactive_buttons_names_and_no_request(node, jsdom_prefix):
    env = dict(os.environ, GENOARCH_JSDOM_PREFIX=jsdom_prefix)
    c = run_node_tests(node, "board_dom_check.mjs", env)
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 35 and c.get("skipped", 0) == 0 and c["pass"] == c["tests"], c["tail"]
