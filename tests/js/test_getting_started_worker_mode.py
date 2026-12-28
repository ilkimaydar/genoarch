"""UX03-02: the Getting started panel computes its worked example through the page's backend, not through the engine on the page thread.

When the browser starts the background worker, the engine the page keeps on its own thread holds the search tables only and its analyze() throws
(web/js/progress.js, lightEngine). The jsdom suite has no Web Worker, so every DOM scenario ran the main-thread backend, where that engine can analyze,
and the panel's failure reached the first visit of every real browser unseen (tests/browser/test_step1_browser.py shows it in Chrome). This test
builds the worker-mode shape by hand, so the default run, which needs no browser, fails if the panel goes back to state.engine.analyze.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")

SCRIPT = r"""
const FU = require(process.env.FIRSTUSE_PATH);
const ex = { key: "marfan", label: "Marfan-like", present: ["HP:1", "HP:2", "HP:3"], absent: [] };
const result = {
  genes: [{ symbol: "GENEX", posterior: 0.4 }], diseases: [{ name: "Disease X", id: "OMIM:1", posterior: 0.3 }],
  uncertainty: { no_known_gene_mass: 0.1 },
};
const light = {
  resolve: (id) => [id],
  analyze() { throw new Error("This engine holds the search tables only; the analysis runs in the background worker (backend.analyze)."); },
};
const full = { resolve: (id) => [id], analyze: () => result };
const calls = [];
const worker = { mode: "worker", engine: light, analyze: async (present, absent, opts) => { calls.push({ present, absent, opts }); return result; } };
(async () => {
  const out = {};
  out.worker = await FU.workedExample({ engine: light, backend: worker }, ex);
  out.worker_text = FU.workedExampleText(out.worker);
  out.calls = calls;
  out.main = await FU.workedExample({ engine: full, backend: { mode: "main", engine: full, analyze: async (p, a, o) => full.analyze(p, a, o) } }, ex);
  out.no_backend = await FU.workedExample({ engine: full }, ex); // an older caller that passes the engine only
  try { await FU.workedExample({ engine: light }, ex); out.light_only = "no error"; } catch (e) { out.light_only = "throws"; }
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(String(e && e.stack || e)); process.exit(1); });
"""


@pytest.fixture(scope="module")
def out():
    if NODE is None:
        pytest.skip("node is not installed")
    env = dict(os.environ, FIRSTUSE_PATH=str(ROOT / "web" / "js" / "firstuse.js"))
    proc = subprocess.run([NODE, "-e", SCRIPT], capture_output=True, text=True, timeout=60, env=env)
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout)


def test_the_example_is_computed_through_the_backend_when_the_page_engine_cannot_analyze(out):
    assert out["worker"]["gene"] == "GENEX" and out["worker"]["disease"] == "Disease X"
    assert len(out["calls"]) == 1
    call = out["calls"][0]
    assert call["present"] == ["HP:1", "HP:2", "HP:3"] and call["absent"] == []
    assert call["opts"]["null_samples"] == 0  # the open-world test is off: it changes neither the top gene nor the top disease


def test_the_text_names_the_gene_and_never_the_failure_sentence(out):
    assert "top gene is GENEX at 40%" in out["worker_text"]
    assert "could not be computed" not in out["worker_text"]


def test_the_main_thread_backend_and_an_engine_only_caller_give_the_same_answer(out):
    assert out["main"]["gene"] == out["worker"]["gene"] == out["no_backend"]["gene"]


def test_a_light_engine_without_a_backend_fails_loudly_so_the_panel_can_say_so(out):
    assert out["light_only"] == "throws"
