"""Fixtures for the DOM tests in this folder.

jsdom is not a dependency of the repository. The tests that need it skip with a message when it cannot be found. To run them:

    npm install --prefix /tmp/imp08_jsdom jsdom        # outside the repository
    GENOARCH_JSDOM_PREFIX=/tmp/imp08_jsdom python -m pytest tests/js -q      # the variable is optional when the prefix is the default

Each test starts `node tests/js/dom_check.mjs <scenario> <spec.json>`, which boots the real page from web/ in jsdom with a stubbed
network (the synthetic mini index, the committed method card, a calibration variant) and prints what a user would see as JSON.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PREFIXES = ["/tmp/imp08_jsdom", "/tmp/genoarch_jsdom"]


def _jsdom_prefix() -> str | None:
    candidates = [os.environ.get("GENOARCH_JSDOM_PREFIX", "")] + DEFAULT_PREFIXES
    for prefix in candidates:
        if prefix and (Path(prefix) / "node_modules" / "jsdom" / "package.json").is_file():
            return prefix
    return None


@pytest.fixture(scope="session")
def jsdom_prefix(node) -> str:
    prefix = _jsdom_prefix()
    if prefix is None:
        pytest.skip("jsdom not found: run `npm install --prefix /tmp/imp08_jsdom jsdom` (outside the repository) "
                    "or set GENOARCH_JSDOM_PREFIX to the prefix that holds node_modules/jsdom")
    return prefix


@pytest.fixture()
def dom(node, jsdom_prefix, mini_index, tmp_path):
    """dom(scenario, **spec) -> dict: run one DOM scenario against the page booted on the synthetic mini index."""
    def run(scenario: str, **spec) -> dict:
        spec.setdefault("indexPath", str(mini_index))
        spec_file = tmp_path / f"{scenario}_{abs(hash(json.dumps(spec, sort_keys=True, default=str)))}.json"
        spec_file.write_text(json.dumps(spec))
        env = dict(os.environ, GENOARCH_JSDOM_PREFIX=jsdom_prefix)
        proc = subprocess.run([node, str(ROOT / "tests" / "js" / "dom_check.mjs"), scenario, str(spec_file)],
                              capture_output=True, text=True, env=env, timeout=120)
        assert proc.returncode == 0, proc.stderr[-3000:]
        return json.loads(proc.stdout)
    return run
