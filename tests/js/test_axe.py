"""F35: axe-core on the page with a ranking on screen (SYNTHETIC mini fixture), on the page thread and with the worker.

axe-core is a development dependency (tests/js/package.json; MPL-2.0, used only by these tests). The test skips when it is not installed. jsdom has no
layout, so colour contrast and target size are not checked here; a real browser run is needed for those. The test fails on any violation that axe rates
serious or critical, and prints every finding it did not fail on, so that `pytest -s` shows the record.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def axe_file() -> str | None:
    for prefix in (os.environ.get("GENOARCH_AXE_PREFIX", ""), str(ROOT / "tests" / "js"), "/tmp/imp19_axe"):
        path = Path(prefix) / "node_modules" / "axe-core" / "axe.min.js"
        if prefix and path.is_file():
            return str(path)
    return None


@pytest.mark.parametrize("mode", ["page thread", "worker"])
def test_axe_core_finds_no_serious_or_critical_problem_in_the_page_with_a_ranking(dom, mode):
    path = axe_file()
    if path is None:
        pytest.skip("axe-core not found: run `npm ci --prefix tests/js --ignore-scripts` or set GENOARCH_AXE_PREFIX")
    spec = {"axePath": path}
    if mode == "worker":
        spec["workers"] = True
    out = dom("axe_scan", **spec)
    # axe probes a canvas for its icon-ligature rule; jsdom reports that as "Not implemented", which is not a fault of the page
    assert [e for e in out["page_errors"] if "Not implemented" not in e] == []
    for kind, found in (("violation", out["violations"]), ("needs review", out["incomplete"])):
        for v in found:
            print(f"axe {out['version']} [{mode}] {kind}: {v['id']} impact={v['impact']} nodes={v['nodes']} {v['targets']}")
    serious = [v for v in out["violations"] if v["impact"] in ("serious", "critical")]
    assert serious == [], serious
