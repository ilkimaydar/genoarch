"""F16 (UX01): "Knowledge as of <date>" in the result header, the JSON export and the CSV export, read from the index metadata (unknown when it holds no date);
the read-only data manifest (web/data/data_manifest.json) made from the same metadata; one sentence on the Method page that switching between releases is out of
scope. The DOM tests use jsdom, not a real browser. Dates in the pure scenarios are SYNTHETIC."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from genoarch_core.index_io import read_index

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
REAL_INDEX = WEB / "data" / "index.json.gz"
REAL_CAL = WEB / "data" / "calibration.json"


@pytest.fixture(scope="module")
def check(node, tmp_path_factory):
    work = tmp_path_factory.mktemp("knowledge")
    cache: dict[str, dict] = {}

    def run(scenario: str, **spec) -> dict:
        key = scenario + json.dumps(spec, sort_keys=True)
        if key not in cache:
            spec_file = work / f"{len(cache)}_{scenario}.json"
            spec_file.write_text(json.dumps(spec))
            cmd = [node, str(ROOT / "tests" / "js" / "firstuse_check.mjs"), scenario, str(spec_file)]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            assert proc.returncode == 0, proc.stderr[-3000:]
            cache[key] = json.loads(proc.stdout)
        return json.loads(json.dumps(cache[key]))
    return run


def later(*dates: str) -> str:
    return max(dates)


# ------------------------------------------------------------------ the date
def test_the_date_is_the_later_release_date_of_the_metadata_and_unknown_without_one(check):
    out = check("knowledge")
    assert out["both"] == "2030-01-09" and out["reversed"] == "2030-02-01"
    assert out["only_ontology"] == "2030-01-05" and out["only_annotation"] == "2030-03-04"
    assert out["with_prefix"] == "2030-01-06"  # a date inside a longer value is read; one written "v2030-..." is not a date and is skipped
    assert out["none"] == out["nothing"] == out["not_dates"] == "unknown"
    assert out["sentence"] == "Knowledge as of 2030-01-09" and out["sentence_unknown"] == "Knowledge as of unknown"
    assert out["line"] == "Knowledge as of 2030-01-09: HPO ontology release 2030-01-05, annotation release 2030-01-09."
    assert out["line_unknown"] == "Knowledge as of unknown: HPO ontology release unknown, annotation release unknown."
    assert out["for_page"] == "Knowledge as of 2030-01-09"
    assert out["for_server"] == "Knowledge as of 2031-05-07"  # a result a server computed names the server's data, not this page's index
    assert out["for_server_without_reply"] == "Knowledge as of 2030-01-09"


def test_the_csv_gets_one_line_before_the_description_of_the_columns(check):
    lines = check("knowledge")["csv"].split("\r\n")
    assert lines[:4] == ["# Genoarch results", "# engine: x", "# knowledge_as_of: 2030-01-09", "# columns: a"]
    assert lines[4:] == ["table,rank", "query,1", ""]
    assert check("knowledge")["csv_without_columns"] == "# a\r\ntable,rank\r\n"  # a file without the columns line is left as it is


def test_the_page_header_and_both_exports_carry_the_date_of_the_index(dom, mini_kb):
    meta = mini_kb.meta
    onto, ann = meta["ontology_version"], meta["annotation_header"]["version"]
    out = dom("knowledge_flow")
    assert out["page_errors"] == []
    assert out["line"] == f"Knowledge as of {later(onto, ann)}: HPO ontology release {onto}, annotation release {ann}."
    assert out["line_follows_heading"] is True
    assert out["export"]["data_notice"]["knowledge"] == f"Knowledge as of {later(onto, ann)}"
    assert set(out["export"]["data_notice"]) == {"index", "hpo_statement", "hpo_citation", "knowledge"}
    lines = out["csv"].split("\r\n")
    at = lines.index(f"# knowledge_as_of: {later(onto, ann)}")
    # INT08 (UX03-12): this scenario runs the built-in example list, so a "# input_source:" line now follows the knowledge line; the columns line follows it.
    assert lines[at + 1].startswith("# input_source: built-in example set") and lines[at + 2].startswith("# columns:")
    assert all(line.startswith("#") for line in lines[:at])


def test_the_method_page_says_in_one_sentence_that_switching_releases_is_out_of_scope(dom, mini_kb):
    meta = mini_kb.meta
    out = dom("knowledge_flow")
    note = out["release_note"]
    assert note.startswith(f"Knowledge as of {later(meta['ontology_version'], meta['annotation_header']['version'])}. ")
    assert "This page holds one data release at a time, and switching between releases is not supported in this version;" in note
    assert "web/data/data_manifest.json" in note and out["release_note_after_data_heading"] is True


# ------------------------------------------------------------------ the manifest
def test_the_committed_manifest_is_what_the_page_code_makes_from_the_committed_index(check):
    if not REAL_INDEX.exists():
        pytest.skip("real index not built (run make index)")
    made = check("manifest", indexPath=str(REAL_INDEX), calibrationPath=str(REAL_CAL))
    assert json.loads((WEB / "data" / "data_manifest.json").read_text()) == made


def test_every_value_of_the_manifest_is_one_the_metadata_already_holds():
    if not REAL_INDEX.exists():
        pytest.skip("real index not built (run make index)")
    manifest = json.loads((WEB / "data" / "data_manifest.json").read_text())
    meta = read_index(REAL_INDEX).meta
    cal = json.loads(REAL_CAL.read_text())
    assert manifest["format"] == "genoarch-data-manifest" and manifest["schema_version"] == "1.0" and manifest["read_only"] is True
    assert len(manifest["releases"]) == 1  # one release per build: switching is out of scope
    r = manifest["releases"][0]
    assert r["hpo_ontology_release"] == meta["ontology_version"] and r["hpo_annotation_release"] == meta["annotation_header"]["version"]
    assert r["knowledge_as_of"] == later(meta["ontology_version"], meta["annotation_header"]["version"])
    assert r["index_counts"] == meta["counts"] and r["index_build_date"] == "unknown" and "build_date" not in meta
    assert {s["name"]: (s["sha256"], s["bytes"], s["url"]) for s in r["sources"]} == {k: (v["sha256"], v["bytes"], v["url"]) for k, v in meta["inputs"].items()}
    c = r["calibration"]
    assert (c["created_utc"], c["variant"], c["fitted_on_cases"]) == (cal["created_utc"], cal.get("variant", "unknown"), cal["fitted_on"]["n_cases"])
    assert all(re.fullmatch(r"[0-9a-f]{64}", s["sha256"]) for s in r["sources"])


def test_a_manifest_made_from_empty_metadata_says_unknown_and_invents_nothing(check):
    r = check("manifest_missing")["releases"][0]
    assert r["knowledge_as_of"] == r["hpo_ontology_release"] == r["hpo_annotation_release"] == r["index_build_date"] == "unknown"
    assert r["index_counts"] == "unknown" and r["sources"] == "unknown"


def test_the_data_card_documents_the_manifest_and_the_new_export_key():
    card = (ROOT / "docs" / "DATA_CARD.md").read_text()
    assert "### Data manifest and \"Knowledge as of\"" in card
    for key in ("genoarch-data-manifest", "knowledge_as_of", "read_only", "sources", "calibration", "data_notice.knowledge", "# knowledge_as_of:"):
        assert key in card, key
    assert "Switching between releases is out of scope" in card
