"""Fixtures for the DOM tests in this folder.

jsdom is a development dependency of these tests only (tests/js/package.json pins jsdom and axe-core; nothing in web/ or the Python code uses them).
The tests that need it skip with a message when it cannot be found. To run them:

    npm ci --prefix tests/js --ignore-scripts          # installs into tests/js/node_modules, which git ignores
    python -m pytest tests/js -q

or install jsdom anywhere outside the repository and point the tests at it:

    npm install --prefix /tmp/imp08_jsdom jsdom
    GENOARCH_JSDOM_PREFIX=/tmp/imp08_jsdom python -m pytest tests/js -q      # the variable is optional when the prefix is the default

Each test starts `node tests/js/dom_check.mjs <scenario> <spec.json>`, which boots the real page from web/ in jsdom with a stubbed
network (the synthetic mini index, the committed method card, a calibration variant) and prints what a user would see as JSON.
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PREFIXES = [str(ROOT / "tests" / "js"), "/tmp/imp08_jsdom", "/tmp/genoarch_jsdom"]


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


@pytest.fixture(scope="session")
def dom_runner(node, jsdom_prefix, mini_index, tmp_path_factory):
    """run(scenario, **spec) -> dict. Booting the page costs seconds on a busy machine, so identical runs are done once per session."""
    cache: dict[str, dict] = {}
    workdir = tmp_path_factory.mktemp("dom")

    def run(scenario: str, **spec) -> dict:
        spec.setdefault("indexPath", str(mini_index))
        key = scenario + json.dumps(spec, sort_keys=True, default=str)
        if key not in cache:
            spec_file = workdir / f"{len(cache)}_{scenario}.json"
            spec_file.write_text(json.dumps(spec))
            env = dict(os.environ, GENOARCH_JSDOM_PREFIX=jsdom_prefix)
            proc = subprocess.run([node, str(ROOT / "tests" / "js" / "dom_check.mjs"), scenario, str(spec_file)],
                                  capture_output=True, text=True, env=env, timeout=180)
            assert proc.returncode == 0, proc.stderr[-3000:]
            cache[key] = json.loads(proc.stdout)
        return copy.deepcopy(cache[key])
    return run


@pytest.fixture()
def dom(dom_runner):
    """dom(scenario, **spec) -> dict: one DOM scenario against the page booted on the synthetic mini index."""
    return dom_runner


@pytest.fixture(scope="session")
def pure_runner(node, mini_index, tmp_path_factory):
    """run(scenario, real=False, **spec) -> dict: one scenario of tests/js/pure_check.mjs (the page helpers of engine.js under Node, no DOM).

    The default index is the synthetic mini fixture; real=True uses the committed web/data index and calibration. Identical runs are done once."""
    cache: dict[str, dict] = {}
    workdir = tmp_path_factory.mktemp("pure")

    def run(scenario: str, real: bool = False, **spec) -> dict:
        if real:
            spec.setdefault("indexPath", str(ROOT / "web" / "data" / "index.json.gz"))
            spec.setdefault("calibrationPath", str(ROOT / "web" / "data" / "calibration.json"))
        else:
            spec.setdefault("indexPath", str(mini_index))
            spec.setdefault("calibrationPath", str(mini_index.parent / "calibration.json"))
        key = scenario + json.dumps(spec, sort_keys=True, default=str)
        if key not in cache:
            spec_file = workdir / f"{len(cache)}_{scenario}.json"
            spec_file.write_text(json.dumps(spec))
            proc = subprocess.run([node, str(ROOT / "tests" / "js" / "pure_check.mjs"), scenario, str(spec_file)], capture_output=True, text=True, timeout=180)
            assert proc.returncode == 0, proc.stderr[-3000:]
            cache[key] = json.loads(proc.stdout)
        return copy.deepcopy(cache[key])
    return run


@pytest.fixture()
def pure(pure_runner):
    """pure(scenario, real=False, **spec) -> dict: see pure_runner."""
    return pure_runner
