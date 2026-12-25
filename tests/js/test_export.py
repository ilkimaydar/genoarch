"""F20: results can be saved, read back and printed.

UX01 F20: the only way out of the page was "Copy results as JSON". Now the page also makes two files with Blob downloads (no network): Download JSON, the
same text as the copy button, and Download CSV, the ranked tables with the provenance block and the research-use-only sentence in lines that start with #.
A third control, Load saved results, reads a file made by Download JSON: it checks `format` and `schema_version`, refuses anything it does not know with a
visible message, puts the phenotype list, the settings and the ruled-out diseases back, and computes the ranking again with the data in the page. A print
stylesheet leaves out the controls and keeps the phenotype list, the results, the provenance block and the research-use-only sentence.

Inputs are SYNTHETIC (the mini fixture, hand-edited copies of its exports, and one run on the committed index and calibration). DOM tests need jsdom (see
tests/js/conftest.py); the browser's own save dialog and print preview are not reachable from jsdom, so those are checked in a real browser separately.
"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REAL_INDEX = ROOT / "web" / "data" / "index.json.gz"
COMMITTED_CALIBRATION = ROOT / "web" / "data" / "calibration.json"  # the DOM tests boot the page on the mini index with this calibration
RUO = json.loads((ROOT / "web" / "data" / "method_card.json").read_text())["research_use_only"]
NAME = re.compile(r"^[A-Za-z0-9-]+\.(json|csv)$")
CSV_COLUMNS = ["table", "rank", "id", "name", "probability", "score", "z_null", "linked", "eig_bits", "p_present", "note"]
ARACHNODACTYLY, ECTOPIA, AORTIC = "HP:0001166", "HP:0001083", "HP:0002616"
ECTOPIA_OLD = "HP:0009999"  # an alternate id of ECTOPIA in the mini fixture
TERMS = [ARACHNODACTYLY, ECTOPIA, AORTIC]
LEGACY = ("The file has no format and no schema_version. Results copied before these were added cannot be loaded; "
          "copy or download them again from this page. Nothing was loaded.")


def parse_csv(text):
    """(the # lines, the header, the rows) of a CSV file made by the page, read with the standard csv module."""
    assert text.endswith("\r\n") and not text.startswith("\ufeff")
    lines = text.split("\r\n")
    n = 0
    while lines[n].startswith("#"):
        n += 1
    rows = list(csv.reader(io.StringIO("\r\n".join(lines[n:]), newline="")))
    return lines[:n], rows[0], rows[1:]


def preamble_values(lines):
    """{key: [values]} of the lines that read '# key: value' (the first line only describes the file)."""
    out = {}
    for line in lines[1:]:
        key, _, value = line[2:].partition(": ")
        out.setdefault(key, []).append(value)
    return out


def export_pair(dom, **spec):
    out = dom("export_flow", terms=spec.pop("terms", TERMS), **spec)
    assert out["page_errors"] == []
    return out, json.loads(out["downloads"][0]["text"]), out["downloads"][1]["text"]


# ------------------------------------------------------------------------------------------------------------------------------ the downloads


def test_the_downloads_are_blobs_made_in_the_browser_with_plain_names_and_no_request(dom):
    out, doc, _ = export_pair(dom)
    names = [d["name"] for d in out["downloads"]]
    assert names == ["genoarch-results-hpo-2026-01-01.json", "genoarch-results-hpo-2026-01-01.csv"]  # the mini fixture's HPO release
    assert all(NAME.match(n) for n in names)
    assert [d["type"] for d in out["downloads"]] == ["application/json;charset=utf-8", "text/csv;charset=utf-8"]
    for d in out["downloads"]:
        assert d["href_scheme"] == "blob" and d["rel"] == "noopener" and d["connected"] is True  # attached to the page while it is clicked
        assert d["size"] == len(d["text"].encode("utf-8")) and d["size"] > 1000
        assert d["name"] in d["note"] and "nothing was sent" in d["note"]
    assert out["requests_since"] == []  # no request of any kind was made for either download
    assert out["anchors_left"] == 0  # the temporary link is removed again
    assert doc["provenance"]["hpo_ontology_release"] == "2026-01-01"


def test_the_json_file_holds_the_text_that_copy_results_as_json_copies(dom):
    out, doc, _ = export_pair(dom)
    assert out["downloads"][0]["text"] == out["copy_text"] and doc == out["copy"]
    assert doc["format"] == "genoarch-result" and doc["schema_version"] == "1.0" and doc["status"] == "answered"
    assert [t["resolved_id"] for t in doc["input"]["terms"]] == TERMS


def test_the_json_file_carries_fitted_values_and_the_deprecated_calibrated_key_with_the_same_value(dom):
    # SCOPE02-008: the exported flag is fitted_values; the old key stays for one documented release (docs/DATA_CARD.md, "Deprecated key")
    out, doc, _ = export_pair(dom)
    settings = doc["settings"]
    assert isinstance(settings["fitted_values"], bool) and settings["calibrated"] is settings["fitted_values"]
    keys = list(settings)
    assert keys.index("calibrated") == keys.index("fitted_values") + 1  # same order as the Python engine's settings
    assert out["copy"]["settings"] == settings  # the copy button writes the same two keys


def test_every_download_carries_the_provenance_block_and_the_research_use_only_sentence(dom):
    out, doc, csv_text = export_pair(dom)
    assert doc["research_use_only"] == RUO and list(doc["provenance"])[:3] == ["tool", "tool_version", "tool_commit"]
    lines, _, _ = parse_csv(csv_text)
    assert lines[1] == f"# research_use_only: {RUO}"  # second line, right under the one that describes the file
    meta = preamble_values(lines)
    prov = doc["provenance"]
    for key in ("engine", "tool_version", "tool_commit", "computed_by", "hpo_ontology_release", "hpo_annotation_release", "index_build_date"):
        assert meta[key] == [str(prov[key])], key
    cal = prov["calibration"]
    assert meta["calibration_created_utc"] == [cal["created_utc"]] and meta["calibration_variant"] == [cal["variant"]]
    assert meta["calibration_fitted_on"] == [f"{cal['fitted_on']}, {cal['fitted_on_cases']} cases"]
    assert meta["format"] == ["genoarch-result"] and meta["schema_version"] == ["1.0"] and meta["status"] == [doc["status"]]
    assert meta["input_files"] == ["unknown"]  # the mini index records no source files: the value is the literal word, not a guess
    assert meta["data_notice"] == [doc["data_notice"]["index"]] and meta["hpo_statement"] == [doc["data_notice"]["hpo_statement"]]
    assert meta["hpo_citation"] == [doc["data_notice"]["hpo_citation"]]
    assert meta["ruled_out_diseases"] == ["none"]
    assert all(line.startswith("# ") for line in lines) and "\n" not in "".join(lines)


def test_the_csv_table_repeats_the_json_results_row_for_row(dom):
    _, doc, csv_text = export_pair(dom)
    lines, header, rows = parse_csv(csv_text)
    assert header == CSV_COLUMNS and all(len(r) == len(CSV_COLUMNS) for r in rows)
    assert csv_text.count("\r\n") == len(lines) + 1 + len(rows) and "\n" not in csv_text.replace("\r\n", "")
    by = {t: [r for r in rows if r[0] == t] for t in ("query", "gene", "disease", "next_phenotype", "hypothesis")}
    assert sum(len(v) for v in by.values()) == len(rows)  # no other table name
    assert [(r[1], r[2], r[3], r[10]) for r in by["query"]] == [
        (str(k + 1), t["resolved_id"], t["name"], t["role"]) for k, t in enumerate(doc["input"]["terms"])]
    assert [(int(r[1]), r[2], r[3], float(r[4])) for r in by["gene"]] == [(g["rank"], str(g["ncbi"]), g["symbol"], g["posterior"]) for g in doc["genes"]]
    assert [(int(r[1]), r[2], r[3], float(r[4]), float(r[5])) for r in by["disease"]] == [
        (d["rank"], d["id"], d["name"], d["posterior"], d["score"]) for d in doc["diseases"]]
    assert [None if r[6] == "" else float(r[6]) for r in by["disease"]] == [d["z_null"] for d in doc["diseases"]]
    assert [r[7] for r in by["disease"]] == ["; ".join(d["genes"]) for d in doc["diseases"]]
    assert [(r[2], r[3], float(r[8]), float(r[9])) for r in by["next_phenotype"]] == [
        (x["id"], x["name"], x["eig_bits"], x["p_present"]) for x in doc["next_phenotypes"]]
    assert [r[7] for r in by["next_phenotype"]] == ["; ".join(y["name"] for y in x["supports"]) for x in doc["next_phenotypes"]]
    assert [(r[3], float(r[5])) for r in by["hypothesis"]] == [(h["symbol"], h["score"]) for h in doc["hypotheses"]]
    assert len(by["gene"]) == len(doc["genes"]) > 0 and len(by["disease"]) == len(doc["diseases"]) > 0 and len(by["next_phenotype"]) > 0


def test_a_gene_with_more_linked_diseases_than_listed_says_so_in_the_note_column(pure, dom):
    _, doc, _ = export_pair(dom)
    doc["genes"][0]["n_diseases"] = len(doc["genes"][0]["diseases"]) + 4
    _, _, rows = parse_csv(pure("export_helpers", docs=[doc])["csv"][0])
    first = next(r for r in rows if r[0] == "gene")
    assert first[10] == f"{len(doc['genes'][0]['diseases']) + 4} linked diseases, the first {len(doc['genes'][0]['diseases'])} listed"


def test_a_ruled_out_disease_and_an_abstained_status_are_written_in_the_csv_lines(pure, dom):
    _, doc, _ = export_pair(dom)
    doc["status"] = "abstained"
    doc["settings"]["excluded_diseases"] = ["OMIM:100001", "ORPHA:200001"]
    lines, _, _ = parse_csv(pure("export_helpers", docs=[doc])["csv"][0])
    meta = preamble_values(lines)
    assert meta["status"] == ["abstained"] and meta["ruled_out_diseases"] == ["OMIM:100001; ORPHA:200001"]
    assert "no top gene or disease" in meta["status_note"][0] and "candidates listed for completeness" in meta["status_note"][0]
    assert lines.index("# status: abstained") + 1 == lines.index(f"# status_note: {meta['status_note'][0]}")


def test_the_downloads_on_the_committed_index_name_the_hpo_release_and_carry_the_source_hashes(dom):
    out = dom("export_flow", indexPath=str(REAL_INDEX), terms=["HP:0001166", "HP:0001083", "HP:0002616", "HP:0001519"])
    assert out["page_errors"] == []
    names = [d["name"] for d in out["downloads"]]
    assert names == ["genoarch-results-hpo-2026-09-01.json", "genoarch-results-hpo-2026-09-01.csv"] and all(NAME.match(n) for n in names)
    doc = json.loads(out["downloads"][0]["text"])
    lines, header, rows = parse_csv(out["downloads"][1]["text"])
    meta = preamble_values(lines)
    files = doc["provenance"]["input_files"]
    assert len(files) == 4 and all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in files)
    assert meta["input_file_sha256"] == [f"{f['name']} {f['sha256']}" for f in files] and "input_files" not in meta
    assert meta["hpo_ontology_release"] == ["2026-09-01"] and meta["hpo_annotation_release"] == ["2026-09-02"]
    assert meta["hpo_statement"][0].startswith("This product uses the Human Phenotype Ontology (ontology release 2026-09-01, annotation release 2026-09-02).")
    assert header == CSV_COLUMNS and len([r for r in rows if r[0] == "disease"]) == 20 and len([r for r in rows if r[0] == "gene"]) == 20


def test_the_new_controls_are_native_buttons_the_keyboard_reaches_and_the_messages_are_live(dom):
    out = dom("export_flow", terms=TERMS, buttons=[])
    for key in ("download-json", "download-csv", "copy-json", "load-saved"):
        c = out["controls"][key]
        assert c["tag"] == "BUTTON" and c["type"] == "button" and c["tabindex"] is None and not c["disabled"] and not c["hidden"], key
        assert c["described_exists"] in (None, True), key
    assert out["controls"]["download-json"]["label"] == "Download JSON" and out["controls"]["download-csv"]["label"] == "Download CSV"
    assert out["controls"]["load-saved"]["label"] == "Load saved results" and out["controls"]["load-saved"]["inside_results"] is False
    assert out["controls"]["download-json"]["inside_results"] and out["controls"]["download-csv"]["inside_results"]  # shown only when there is a result
    assert out["file_input"] == {"tag": "INPUT", "type": "file", "accept": ".json,application/json", "hidden": True, "label": "Saved results file"}
    # a button is described by one short sentence, not by the whole paragraph under it
    assert out["controls"]["download-json"]["described_text"] == out["controls"]["download-csv"]["described_text"]
    assert out["controls"]["download-json"]["described_text"] == "A download is made in this browser from the result shown and is not sent anywhere."
    assert out["controls"]["load-saved"]["described_text"] == ("Load saved results reads a file made by Download JSON on this page. "
                                                              "The file is read in this browser and is not sent anywhere.")
    assert out["note_role"]["copy_note"][0] == "status"  # the line that says what a download or a copy did is a live region
    assert "not sent anywhere" in out["note_role"]["export_note"] and "print" in out["note_role"]["export_note"]
    assert "not sent anywhere" in out["note_role"]["load_note"]


# ------------------------------------------------------------------------------------------------------------------------------ CSV and names


def test_csv_cells_are_quoted_and_a_text_cell_cannot_start_a_formula(pure):
    cells = ["plain", "a,b", 'say "hi"', "line\nbreak", " padded ", "=1+1", "+1", "-1+1", "@SUM(A1)", "\tx", "\rx", "HP:0001166", "", -1.5, 0, 1e-10, None]
    assert pure("export_helpers", cells=cells)["cells"] == [
        "plain", '"a,b"', '"say ""hi"""', '"line\nbreak"', '" padded "', "'=1+1", "'+1", "'-1+1", "'@SUM(A1)", "'\tx", '"\'\rx"', "HP:0001166", "", "-1.5",
        "0", "1e-10", ""]


def test_a_hostile_name_in_a_result_cannot_break_or_inject_into_the_csv(pure, dom):
    _, doc, _ = export_pair(dom)
    evil = '=HYPERLINK("http://example.invalid","x")'
    doc["diseases"][0]["name"] = evil
    doc["genes"][0]["symbol"] = "@evil"
    doc["input"]["terms"][0]["name"] = "-2+3\nsecond line, with a comma"
    doc["data_notice"]["hpo_statement"] = "line one\r\nline two"
    doc["provenance"]["hpo_ontology_release"] = "a\nb"
    lines, header, rows = parse_csv(pure("export_helpers", docs=[doc])["csv"][0])
    assert header == CSV_COLUMNS and all(len(r) == 11 for r in rows)
    assert next(r for r in rows if r[0] == "disease")[3] == "'" + evil  # the guard apostrophe; the quotes survive the round trip
    assert next(r for r in rows if r[0] == "gene")[3] == "'@evil"
    assert next(r for r in rows if r[0] == "query")[3] == "'-2+3\nsecond line, with a comma"
    meta = preamble_values(lines)
    assert meta["hpo_statement"] == ["line one line two"] and meta["hpo_ontology_release"] == ["a b"]  # a # line never spans two lines
    assert all(line.startswith("# ") for line in lines) and "\n" not in "".join(lines)


def test_file_names_hold_only_letters_digits_and_hyphens_whatever_the_release_says(pure):
    def doc(release):
        return {"provenance": {"hpo_ontology_release": release}}
    cases = [(doc("2026-09-01"), "json"), (doc("unknown"), "json"), ({}, "csv"), ({"provenance": {}}, "csv"), (doc(42), "csv"), (doc(""), "csv"),
             (doc("../../etc/passwd"), "json"), (doc('a b\\c:d*e?"<>|'), "json"), (doc("é ü 日本語"), "csv"), (doc("x" * 500), "json"), (doc("  ---  "), "csv"),
             (doc("2026-09-01"), "JSON"), (doc("2026-09-01"), ""), (doc("2026-09-01"), "../x")]
    names = pure("export_helpers", names=[{"doc": d, "ext": e} for d, e in cases])["names"]
    assert names == ["genoarch-results-hpo-2026-09-01.json", "genoarch-results.json", "genoarch-results.csv", "genoarch-results.csv", "genoarch-results.csv",
                     "genoarch-results.csv", "genoarch-results-hpo-etc-passwd.json", "genoarch-results-hpo-a-b-c-d-e.json", "genoarch-results.csv",
                     "genoarch-results-hpo-" + "x" * 40 + ".json", "genoarch-results.csv", "genoarch-results-hpo-2026-09-01.json",
                     "genoarch-results-hpo-2026-09-01.txt", "genoarch-results-hpo-2026-09-01.x"]
    assert all(re.fullmatch(r"[A-Za-z0-9-]+\.[a-z]+", n) and len(n) <= 80 for n in names)


# ------------------------------------------------------------------------------------------------------------------------------ reading a saved file


def saved_doc(dom):
    return export_pair(dom)[1]


def read(pure, doc_or_text, name="case"):
    text = doc_or_text if isinstance(doc_or_text, str) else json.dumps(doc_or_text)
    (r,) = pure("export_helpers", calibrationPath=str(COMMITTED_CALIBRATION), texts=[{"name": name, "text": text}])["read"]
    return r


def refused(r, message):
    assert r["ok"] is False and r["message"] == message and r["message"].endswith("Nothing was loaded.")
    assert r["terms"] == [] and r["excluded"] == [] and r["settings"] == {} and r["saved"] is None


def test_a_file_made_by_download_json_is_read_back(pure, dom):
    doc = saved_doc(dom)
    r = read(pure, doc)
    assert r["ok"] is True and [(t["id"], t["status"]) for t in r["terms"]] == [(t, "present") for t in TERMS]
    assert r["message"] == ("Loaded 3 phenotypes (3 present, 0 absent), the settings and 0 ruled-out diseases from the saved file, "
                            "in place of the current list. The ranking was computed again here.")
    assert r["settings"] == {"mode": doc["settings"]["mode"], "universe": doc["settings"]["universe"], "beta": doc["settings"]["beta"],
                             "null_samples": doc["settings"]["null_samples"]}
    assert r["saved"]["status"] == "answered" and r["saved"]["diseases"] == [[d["id"], d["posterior"]] for d in doc["diseases"]][:20]
    assert r["notes"] == [] and r["skipped"] == []
    assert read(pure, "\ufeff" + json.dumps(doc))["ok"] is True  # a byte-order mark in front is ignored


def test_a_file_that_is_not_a_results_file_this_page_knows_is_refused_with_a_message(pure, dom):
    doc = saved_doc(dom)

    def without(*keys):
        return {k: v for k, v in doc.items() if k not in keys}
    refused(read(pure, "this is not json"), "The file is not valid JSON. Nothing was loaded.")
    refused(read(pure, ""), "The file is not valid JSON. Nothing was loaded.")
    refused(read(pure, "[1, 2]"), "The file is JSON but not a results file: it is not an object. Nothing was loaded.")
    refused(read(pure, "null"), "The file is JSON but not a results file: it is not an object. Nothing was loaded.")
    refused(read(pure, without("format", "schema_version")), LEGACY)
    refused(read(pure, without("format")), "The file has no format field, so it is not a results file made by this page. Nothing was loaded.")
    refused(read(pure, dict(doc, format="other-format")),
            'The file is not a Genoarch results file: its format is "other-format", not "genoarch-result". Nothing was loaded.')
    refused(read(pure, without("schema_version")), "The file has no schema_version; this page reads schema_version 1.0 only. Nothing was loaded.")
    refused(read(pure, dict(doc, schema_version="2.0")), 'The file has schema_version "2.0"; this page reads schema_version 1.0 only. Nothing was loaded.')
    refused(read(pure, dict(doc, schema_version="1.1")), 'The file has schema_version "1.1"; this page reads schema_version 1.0 only. Nothing was loaded.')
    refused(read(pure, dict(doc, schema_version=1)), "The file has schema_version 1; this page reads schema_version 1.0 only. Nothing was loaded.")
    refused(read(pure, dict(doc, schema_version=None)), "The file has schema_version null; this page reads schema_version 1.0 only. Nothing was loaded.")
    refused(read(pure, without("input")), "The file has no input.terms list, so it holds no phenotypes to restore. Nothing was loaded.")
    refused(read(pure, dict(doc, input={"terms": "HP:0001166"})), "The file has no input.terms list, so it holds no phenotypes to restore. Nothing was loaded.")
    refused(read(pure, dict(doc, input=dict(doc["input"], terms=[]))), "The file holds no phenotype this page can use. Nothing was loaded.")


def test_the_limits_on_a_saved_file_are_stated_and_enforced(pure, dom):
    doc = saved_doc(dom)
    consts = pure("export_helpers")["constants"]
    assert consts["SAVED_MAX_BYTES"] == 5000000 and consts["SAVED_MAX_TERMS"] == 300 and consts["SUPPORTED"] == ["1.0"]
    assert consts["FORMAT"] == "genoarch-result" and consts["SCHEMA_VERSION"] == "1.0"
    term = doc["input"]["terms"][0]
    refused(read(pure, dict(doc, input=dict(doc["input"], terms=[term] * 301))),
            "The file lists 301 phenotypes; this page reads at most 300. Nothing was loaded.")
    assert read(pure, dict(doc, input=dict(doc["input"], terms=[term] * 300)))["ok"] is True
    refused(read(pure, dict(doc, settings=dict(doc["settings"], excluded_diseases=["OMIM:100001"] * 201))),
            "The file lists 201 ruled-out diseases; this page reads at most 200. Nothing was loaded.")
    refused(read(pure, "x" * 5000001), "The file is larger than 5 MB, far more than a results file from this page. Nothing was loaded.")


def test_entries_the_page_cannot_use_are_named_with_the_reason_and_the_rest_is_loaded(pure, dom):
    doc = saved_doc(dom)
    terms = [doc["input"]["terms"][0], "just text", {"role": "maybe", "input_id": ARACHNODACTYLY}, {"role": "present", "input_id": "HP:9999999"},
             {"role": "present", "resolved_id": "not an id"}, {"role": "present"}, {"role": "absent", "input_id": ECTOPIA_OLD}]
    r = read(pure, dict(doc, input=dict(doc["input"], terms=terms)))
    assert r["ok"] is True
    assert [(t["id"], t["status"], t["input_id"]) for t in r["terms"]] == [(ARACHNODACTYLY, "present", None), (ECTOPIA, "absent", ECTOPIA_OLD)]
    assert [(s["token"], s["reason"]) for s in r["skipped"]] == [
        ("entry 2", "it is not an object"), (ARACHNODACTYLY, "its role is not present or absent"),
        ("HP:9999999", "not in this index (an unknown identifier, or a term newer than this HPO release)"),
        ("not an id", "not a valid HPO identifier"), ("entry 6", "it has no identifier")]
    assert "Loaded 2 phenotypes (1 present, 1 absent)" in r["message"] and "Skipped 5 entries: entry 2 (it is not an object); " in r["message"]
    nothing = read(pure, dict(doc, input=dict(doc["input"], terms=["x", {"role": "present", "input_id": "HP:9999999"}])))
    refused(nothing, "The file holds no phenotype this page can use. Skipped 2 entries: entry 1 (it is not an object); HP:9999999 (not in this index "
                     "(an unknown identifier, or a term newer than this HPO release)). Nothing was loaded.")


def test_settings_the_page_does_not_offer_are_left_out_and_said(pure, dom):
    doc = saved_doc(dom)
    edited = dict(doc["settings"], mode="symmetric", universe="omim", beta=0.5, null_samples=50, excluded_diseases=["OMIM:100001", "OMIM:404"])
    ok = read(pure, dict(doc, settings=edited))
    assert ok["settings"] == {"mode": "symmetric", "universe": "omim", "beta": 0.5, "null_samples": 50} and [d["id"] for d in ok["excluded"]] == ["OMIM:100001"]
    # the file still holds the temperature fitted for its own mode and sources, which is not the one for the settings put in by hand above: the page says so
    assert ok["notes"][0] == "Ruled-out disease not in this index and left out: OMIM:404." and len(ok["notes"]) == 2
    assert ok["notes"][1].startswith("This page's data differs from the file's (fitted temperature T: the file says ")
    bad = read(pure, dict(doc, settings=dict(doc["settings"], mode="fancy", universe="__proto__", beta=-1, null_samples=1.5)))
    assert bad["ok"] is True and bad["settings"] == {}
    assert [n for n in bad["notes"] if "stays" in n] == [
        'The saved similarity ("fancy") is not one this page offers, so the page\'s setting stays.',
        'The saved disease sources ("__proto__") are not ones this page offers, so the page\'s setting stays.',
        "The saved absent weight is not a number of at least 0, so the page's setting stays.",
        "The saved number of random patients is not a whole number from 0 to 1000, so the page's setting stays."]


def test_a_file_made_with_other_data_says_where_the_data_differ(pure, dom):
    doc = saved_doc(dom)
    doc["provenance"]["hpo_ontology_release"] = "2020-01-01"
    doc["provenance"]["calibration"]["created_utc"] = "2020-02-02T00:00:00Z"
    doc["settings"]["T"] = doc["settings"]["T"] * 2
    r = read(pure, doc)
    assert r["ok"] is True
    (note,) = r["notes"]
    assert note.startswith("This page's data differs from the file's (HPO ontology release: the file says 2020-01-01, this page uses 2026-01-01; ")
    assert "calibration file: the file says 2020-02-02T00:00:00Z, this page uses 2026-11-18T22:54:03Z" in note and "fitted temperature T: the file says" in note
    assert note.endswith("so the ranking, which is computed again here, can differ from the saved one.")
    assert note in r["message"] and "HPO annotation release" not in note  # only what differs is named
    plain = read(pure, saved_doc(dom))
    assert plain["notes"] == []


def test_the_new_ranking_is_compared_with_the_saved_one_to_a_stated_tolerance(pure):
    saved = {"status": "answered", "diseases": [["OMIM:1", 0.6], ["OMIM:2", 0.3], ["OMIM:3", 0.1]]}

    def res(*rows, status="answered"):
        return {"status": status, "diseases": [{"id": i, "posterior": p} for i, p in rows]}
    same = res(("OMIM:1", 0.6 + 1e-12), ("OMIM:2", 0.3), ("OMIM:3", 0.1))
    swapped = res(("OMIM:2", 0.3), ("OMIM:1", 0.6), ("OMIM:3", 0.1))
    moved = res(("OMIM:1", 0.6), ("OMIM:2", 0.31), ("OMIM:3", 0.1))
    abstained = res(("OMIM:1", 0.6), ("OMIM:2", 0.3), ("OMIM:3", 0.1), status="abstained")
    pairs = [(saved, same), (saved, swapped), (saved, moved), (saved, abstained), (saved, res(("OMIM:1", 0.6))), ({"diseases": []}, same), (None, same)]
    out = pure("export_helpers", compare=[{"saved": a, "res": b} for a, b in pairs])["compare"]
    assert out[0] == {"checked": True, "same": True, "compared": 3, "message": "The new ranking matches the saved one (3 diseases compared)."}
    assert out[1]["same"] is False and out[1]["message"] == "The new ranking differs from the saved one: rank 1 is OMIM:2 now and OMIM:1 in the file."
    assert out[2]["same"] is False and out[2]["message"] == "The new ranking differs from the saved one: the probability of OMIM:2 differs."
    assert out[3]["same"] is False and out[3]["message"] == "The new ranking differs from the saved one: the status is abstained now and answered in the file."
    assert out[4] == {"checked": True, "same": True, "compared": 1, "message": "The new ranking matches the saved one (1 disease compared)."}
    assert out[5]["checked"] is False and out[6]["checked"] is False and out[5]["message"] == ""


# ------------------------------------------------------------------------------------------------------------------------------ loading in the page


def flow(dom, steps, **spec):
    out = dom("load_flow", steps=steps, **spec)
    assert out["page_errors"] == []
    return out


MAKE = {"name": "make", "set_terms": [ARACHNODACTYLY, ECTOPIA_OLD, AORTIC], "absent": [2],
        "settings": {"universe": "omim", "mode": "symmetric", "beta": 0.5, "null_samples": 50}}


def test_a_saved_file_restores_phenotypes_settings_and_ruled_out_diseases_and_computes_the_ranking_again(dom):
    out = flow(dom, [MAKE, {"name": "rule", "rule_out": 0, "save": True}, {"name": "reset", "reset": True}, {"name": "load", "file": {"saved": True}}])
    made, reset, loaded = out["steps"][1], out["steps"][2], out["steps"][3]
    assert [t["status"] for t in made["terms"]] == ["present", "present", "absent"] and len(made["excluded"]) == 1
    assert made["controls"] == {"universe": "omim", "mode": "symmetric", "beta": "0.5", "null_samples": "50"}
    assert reset["terms"] == [] and reset["excluded"] == [] and reset["controls"]["mode"] != "symmetric" and reset["results_hidden"] is True
    # the list, the settings and the ruled-out disease are back, and the ranking on the page is the one the file was made from
    assert loaded["terms"] == made["terms"] and loaded["excluded"] == made["excluded"] and loaded["controls"] == made["controls"]
    assert loaded["results_hidden"] is False and loaded["summary"] == made["summary"] and loaded["top_diseases"] == made["top_diseases"]
    assert "HP:0009999 is an obsolete or alternate identifier, replaced by HP:0001083." in loaded["terms"][1]["text"]
    n = len(json.loads(out["saves"][0]["text"])["diseases"])
    assert loaded["input_status"] == (
        "Loaded 3 phenotypes (2 present, 1 absent), the settings and 1 ruled-out disease from the saved file, in place of the current list. "
        f"The ranking was computed again here. The new ranking matches the saved one ({n} diseases compared).")
    assert loaded["focus"] == "load-saved" and out["opened_by_button"] == 1  # the button opened the file field and kept the keyboard position
    assert loaded["requests"] == made["requests"]  # nothing was requested to read a file or to compute again


def test_loading_a_file_and_saving_again_gives_the_same_file(dom):
    out = flow(dom, [MAKE, {"name": "rule", "rule_out": 0, "save": True}, {"name": "reset", "reset": True}, {"name": "load", "file": {"saved": True}},
                     {"name": "again", "save": True}])
    first, second = out["saves"]
    assert first["name"] == second["name"] and NAME.match(first["name"])
    assert first["text"] == second["text"]  # the same bytes: nothing is lost or added by the round trip


def test_a_file_the_page_refuses_changes_nothing_and_says_why_in_the_status_line(dom):
    steps = [{"name": "make", "set_terms": TERMS, "save": True}]
    saved = flow(dom, steps)["saves"][0]["text"]
    doc = json.loads(saved)
    refusals = [("unknown schema", json.dumps(dict(doc, schema_version="2.0")),
                 'The file has schema_version "2.0"; this page reads schema_version 1.0 only. Nothing was loaded.'),
                ("legacy", json.dumps({k: v for k, v in doc.items() if k not in ("format", "schema_version")}), LEGACY),
                ("not json", "{broken", "The file is not valid JSON. Nothing was loaded."),
                ("too big", "x" * 5000001, "The file is larger than 5 MB, far more than a results file from this page. Nothing was loaded.")]
    steps = [{"name": "make", "set_terms": TERMS, "settings": {"mode": "symmetric"}}]
    out = flow(dom, steps + [{"name": n, "file": {"name": "saved-results.json", "text": t}} for n, t, _ in refusals])
    before = out["steps"][0]
    for step, (name, _, message) in zip(out["steps"][1:], refusals):
        assert step["name"] == name and step["input_status"] == message, name
        assert step["terms"] == before["terms"] and step["controls"] == before["controls"] and step["excluded"] == before["excluded"], name
        assert step["summary"] == before["summary"] and step["results_hidden"] is False and step["requests"] == before["requests"], name


def test_the_message_after_choosing_a_file_is_in_the_live_region_under_the_search_box(dom):
    out = dom("paste_flow", steps=[{"name": "idle", "text": "no ids here, just a phrase"}])
    status = out["status_line"]
    assert status["present"] and status["role"] == "status" and status["live"] == "polite"  # the line the load and refusal messages are written to


def test_a_file_whose_ranking_differs_from_the_new_one_says_so(dom):
    saved = flow(dom, [{"name": "make", "set_terms": TERMS, "save": True}])["saves"][0]["text"]
    doc = json.loads(saved)
    top = doc["diseases"][0]
    changed = json.loads(saved)
    changed["diseases"][0]["posterior"] = top["posterior"] / 2
    older = json.loads(saved)
    older["provenance"]["hpo_ontology_release"] = "2020-01-01"
    out = flow(dom, [{"name": "make", "set_terms": TERMS}, {"name": "changed", "file": {"text": json.dumps(changed)}},
                     {"name": "older", "file": {"text": json.dumps(older)}}])
    _, changed_step, older_step = out["steps"]
    assert changed_step["input_status"].endswith(f"The new ranking differs from the saved one: the probability of {top['id']} differs.")
    assert changed_step["terms"] and changed_step["results_hidden"] is False  # the page shows the new ranking, never the saved one
    assert "This page's data differs from the file's (HPO ontology release: the file says 2020-01-01, this page uses 2026-01-01)" in older_step["input_status"]
    assert older_step["input_status"].endswith(f"The new ranking matches the saved one ({len(doc['diseases'])} diseases compared).")


# ------------------------------------------------------------------------------------------------------------------------------ print stylesheet


def print_block():
    css = (ROOT / "web" / "css" / "app.css").read_text()
    start = css.index("@media print")
    depth, i = 0, css.index("{", start)
    begin = i + 1
    while True:
        depth += css[i] == "{"
        depth -= css[i] == "}"
        if depth == 0:
            return css[begin:i]
        i += 1


def hidden_selectors(block):
    """The selectors of the rules in the print block that declare display: none."""
    found = []
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", block):
        if re.search(r"(^|;|\s)display:\s*none\s*(;|$)", body.strip()) and not selectors.strip().startswith("@"):
            found += [s.strip() for s in selectors.split(",") if s.strip()]
    return found


def test_the_print_stylesheet_leaves_out_the_controls_and_keeps_what_the_printout_needs(dom):
    block = print_block()
    hidden = hidden_selectors(block)
    must_hide = [".skip", ".nav", ".search", "#term-help", "#input-status", ".term-tools", "#make-link", "#load-saved", "#permalink-box", ".examples",
                 "details.settings", ".copy-row", "#download-json", "#download-csv", "#copy-json", "#export-note", "#show-candidates", ".remove",
                 "#term-list .remove", "table.diseases td:last-child", "table.next td:last-child", ".footer .links"]
    must_print = ["h1", ".lede", "#data-line", ".brand", "#term-list", "#term-count", "#absent-note", "#summary", "#results-title", "#gene-list",
                  "#disease-list", "#next-list", "#hyp-list", "#ev-table", "#provenance", "#prov-title", "#prov-ruo", "#prov-list", ".footer", ".ruo-footer",
                  "#footer-versions", "#refusal-text", "#excluded-box", ".seg"]
    out = dom("print_css", hidden=hidden, must_print=must_print, must_hide=must_hide)
    assert out["page_errors"] == [] and out["bad_selectors"] == [] and len(hidden) >= 20
    for sel, info in out["must_print"].items():
        assert info["count"] > 0, f"{sel} is not on the page"
        assert info["hidden_by"] == [], f"the print stylesheet hides {sel} through {info['hidden_by']}"
    for sel, info in out["must_hide"].items():
        assert info["count"] > 0 and info["uncovered"] == 0, f"{sel} is not left out of the printout"
    # the Present and Absent options print as the word of the one that is selected (checked radio), not as two options
    assert ".seg-opt input:not(:checked) + span" in hidden
    assert "break-inside: avoid" in block and "display: table-header-group" in block and "print-color-adjust: exact" in block and "@page" in block


def test_the_notes_under_the_link_and_download_controls_keep_their_space():
    """Found in a real browser: .note has a negative top margin and came later in the stylesheet than .link-note and .export-note, so the notes under the
    link, load and download controls sat tight under them. The two rules now come after .note and name both classes."""
    css = (ROOT / "web" / "css" / "app.css").read_text()
    html = (ROOT / "web" / "index.html").read_text()
    general = css.index("\n.note {")
    for selector in (".note.link-note", ".note.export-note"):
        at = css.index(selector)
        assert at > general, f"{selector} must come after the general .note rule"
        assert re.search(re.escape(selector) + r"[^{]*\{\s*margin:\s*8px 0 0", css[at:at + 200])
    for note_id, classes in (("link-note", "note link-note"), ("load-note", "note link-note"), ("export-note", "note export-note")):
        assert f'<p id="{note_id}" class="{classes}">' in html, note_id


def test_the_print_rules_sit_in_one_media_block_so_the_screen_view_is_untouched():
    css = (ROOT / "web" / "css" / "app.css").read_text()
    assert css.count("@media print") == 1 and css.rstrip().endswith("}")
    screen = css.replace(print_block(), "")
    assert not re.search(r"\.copy-row[^{}]*\{[^{}]*display:\s*none", screen) and not re.search(r"\.term-tools[^{}]*\{[^{}]*display:\s*none", screen)


# ------------------------------------------------------------------------------------------------------------------------------ the documents


def data_card_section(title):
    text = (ROOT / "docs" / "DATA_CARD.md").read_text()
    start = text.index(f"### {title}")
    end = text.index("\n## ", start) if "\n## " in text[start:] else len(text)
    nxt = text.find("\n### ", start + 5)
    return text[start:min(end, nxt) if nxt != -1 else end]


def test_the_data_card_describes_the_csv_columns_and_lines_the_page_writes(dom):
    section = data_card_section("Files the page makes and reads")
    documented = re.findall(r"^\| `(\w+)` \|", section, flags=re.M)
    assert documented == CSV_COLUMNS
    _, _, csv_text = export_pair(dom, terms=TERMS)
    lines, header, _ = parse_csv(csv_text)
    assert header == CSV_COLUMNS
    line_keys = [k for k in preamble_values(lines)]
    for key in line_keys:
        assert f"`{key}`" in section, f"the line '# {key}:' is not described in the Data card"
    for sentence in ("5 MB", "300 phenotypes", "200 ruled-out", "`1.0`", "no date or time", "UTF-8 without a byte-order mark", "CRLF"):
        assert sentence in section, sentence


def test_the_data_card_states_the_link_format_the_page_makes(dom):
    section = data_card_section("Phenotype link")
    assert "#analyze?v=1&present=HP:0001166,HP:0001083&absent=HP:0001250" in section and "300 entries" in section
    out = dom("permalink_flow", steps=[{"name": "make", "click": "#make-link"}])
    url = next(s for s in out["steps"] if s["name"] == "make")["url"]
    assert "#analyze?v=1&present=" in url
