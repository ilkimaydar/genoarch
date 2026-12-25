"""The status of every foundation, step and layer: web/data/roadmap.json, the README tables and the counts they state agree.

The data file is the one source. The README block is generated from it (scripts/build_roadmap_md.py) and the Roadmap page renders it
(web/js/roadmap.js; the page itself is checked in test_web_static.py). Only Step 1 may be built, and only because a person edits
BUILT_IDS below in the same change that adds the code: this test is the tripwire against a table that outruns the software.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_roadmap_md as R  # noqa: E402
import validate_literature as V  # noqa: E402

DATA = ROOT / "web" / "data" / "roadmap.json"
README = ROOT / "README.md"

# Items whose status is Built. Step 1 only: the ranking part (register sub-step 1c). Change this set only together with the code.
BUILT_IDS = {"1"}

EXPECTED_IDS = [f"F{i}" for i in range(1, 7)] + [str(i) for i in range(1, 23)] + [f"L{i}" for i in range(1, 12)]
KIND_OF = {"F": "Foundation", "L": "Layer"}
STATUSES = ["Built", "Preview built", "Specified", "Planned"]
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")


def doc() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def kind_of(item_id: str) -> str:
    return KIND_OF.get(item_id[0], "Step")


def readme_rows() -> list[list[str]]:
    """Cells of every table row inside the generated README block."""
    block = R.readme_block(README.read_text(encoding="utf-8"))
    assert block, "README.md has no roadmap block"
    rows = []
    for line in block.splitlines():
        if line.startswith("| ") and not line.startswith("| ---") and not line.startswith("| ID "):
            rows.append([c.strip() for c in line.strip().strip("|").split(" | ")])
    return rows


def test_data_file_is_well_formed():
    d = doc()
    assert d["schema_version"] == 1
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", d["as_of"])
    for key in ("title", "research_use_only", "scope", "caveat", "source"):
        assert isinstance(d[key], str) and d[key].strip(), key
    rows = d["rows"]
    assert [r["id"] for r in rows] == EXPECTED_IDS  # 6 foundations, 22 steps, 11 layers, in display order
    assert [s["id"] for s in d["statuses"]] == STATUSES
    release_ids = [x["id"] for x in d["releases"]]
    assert release_ids == ["Gate for R1", "R1", "R2", "Later", "Not set"]
    phases = {p["id"] for p in d["phases"]}
    assert phases == {"foundation", "A", "B", "layer"}
    allowed_phase = {"Foundation": {"foundation"}, "Step": {"A", "B"}, "Layer": {"layer"}}
    for r in rows:
        assert r["kind"] == kind_of(r["id"]), r["id"]
        assert r["phase"] in allowed_phase[r["kind"]], r["id"]
        assert r["status"] in STATUSES, r["id"]
        assert r["release"] in release_ids, r["id"]
        assert r["name"].strip(), r["id"]
        for field in ("name", "note", "spec", "spec_file", "status_detail"):
            text = r.get(field, "")
            assert "|" not in text and "\n" not in text, (r["id"], field)  # the README cell rule
        if r["status"] in ("Specified", "Preview built"):
            assert r["spec"] and r["spec_file"].startswith(r["spec"] + " - "), r["id"]
            assert isinstance(r["tasks"], int) and r["tasks"] >= 1, r["id"]
        if r["status"] == "Planned":
            assert r["tasks"] is None and r["spec_file"] == "", r["id"]  # a planned item has no spec of its own
            assert r["note"].strip(), r["id"]  # and says why in words
    assert sum(1 for r in rows if r["kind"] == "Foundation") == 6
    assert sum(1 for r in rows if r["kind"] == "Step") == 22
    assert sum(1 for r in rows if r["kind"] == "Layer") == 11
    sub = d["substeps"]
    assert set(sub) == {"built", "note"}  # no sub-step totals: the planning files change faster than this data file
    assert sub["built"] == len(BUILT_IDS & {"1"}) and "1c" in sub["note"]  # sub-step 1c is the only built sub-step


def test_only_step_1_is_built():
    rows = doc()["rows"]
    assert {r["id"] for r in rows if r["status"] == "Built"} == BUILT_IDS
    for r in rows:
        if r["id"] not in BUILT_IDS:
            assert "Built" not in json.dumps(r), r["id"]  # no cell of another row says Built
    step1 = next(r for r in rows if r["id"] == "1")
    assert step1["status"] == "Built" and step1["status_detail"] == "ranking only"
    assert "1c" in step1["note"] and "not built" in step1["note"]  # the note names the part that is and the parts that are not


def test_status_counts_are_derived_not_typed():
    rows = doc()["rows"]
    counts = R.counts(rows)
    assert sum(counts.values()) == len(rows) == len(EXPECTED_IDS)
    assert counts["Built"] == len(BUILT_IDS)
    assert R.summary_text(rows) == (f"{len(rows)} items: {counts['Built']} built, {counts['Preview built']} preview built, "
                                    f"{counts['Specified']} specified, {counts['Planned']} planned.")


def test_readme_status_block_is_generated_from_the_data():
    text = README.read_text(encoding="utf-8")
    assert R.readme_block(text) == R.render_block(doc()), "README.md is out of date: run make roadmap"
    assert text.count("<!-- roadmap:start") == 1 and text.count("<!-- roadmap:end -->") == 1


def test_status_block_check_command_passes():
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_roadmap_md.py"), "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr


def test_readme_counts_match_the_data():
    d = doc()
    cells = readme_rows()
    assert [c[0] for c in cells] == EXPECTED_IDS
    assert len(cells) == len(d["rows"])
    stated = {s: sum(1 for c in cells if c[3 if c[0].isdigit() else 2].split(" (")[0] == s) for s in STATUSES}
    assert stated == R.counts(d["rows"])
    text = README.read_text(encoding="utf-8")
    block = R.readme_block(text)
    assert R.summary_text(d["rows"]) in block
    outside = text.replace(block, "")
    # no other place in the README states a count of built, specified or planned items
    assert not re.search(r"\b\d+\s+(?:built|specified|planned)\b", outside, re.I)
    assert not re.search(r"\b\d+\s+of\s+(?:the\s+)?\d+\s+(?:items|steps|layers)\b", outside, re.I)


def test_no_readme_table_cell_says_built_except_step_1():
    for cells in readme_rows():
        if cells[0] in BUILT_IDS:
            assert re.search(r"\bBuilt\b", cells[3]), cells[0]  # the Step 1 row carries the word in its status cell
            continue
        assert not any(re.search(r"\bBuilt\b", c) for c in cells), cells[0]


def test_specification_names_and_task_counts_are_stated_for_every_specified_item():
    rows = {r["id"]: r for r in doc()["rows"]}
    cells = {c[0]: c for c in readme_rows()}
    for item_id, r in rows.items():
        spec_cell = cells[item_id][5 if item_id.isdigit() else 4]
        if r["status"] in ("Built", "Preview built", "Specified"):
            assert spec_cell == f"{r['spec']} ({r['tasks']} tasks)", item_id
        elif r["spec"]:
            assert spec_cell == f"inside {r['spec']}", item_id  # written inside another item's spec
        else:
            assert spec_cell == "none", item_id


def test_scope_statement_and_limits_are_in_the_readme():
    text = README.read_text(encoding="utf-8")
    flat = re.sub(r"\s+", " ", text)
    for phrase in (
        "research-use-only platform",
        "clinical description to a provenance-stamped research dossier",
        "whole computational workflow for undiagnosed and rare disease",
        "existing-compound and repurposing hypotheses from public data",
        "designs no compounds, discovers no drugs and gives no clinical advice",
        "Only part of the first step exists today",
        "simulation: no real payments are taken",
        "docs/ARCHITECTURE-HF.md",
        "needs the owner's action",
    ):
        assert phrase in flat, phrase
    for term in ("0.613", "0.232", "0.658", "0.305", "strict leave-publication-out"):
        assert term in text, term
    head = text.index("## Status")
    assert head < text.index("## What Genoarch is meant to cover") < text.index("## Evidence and limits")
    assert text.index("# Genoarch") < head < 3000  # the status table leads the README


def test_no_emoji_in_the_roadmap_files():
    for path in (DATA, README, ROOT / "web" / "roadmap.html", ROOT / "web" / "js" / "roadmap.js", ROOT / "scripts" / "build_roadmap_md.py"):
        assert not EMOJI.search(path.read_text(encoding="utf-8")), path.name


def test_site_files_follow_the_wording_rule_of_the_literature_tests():
    # tests/core/test_literature.py bans the subject-class phrases from the site's own wording; the roadmap files are site wording too.
    # The README may say more than the website does (the owner asked it to state the whole intended scope), so it is not checked here.
    for rel in ("web/roadmap.html", "web/js/roadmap.js", "web/data/roadmap.json", "web/index.html"):
        assert not V.SUBJECT_CLASS_RE.search((ROOT / rel).read_text(encoding="utf-8")), rel
