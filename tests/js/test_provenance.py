"""F15: a result and its export say which data and which tool produced them.

UX01 F15: the export carried the string "genoarch-engine 0.1.0" and nothing about the data behind it. Now the result object and the export carry a
provenance block: tool version and engine string, HPO ontology and annotation release, the hashes of the HPO files the index was built from, the index
counts and the calibration file's own creation date and fitting data. Every value is read when the block is made, from the metadata of the index and from
the calibration file the page loaded. A value those files do not hold is the literal string "unknown": the index metadata holds no build date, so
index_build_date is "unknown" (the test below fails if a date ever appears there, so that the reader is then changed to use it), and a page that has no
build stamp has no commit. Nothing is estimated, and no clock is read.

Inputs are SYNTHETIC (the mini fixture) except where a test says it reads the committed index and calibration, which are the repository's own files.
DOM tests need jsdom (see tests/js/conftest.py).
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGINE_JS = ROOT / "web" / "js" / "engine.js"
ABSENT = "unknown"
BLOCK_KEYS = ["tool", "tool_version", "tool_commit", "engine", "computed_by", "hpo_ontology_release", "hpo_annotation_release", "index_build_date",
              "index_counts", "input_files", "calibration", "upstream"]
CAL_KEYS = ["created_utc", "version", "variant", "engine_version", "fitted_on", "fitted_on_cases"]


def read_index_meta(path: Path) -> dict:
    return json.loads(gzip.open(path).read())["meta"]


def expected_from_files(meta: dict, cal: dict, engine_version: str) -> dict:
    """What the block must hold, computed here straight from the two files (not from the page's code)."""
    header = meta.get("annotation_header") or {}
    counts = meta.get("counts") or {}
    fitted = cal.get("fitted_on") or {}
    inputs = meta.get("inputs")
    return {
        "tool": "genoarch", "tool_version": engine_version, "tool_commit": ABSENT, "engine": f"genoarch-engine {engine_version}", "computed_by": "browser",
        "hpo_ontology_release": meta.get("ontology_version", ABSENT), "hpo_annotation_release": header.get("version", ABSENT), "index_build_date": ABSENT,
        "index_counts": {k: counts.get(k, ABSENT) for k in ("terms", "diseases", "genes", "annotations")},
        "input_files": ABSENT if inputs is None else [
            {"name": n, "sha256": f.get("sha256", ABSENT), "bytes": f.get("bytes", ABSENT), "url": f.get("url", ABSENT)} for n, f in inputs.items()],
        "calibration": {
            "created_utc": cal.get("created_utc", ABSENT), "version": cal.get("version", ABSENT), "variant": cal.get("variant", ABSENT),
            "engine_version": cal.get("engine", ABSENT), "fitted_on": fitted.get("dataset", ABSENT), "fitted_on_cases": fitted.get("n_cases", ABSENT)},
        "upstream": [],  # F37: reserved for the pins of upstream stage results; Step 1 has none
    }


# ------------------------------------------------------------------ the block (pure)
def test_the_block_holds_what_the_committed_index_and_calibration_files_hold(pure):
    out = pure("provenance", real=True)
    meta = read_index_meta(ROOT / "web" / "data" / "index.json.gz")
    cal = json.loads((ROOT / "web" / "data" / "calibration.json").read_text())
    assert out["block"] == expected_from_files(meta, cal, out["engine_version"])
    block = out["block"]
    assert block["hpo_ontology_release"] == meta["ontology_version"] and block["hpo_annotation_release"] == meta["annotation_header"]["version"]
    assert [f["name"] for f in block["input_files"]] == list(meta["inputs"]) and all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in block["input_files"])


def test_the_strict_calibration_variant_is_named_when_the_file_names_it(pure, tmp_path):
    strict = json.loads((ROOT / "web" / "data" / "calibration_strict.json").read_text())
    out = pure("provenance", real=True, calibration=strict)
    assert strict["variant"] == "strict-leave-publication-out" and out["block"]["calibration"]["variant"] == strict["variant"]
    assert out["block"]["calibration"]["created_utc"] == strict["created_utc"]


def test_a_value_the_files_do_not_hold_is_the_literal_unknown(pure):
    block = pure("provenance")["block"]  # the mini index has no input-file record and its calibration has no creation date, dataset or version
    assert block["input_files"] == ABSENT
    assert block["calibration"] == {k: ABSENT for k in CAL_KEYS}
    assert block["index_build_date"] == ABSENT and block["tool_commit"] == ABSENT
    assert all(block["index_counts"][k] == ABSENT for k in ("terms", "diseases", "genes", "annotations"))
    assert block["hpo_ontology_release"] != ABSENT  # the mini fixture does state its release


def test_the_index_metadata_holds_no_build_date_so_the_block_says_unknown(pure):
    """If build_index.py ever records a build date, this test fails and index_build_date must be read from it (see provenanceBlock in engine.js)."""
    meta = read_index_meta(ROOT / "web" / "data" / "index.json.gz")
    names: list[str] = []

    def walk(node, depth=0):
        if isinstance(node, dict):
            for k, v in node.items():
                names.append(k)
                if depth < 3:
                    walk(v, depth + 1)
    walk(meta)
    datelike = [k for k in names if re.search(r"built|build|date|time|utc|created|generated|stamp|when", k, re.I)]
    assert datelike == [], f"the index metadata now has {datelike}: read index_build_date from it"
    assert pure("provenance", real=True)["block"]["index_build_date"] == ABSENT


def test_the_block_has_a_fixed_shape_and_the_same_engine_gives_the_same_block(pure):
    out = pure("provenance", real=True)
    assert list(out["block"]) == BLOCK_KEYS and list(out["block"]["calibration"]) == CAL_KEYS
    assert out["again"] == out["block"]


def test_no_clock_is_read_in_the_engine_file():
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", ENGINE_JS.read_text(), flags=re.S)
    assert not re.search(r"new Date|Date\.now|performance\.now|Math\.random|toISOString", code)


def test_a_result_a_server_computed_gets_the_block_from_the_servers_own_reply(pure):
    health = {"status": "ok", "engine": "genoarch-engine 9.8.7", "ontology_version": "SYNTHETIC-1", "annotation_version": "SYNTHETIC-2",
              "counts": {"terms": 11, "diseases": 22, "genes": 33}}
    out = pure("provenance", health=health, engineString="genoarch-engine 9.8.7")
    s = out["server"]
    assert s["computed_by"] == "server" and s["engine"] == "genoarch-engine 9.8.7" and s["tool_version"] == "9.8.7"
    assert s["hpo_ontology_release"] == "SYNTHETIC-1" and s["hpo_annotation_release"] == "SYNTHETIC-2"
    assert s["index_counts"] == {"terms": 11, "diseases": 22, "genes": 33, "annotations": ABSENT}
    assert s["input_files"] == ABSENT and s["calibration"] == {k: ABSENT for k in CAL_KEYS} and s["index_build_date"] == ABSENT
    assert s["hpo_ontology_release"] != out["block"]["hpo_ontology_release"]  # never the page's own index


def test_a_server_that_said_nothing_gives_unknown_for_everything_it_did_not_say(pure):
    out = pure("provenance", engineString="genoarch-engine 9.8.7")
    quiet, nothing = out["server_silent"], out["nothing"]
    assert quiet["hpo_ontology_release"] == ABSENT and quiet["engine"] == "genoarch-engine 9.8.7" and quiet["computed_by"] == "server"
    assert nothing["engine"] == ABSENT and nothing["tool_version"] == ABSENT and nothing["hpo_annotation_release"] == ABSENT


# ------------------------------------------------------------------ the page (DOM)
def test_the_page_puts_the_block_in_the_result_the_section_and_the_export(dom, mini_index):
    out = dom("provenance_flow")
    assert out["page_errors"] == []
    meta = read_index_meta(mini_index)
    cal = json.loads((ROOT / "web" / "data" / "calibration.json").read_text())  # the page harness serves the committed calibration with the mini index
    view = out["browser"]
    export = view["export"]
    assert export["provenance"] == expected_from_files(meta, cal, export["provenance"]["tool_version"])
    assert list(export)[:7] == ["format", "schema_version", "engine", "status", "research_use_only", "provenance", "data_notice"]
    # the section on the page is drawn from the result object, so the result object carries the block
    assert view["section_in_results"] is True and view["heading"] == "Provenance of this result"
    rows = view["rows"]
    assert rows["HPO ontology release"] == meta["ontology_version"] and rows["HPO annotation release"] == export["provenance"]["hpo_annotation_release"]
    assert rows["Index build date"] == ABSENT and rows["Status"] == export["status"]
    assert rows["Source file hashes"] == ABSENT and rows["Engine"].startswith("genoarch-engine ")
    assert f"created {cal['created_utc']}" in rows["Calibration"]
    assert view["ruo"] == export["research_use_only"] and view["ruo"].startswith("Research use only.")  # the sentence is on the page, so a printout carries it


def test_the_page_on_the_committed_index_shows_and_exports_the_hashes_of_its_source_files(dom):
    real = ROOT / "web" / "data" / "index.json.gz"
    out = dom("provenance_flow", indexPath=str(real))
    assert out["page_errors"] == []
    meta = read_index_meta(real)
    cal = json.loads((ROOT / "web" / "data" / "calibration.json").read_text())
    view = out["browser"]
    assert view["export"]["provenance"] == expected_from_files(meta, cal, view["export"]["provenance"]["tool_version"])
    for name, f in meta["inputs"].items():
        assert f"{name}, sha256 {f['sha256']}" in view["rows"]["Source file hashes"]
    assert view["rows"]["HPO ontology release"] == meta["ontology_version"] and view["rows"]["Index build date"] == ABSENT


def test_a_result_computed_by_a_server_carries_the_servers_provenance_not_the_pages(dom):
    health = {"status": "ok", "engine": "genoarch-engine 7.7.7", "ontology_version": "SYNTHETIC-SERVER-1", "annotation_version": "SYNTHETIC-SERVER-2",
              "counts": {"terms": 5, "diseases": 6, "genes": 7}}
    out = dom("provenance_flow", health=health, serverEngine="genoarch-engine 7.7.7")
    assert out["page_errors"] == []
    page_release, srv = out["browser"]["export"]["provenance"]["hpo_ontology_release"], out["server"]["export"]
    prov = srv["provenance"]
    assert page_release != "SYNTHETIC-SERVER-1"
    assert prov["computed_by"] == "server" and prov["engine"] == "genoarch-engine 7.7.7" and srv["engine"] == "genoarch-engine 7.7.7"
    assert prov["hpo_ontology_release"] == "SYNTHETIC-SERVER-1" and prov["hpo_annotation_release"] == "SYNTHETIC-SERVER-2"
    assert prov["input_files"] == ABSENT and prov["calibration"]["created_utc"] == ABSENT
    assert srv["status"] in ("answered", "abstained")  # derived by the page: the stand-in server's result had no status field
    assert out["server"]["rows"]["HPO ontology release"] == "SYNTHETIC-SERVER-1"


def test_the_note_under_the_provenance_block_keeps_its_space():
    """Found in a real browser: the general .note rule has a top margin of -4px, which pulled the note up against the border of the provenance block."""
    css = (ROOT / "web" / "css" / "app.css").read_text()
    html = (ROOT / "web" / "index.html").read_text()
    assert re.search(r'<dl class="facts" id="prov-list"></dl>\s*<p class="note">', html)
    rule = re.search(r"\n([^\n{]*\.facts \+ \.note[^\n{]*)\{\s*margin:\s*8px 0 0", css)
    assert rule and css.index(rule.group(1)) > css.index("\n.note {")
