"""web/js/roadmap.js (status wording, filters, counts) under Node, compared with the Python side that writes the README (requires Node)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_roadmap_md as R  # noqa: E402

DATA = ROOT / "web" / "data" / "roadmap.json"


def run_node(node, tmp_path, doc, filters=(), counts=()):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"doc": doc, "filters": list(filters), "counts": [list(c) for c in counts]}))
    proc = subprocess.run([node, str(ROOT / "tests" / "js" / "roadmap_check.mjs"), str(spec)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_wording_matches_the_python_side_that_writes_the_readme(node, tmp_path):
    doc = R.load(DATA)
    out = run_node(node, tmp_path, doc)
    assert out["statuses"] == R.STATUSES
    assert out["statusText"] == [R.status_text(r) for r in doc["rows"]]
    assert out["specText"] == [R.spec_text(r) for r in doc["rows"]]
    assert out["summary"] == R.summary_text(doc["rows"])
    assert out["summaryOfNone"] == "0 items: 0 built, 0 preview built, 0 specified, 0 planned."
    assert out["statusText"][doc["rows"].index(next(r for r in doc["rows"] if r["id"] == "1"))] == "Built (ranking only)"


def test_filters_keep_the_input_order_and_combine(node, tmp_path):
    doc = R.load(DATA)
    rows = doc["rows"]
    filters = [{}, {"phase": "A"}, {"phase": "B"}, {"phase": "foundation"}, {"phase": "layer"}, {"status": "Built"},
               {"status": "Preview built"}, {"status": "Specified"},
               {"status": "Planned"}, {"phase": "A", "status": "Specified"}, {"phase": "layer", "status": "Planned"}, {"phase": "zzz"},
               {"phase": "", "status": ""}, {"phase": "foundation", "status": "Planned"}]
    out = run_node(node, tmp_path, doc, filters=filters)
    for f, got in zip(filters, out["filters"]):
        want = [r["id"] for r in rows if (not f.get("phase") or r["phase"] == f["phase"]) and (not f.get("status") or r["status"] == f["status"])]
        assert got == want, f
    by = dict(zip(map(json.dumps, filters), out["filters"]))
    assert by[json.dumps({})] == [r["id"] for r in rows]
    assert by[json.dumps({"status": "Built"})] == ["1"]
    assert by[json.dumps({"phase": "zzz"})] == []
    assert by[json.dumps({"phase": "foundation", "status": "Planned"})] == []
    assert out["filterWithoutArgument"] == [r["id"] for r in rows]
    assert out["countBy"]["status"] == R.counts(rows)
    assert sum(out["countBy"]["phase"].values()) == len(rows) == sum(out["countBy"]["release"].values())


def test_count_and_caption_text(node, tmp_path):
    doc = R.load(DATA)
    filters = [{}, {"phase": "A"}, {"status": "Planned"}, {"phase": "B", "status": "Specified"}]
    out = run_node(node, tmp_path, doc, filters=filters, counts=[(39, 39), (1, 39), (0, 39), (1, 1)])
    assert out["countText"] == ["Showing 39 of 39 items.", "Showing 1 of 39 items.", "Showing 0 of 39 items.", "Showing 1 of 1 item."]
    as_of = doc["as_of"]
    assert out["captions"][0] == f"Genoarch status as of {as_of}, all items."
    assert out["captions"][1] == f"Genoarch status as of {as_of}, filtered to Phase A: diagnosis."
    assert out["captions"][2] == f"Genoarch status as of {as_of}, filtered to Planned."
    assert out["captions"][3] == f"Genoarch status as of {as_of}, filtered to Phase B: drug-discovery planning, Specified."
    assert out["phaseLabels"] == [p["label"] for p in doc["phases"]]
    assert out["unknownPhase"] == "zzz"
