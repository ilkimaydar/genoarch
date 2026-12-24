"""F31, F36: the page with a worker, in jsdom.

jsdom has no Worker, so the DOM tests of earlier work run the page on its main thread (the fallback). Here the page gets a Worker that runs web/js/worker.js
in a real second thread (tests/js/worker_host.mjs): the index is decoded and the engine built there, the first ranking comes without random patients and is
marked provisional, and the abstention test follows after an idle time or on request. What a user sees and what the export holds are checked against the
main-thread page. The DOM tests need jsdom (see tests/js/conftest.py). Inputs are the HPO ids of the synthetic mini fixture.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ABSTAIN = ["HP:0001083", "HP:0000545"]  # p = 1.000 with the shipped calibration and 100 random patients: the test abstains
ANSWER = ["HP:0001166", "HP:0001083"]  # p = 0.010: answered
ABSTAIN_LINK = "#analyze?v=1&present=" + ",".join(ABSTAIN)
WITHHELD = "withheld until the abstention test has finished"
FINAL_STATUSES = {"answered", "abstained"}


# ------------------------------------------------------------------ the first result is provisional
def test_the_first_result_is_provisional_names_no_gene_or_disease_and_cannot_be_exported(dom):
    out = dom("provisional_flow")
    assert out["page_errors"] == []
    p = out["provisional"]
    assert p["data_status"] == "pending" and p["result_status"] == "pending"
    # the notice says what is missing and what follows from it; the rows keep their place so that nothing jumps when the final result arrives
    assert p["banner_hidden"] is False and p["banner_text"].startswith("Provisional ranking: the abstention test has not finished")
    assert "no top gene or disease is named" in p["banner_text"] and "cannot be exported" in p["banner_text"]
    assert p["run_button_hidden"] is False and p["run_button_disabled"] is None
    assert p["top_gene_row"] == WITHHELD and p["top_disease_row"] == WITHHELD
    assert p["summary_labels"][:3] == ["Top gene", "Top disease", "Open-world test"]
    assert p["open_world_row"].startswith("Not run yet.") and p["refusal_hidden"] is True
    # nothing the user could mistake for an answer is announced: no gene or disease named, no "Ranking updated"
    assert "Top gene" not in (p["announce"] or "") and "Ranking updated" not in (p["announce"] or "")
    assert p["z_cells"] and all(c == "" for c in p["z_cells"])  # no standardized score without the test
    assert p["disease_rows"] > 0 and p["gene_rows"] > 0 and p["candidates_hidden"] is False  # the tables hold the final ranking's numbers (test_worker.py)
    # the three export controls say they are off, and pressing them says why and exports nothing
    assert p["export_disabled"] == ["true", "true", "true"]
    assert (
        out["copy_refused"]["clipboard_added"] == 0
        and out["copy_refused"]["note"].startswith("This result is provisional: the abstention test has not finished.")
    )
    assert out["download_refused"]["files_added"] == 0 and out["download_refused"]["note"].startswith("This result is provisional")
    assert out["evidence_rows"] > 0  # the evidence of a selected disease can still be read


def test_the_button_runs_the_test_and_the_final_result_replaces_the_provisional_one(dom):
    out = dom("provisional_flow")
    r = out["running"]
    assert r["null_status"] == "Computing abstention test…" and r["run_button_disabled"] == "true" and r["data_status"] == "pending"
    assert r["banner_text"].endswith("Computing abstention test…")
    f = out["final"]
    assert f["data_status"] == "answered" and f["result_status"] == "answered"  # the Marfan-like example does not abstain (see test_refusal_state.py)
    assert f["null_status"] == "" and f["banner_hidden"] is True and f["export_disabled"] == [None, None, None] and f["copy_note"] in (None, "")
    # IMP12 wording on the merged page (IMP19 wrote "model confidence").
    assert f["top_gene_row"] != WITHHELD and f["top_disease_row"] != WITHHELD and "probability derived from disease posteriors" in f["top_gene_row"]
    assert f["open_world_row"].startswith("Better than random phenotype sets") and "Ranking updated." in (f["announce"] or "")
    assert f["z_cells"] and all(c != "" for c in f["z_cells"])
    # the keyboard user who pressed the button (which has gone with the notice) is put on the results heading, not left on the document
    assert f["active"]["id"] == "results-title"
    # the export holds the final result, never the word "pending"
    doc = out["export"]
    assert doc["status"] == "answered" and "pending" not in json.dumps(doc)
    assert doc["uncertainty"]["open_world"]["samples"] > 0 and doc["settings"]["null_samples"] > 0


def test_the_final_result_has_the_same_table_rows_as_the_provisional_one(dom):
    out = dom("provisional_flow")
    p, f = out["provisional"], out["final"]
    assert (p["gene_rows"], p["disease_rows"], p["next_rows"], p["hyp_rows"]) == (f["gene_rows"], f["disease_rows"], f["next_rows"], f["hyp_rows"])
    assert p["summary_labels"][:3] == f["summary_labels"][:3]


def test_a_patient_who_abstains_never_sees_a_top_gene_or_disease_named_at_any_moment(dom):
    """The first step has no random patients, so it would say "answered" for every patient. It must not show or announce a headline: the final result of this
    patient is an abstention, and a gene named for a second would be the very thing the abstention is there to prevent."""
    out = dom("provisional_flow", hash=ABSTAIN_LINK)
    assert out["page_errors"] == []
    assert out["provisional"]["top_gene_row"] == WITHHELD and out["provisional"]["top_disease_row"] == WITHHELD
    f = out["final"]
    assert f["data_status"] == "abstained" and f["refusal_hidden"] is False and f["candidates_hidden"] is True and f["evidence_hidden"] is True
    assert "Top gene" not in f["summary_labels"] and "Top disease" not in f["summary_labels"]
    assert (f["announce"] or "").startswith("Result updated. No top gene or disease is shown")
    export = out["export"]
    gene, disease = export["genes"][0]["symbol"], export["diseases"][0]["name"]
    # everything the user could read, at every change, from the first ranking to the last
    for where in ("summary", "announce", "status", "null_status", "banner"):
        for line in out["logs"][where]:
            assert gene not in line and disease not in line, f"{where}: {line[:120]}"
    assert export["status"] == "abstained" and "pending" not in json.dumps(export)


def test_the_show_candidates_choice_survives_the_provisional_step_of_the_next_analysis(dom):
    """F01 keeps "Show candidates anyway" while the status stays abstained. The provisional result in between is neither answered nor abstained and must
    not reset the choice: every step of the flow (abstained, unfolded, another permutation size, answered, abstained again) reads the same with a worker."""
    main = dom("refusal_flow", abstain_terms=ABSTAIN, answer_terms=ANSWER)
    worker = dom("refusal_flow", abstain_terms=ABSTAIN, answer_terms=ANSWER, workers=True, idleMs=5)
    assert worker["steps"] == main["steps"]
    assert worker["steps"]["abstained"]["result_status"] == "abstained" and worker["steps"]["abstained"]["candidates_hidden"] is True


# ------------------------------------------------------------------ the idle time, the settings box, and edits in between
def test_the_abstention_test_starts_by_itself_after_the_idle_time_and_says_so_in_a_live_region(dom):
    out = dom("idle_flow")
    assert out["page_errors"] == [] and out["idle_ms"] == 150
    # IMP12 (F05): the page starts empty, and its first run of the empty list writes `hidden` on the results block that is already hidden. A MutationObserver
    # counts that write as a change and the scenario reads the block at that moment, so the log may begin with one "hidden". A probe run by INT03 that also
    # logged the attribute name and old value saw exactly that: one `hidden` record about 200 ms after boot, old value already hidden, no data-status; then
    # `hidden` and `data-status` set together at the first ranking, which read pending; then answered after the idle time.
    # That is the empty page, not a result: the first state of a SHOWN result must be pending, no shown state may come before it, and the log must end final.
    statuses = out["statuses"]
    shown = [s for s in statuses if s != "hidden"]
    assert shown and shown[0] == "pending" and statuses[-1] in FINAL_STATUSES
    assert statuses[: len(statuses) - len(shown)] == ["hidden"] * (len(statuses) - len(shown))  # "hidden" only ever comes first, as the empty start
    assert len(statuses) - len(shown) <= 1  # consecutive equal states are logged once, so the empty start is one entry at most
    log = out["null_status_log"]
    assert "Computing abstention test…" in log and log[-1] == ""  # said when the test starts, emptied when the result is in
    assert out["final"]["data_status"] in FINAL_STATUSES and out["final"]["export_disabled"] == [None, None, None]


def test_the_live_region_for_the_test_is_in_the_page_before_any_result_and_empty():
    html = (ROOT / "web" / "index.html").read_text()
    m = re.search(r'<p id="null-status"[^>]*></p>', html)
    assert m and 'role="status"' in m.group(0) and 'aria-live="polite"' in m.group(0) and 'class="sr-only"' in m.group(0)
    # outside the results block, which is hidden until there is a result: a live region that appears together with its text is not announced everywhere
    assert html.index('id="null-status"') < html.index('<div id="results"')


def test_run_the_test_only_on_request_keeps_the_ranking_provisional_until_the_button_is_pressed(dom):
    out = dom("manual_flow", terms=ANSWER)
    assert out["checkbox"]["checked"] is True and out["checkbox"]["described_by"] == "null-manual-note"
    assert "provisional" in out["checkbox"]["note"] and "cannot be exported" in out["checkbox"]["note"]
    w = out["waiting"]  # 500 ms later, far beyond the idle time of 60 ms
    assert w["data_status"] == "pending" and w["null_status"].startswith("Provisional ranking. The abstention test runs when you press Run abstention test now")
    assert w["banner_text"].endswith("It runs when you press the button.") and w["run_button_hidden"] is False
    assert out["final"]["data_status"] == "answered" and out["final"]["export_disabled"] == [None, None, None]
    assert out["unticked"] is False and out["page_errors"] == []


def test_an_edit_while_the_test_runs_drops_the_old_test_and_the_page_ends_on_the_new_list(dom):
    """The worker cannot be interrupted, so the newer ranking waits behind the running test; the old test's result must never reach the page."""
    first, second = ANSWER, ["HP:0002373", "HP:0001249"]
    out = dom("edit_flow", first=first, second=second)
    assert out["during"]["null_status"] == "Computing abstention test…" and out["during"]["banner"].endswith("Computing abstention test…")
    doc = out["export"]
    assert sorted(t["resolved_id"] for t in doc["input"]["terms"]) == sorted(second)  # the list on screen is the list that was analysed
    assert doc["status"] in FINAL_STATUSES and out["final"]["data_status"] == doc["status"]
    # the same list on the main-thread page gives the same file, byte for byte
    assert doc == dom("export_lists", lists=[second])["docs"][1]


def test_every_export_is_the_same_file_with_and_without_a_worker(dom):
    lists = [ANSWER, ABSTAIN, ["HP:0002373", "HP:0001249"], ["HP:0009999", "HP:0007359"], ["HP:0001250", "HP:0002373", "HP:0001249"]]
    main = dom("export_lists", lists=lists)
    worker = dom("export_lists", lists=lists, workers=True, idleMs=5)
    assert main["page_errors"] == [] and worker["page_errors"] == []
    assert len(main["docs"]) == len(worker["docs"]) == len(lists) + 1
    for before, after in zip(main["docs"], worker["docs"]):
        assert after == before  # the ranking, every number, the status, the input block and the provenance
        assert after["status"] in FINAL_STATUSES
    assert {d["status"] for d in worker["docs"]} == {"answered", "abstained"}  # both outcomes are among the lists


# ------------------------------------------------------------------ the worker cannot be used
def test_a_worker_that_cannot_start_leaves_a_page_that_works_as_before(dom):
    reference = dom("fallback_flow", terms=ANSWER)
    assert reference["has_progress"] is True and reference["look"]["data_status"] in FINAL_STATUSES
    for kind in ("throws", "script_error", "missing"):
        out = dom("fallback_flow", terms=ANSWER, workers=kind)
        assert out["page_errors"] == [] and out["look"]["status_error"] is False, kind
        look = out["look"]
        assert look["data_status"] in FINAL_STATUSES and look["banner_hidden"] is True and look["export_disabled"] == [None, None, None], kind
        assert out["export"] == reference["export"], kind  # the same file as the page that never had a worker
        assert out["after_paste"]["data_status"] in FINAL_STATUSES and out["after_paste"]["gene_rows"] > 0, kind
        assert out["footer"] == reference["footer"], kind


def test_the_page_works_when_the_progress_script_does_not_load(dom):
    reference = dom("fallback_flow", terms=ANSWER)
    out = dom("fallback_flow", terms=ANSWER, workers=True, blockScripts=["js/progress.js"])
    assert out["has_progress"] is False
    # the browser reports the missing file; the page has no error of its own
    assert all("progress.js" in e or "Could not load script" in e for e in out["page_errors"])
    assert out["look"]["data_status"] in FINAL_STATUSES and out["look"]["status_error"] is False and out["look"]["banner_hidden"] is True
    assert out["export"] == reference["export"]
    assert out["footer"].endswith(", build unknown")
    assert out["after_paste"]["gene_rows"] > 0


# ------------------------------------------------------------------ the download
def test_the_download_of_the_index_shows_progress_and_says_so_in_the_status_region(dom):
    out = dom("progress_flow", progress={"chunks": 8, "delayMs": 40, "length": True})
    assert out["page_errors"] == [] and out["role"] == "status" and out["bar_labelled_by"] == "load-progress-text"
    shown = [s for s in out["seen"] if s["hidden"] is False]
    assert shown and all(s["text"].startswith("Downloading the HPO index:") for s in shown if s["text"])
    values = [s["value"] for s in shown if s["value"] is not None]
    assert values == sorted(values) and values[-1] == 100  # a determinate bar, which only moves forward
    assert out["hidden_at_end"] is True and out["seen"][-1]["hidden"] is True
    said = [t for t in out["status_log"] if t.startswith("Downloading the HPO index:")]
    assert 2 <= len(said) <= 6  # at the start and at every quarter, not at every chunk
    assert any("%" in t for t in said)


def test_without_a_known_size_the_bar_has_no_value_and_the_text_counts_megabytes(dom):
    out = dom("progress_flow", progress={"chunks": 4, "delayMs": 30, "length": False})
    shown = [s for s in out["seen"] if s["hidden"] is False and s["text"]]
    assert shown and all(s["value"] is None for s in shown)
    assert all(re.search(r"MB so far\.$", s["text"]) for s in shown) and out["hidden_at_end"] is True


def test_a_compressed_response_is_not_measured_against_its_length_header(dom):
    out = dom("progress_flow", progress={"chunks": 4, "delayMs": 20, "length": True, "encoding": "gzip"})
    shown = [s for s in out["seen"] if s["hidden"] is False and s["text"]]
    assert shown and all(s["value"] is None and "MB so far." in s["text"] for s in shown)


# ------------------------------------------------------------------ the build identifier
HEX40 = "0123456789abcdef0123456789abcdef01234567"


def test_the_footer_shows_the_short_commit_and_the_export_records_the_whole_one(dom):
    out = dom("build_flow", buildBody={"format": "genoarch-build", "commit": HEX40})
    assert out["page_errors"] == [] and out["footer"].endswith(", build 0123456") and out["export_commit"] == HEX40
    assert out["requests"] == ["data/build-info.json"] and out["tool_version"] == "0.1.0"


def test_a_build_without_the_file_says_unknown_in_the_footer_and_the_export(dom):
    out = dom("build_flow")  # the harness answers 404
    assert out["footer"].endswith(", build unknown") and out["export_commit"] == "unknown" and out["page_errors"] == []
    assert out["requests"] == ["data/build-info.json"]


def test_a_build_file_that_is_not_a_commit_is_not_shown(dom):
    for body in ('{"commit": "not-a-commit"}', '{"commit": "abc"}', "<html>", '{"commit": "' + HEX40 + '0"}', "[]"):
        out = dom("build_flow", buildBody=body)
        assert out["footer"].endswith(", build unknown") and out["export_commit"] == "unknown", body
    assert dom("build_flow", buildBody={"commit": "ABCDEF1234"})["footer"].endswith(", build abcdef1")  # upper case is read, lower case is shown


def test_the_single_file_build_reads_the_embedded_element_and_makes_no_request(dom):
    out = dom("build_flow", embedBuild=json.dumps({"format": "genoarch-build", "commit": HEX40}), buildBody={"commit": "1111111"})
    assert out["footer"].endswith(", build 0123456") and out["export_commit"] == HEX40 and out["requests"] == []


def test_the_footer_text_keeps_the_engine_and_data_releases(dom):
    out = dom("build_flow", buildBody={"commit": HEX40})
    assert re.match(r"^Genoarch engine 0\.1\.0, HPO \S+, annotations \S+, build 0123456$", out["footer"])
