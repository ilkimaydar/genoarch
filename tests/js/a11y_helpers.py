"""Fixtures and helpers for the accessibility and failure-state tests (IMP13).

The DOM scenarios live in tests/js/a11y_check.mjs, a separate harness from tests/js/dom_check.mjs, so that this group does not edit the file the other
groups share. A test module imports the fixture function (pytest registers it under the name "a11y", so the tests can ask for `a11y` without the
import shadowing the argument):

    from a11y_helpers import a11y_session  # noqa: F401

The tests need jsdom and skip with a message when it cannot be found (see tests/js/conftest.py). jsdom has no layout and no assistive technology: what the
scenarios return is DOM state (tab order computed from the DOM, text of live regions, attributes), never a measured box or a spoken announcement. Every
phenotype list used here is SYNTHETIC.
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
REAL_INDEX = ROOT / "web" / "data" / "index.json.gz"
SYNTHETIC_TERMS = json.loads((FIXTURES / "a11y_terms_synthetic.json").read_text())["terms"]  # SYNTHETIC: 40 HPO ids of the committed index


@pytest.fixture(scope="session", name="a11y")
def a11y_session(node, jsdom_prefix, mini_index, tmp_path_factory):
    """a11y(scenario, **spec) -> dict: one scenario of tests/js/a11y_check.mjs on the page booted from this tree's web/. Identical runs are done once per
    session, and the result is a copy, so a test may change what it gets."""
    cache: dict[str, dict] = {}
    workdir = tmp_path_factory.mktemp("a11y")

    def run(scenario: str, **spec) -> dict:
        spec.setdefault("indexPath", str(mini_index))
        key = scenario + json.dumps(spec, sort_keys=True, default=str)
        if key not in cache:
            spec_file = workdir / f"{len(cache)}_{scenario}.json"
            spec_file.write_text(json.dumps(spec))
            env = dict(os.environ, GENOARCH_JSDOM_PREFIX=jsdom_prefix)
            env.pop("GENOARCH_WEB_DIR", None)  # the tests are about this tree
            cmd = [node, str(ROOT / "tests" / "js" / "a11y_check.mjs"), scenario, str(spec_file)]
            proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=600)
            assert proc.returncode == 0, proc.stderr[-3000:]
            cache[key] = json.loads(proc.stdout)
        return copy.deepcopy(cache[key])
    return run


def real_index_or_skip() -> Path:
    if not REAL_INDEX.exists():
        pytest.skip("web/data/index.json.gz is not present")
    return REAL_INDEX
