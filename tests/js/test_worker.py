"""F31: the index is built and the analysis runs in a Web Worker (web/js/worker.js, started by web/js/progress.js), with the main thread as the fallback.

The one thing that may not change is the science: the ranking, every probability, every score and every p-value. These tests run the engine twice on the
same bytes and inputs, once on the main thread (what the page does when workers are unavailable) and once in a real second thread (tests/js/worker_host.mjs
is a Node stand-in for a browser worker; messages travel by structured clone), and compare the results bit for bit. They also compare both with the
results stored before this work (tests/fixtures/ranking_before_imp10*.json, computed by the engine of commit ecc0ac2).

No browser is involved; the page-level tests with a worker are in test_worker_page.py (jsdom) and tests/browser (Chrome, opt in).
Inputs are SYNTHETIC (the mini fixture) except where a test says it reads the committed index and calibration.
"""
from __future__ import annotations

import copy
import json
import re
import subprocess
from pathlib import Path

import pytest

DOMAIN = "genoarch" + ".ai"  # built from parts: this file must not contain the string it forbids elsewhere
ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
WEB_JS = ROOT / "web" / "js"
REAL_INDEX = ROOT / "web" / "data" / "index.json.gz"
# the keys of a result that the abstention test adds or changes; everything else must be the same with and without it
OPEN_WORLD_KEYS = {"settings", "diseases", "uncertainty", "status"}


@pytest.fixture(scope="session")
def worker_runner(node, mini_index, tmp_path_factory):
    """run(scenario, real=False, **spec) -> dict: one scenario of tests/js/worker_check.mjs. Identical runs are done once."""
    cache: dict[str, dict] = {}
    workdir = tmp_path_factory.mktemp("worker_check")

    def run(scenario: str, real: bool = False, **spec) -> dict:
        if real:
            spec.setdefault("indexPath", str(REAL_INDEX))
            spec.setdefault("calibrationPath", str(ROOT / "web" / "data" / "calibration.json"))
        else:
            spec.setdefault("indexPath", str(mini_index))
            spec.setdefault("calibrationPath", str(mini_index.parent / "calibration.json"))
        key = scenario + json.dumps(spec, sort_keys=True, default=str)
        if key not in cache:
            spec_file = workdir / f"{len(cache)}_{scenario}.json"
            spec_file.write_text(json.dumps(spec))
            script = str(ROOT / "tests" / "js" / "worker_check.mjs")
            proc = subprocess.run([node, script, scenario, str(spec_file)], capture_output=True, text=True, timeout=240)
            assert proc.returncode == 0, proc.stderr[-3000:]
            cache[key] = json.loads(proc.stdout)
        return copy.deepcopy(cache[key])
    return run


def golden(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


# ------------------------------------------------------------------ the science does not move
def check_against_golden(out: dict, gold: dict) -> None:
    assert out["modes"] == {"main": "main", "worker": "worker"}, out
    assert sorted(out["patients"]) == sorted(gold["expected"])
    for name, before in gold["expected"].items():
        got = out["patients"][name]
        # the worker's result and the main thread's result are the same value, as text and bit for bit (NaN, -0 and the last digit of every double included)
        assert got["same_text"] is True and got["same_bits"] is True, f"{name}: worker and main thread differ"
        assert got["canon_main"] == got["canon_worker"], name
        # and both are the result stored before this work: the readable parts first, so that a failure says what moved
        for who in ("main", "worker"):
            after = got[who]
            assert after["diseases"] == before["diseases"], f"{name} ({who}): disease ranking or scores changed"
            assert after["genes"] == before["genes"], f"{name} ({who}): gene ranking or probabilities changed"
            assert after["open_world"] == before["open_world"], f"{name} ({who}): open-world p or z changed"
            assert after["status"] == before["status"], f"{name} ({who}): status changed"
            assert after["keys"] == before["keys"], f"{name} ({who}): the keys of the engine result changed"
            same = (after["bytes"], after["sha256"]) == (before["bytes"], before["sha256"])
            assert same, f"{name} ({who}): the engine result is not byte-identical to the stored one"


def test_the_worker_gives_the_main_threads_result_bit_for_bit_on_the_mini_fixture(worker_runner):
    gold = golden("ranking_before_imp10.json")
    assert len(gold["patients"]) == 11
    check_against_golden(worker_runner("equivalence", patients=gold["patients"]), gold)


def test_the_worker_gives_the_main_threads_result_bit_for_bit_on_the_committed_index(worker_runner):
    if not REAL_INDEX.exists():
        pytest.skip("web/data/index.json.gz is not present")
    gold = golden("ranking_before_imp10_real.json")
    assert len(gold["patients"]) == 5
    check_against_golden(worker_runner("equivalence", real=True, patients=gold["patients"]), gold)


def test_the_first_step_of_a_two_step_analysis_differs_from_the_full_analysis_only_in_the_open_world_test(worker_runner):
    """The page asks for the ranking without random patients first. Everything but the open-world test, the z column, the status and the setting that
    says how many random patients there were must be the full analysis's value, bit for bit: ranking, probabilities, evidence, next phenotypes, hypotheses."""
    gold = golden("ranking_before_imp10.json")
    out = worker_runner("preview_vs_full", patients=gold["patients"])
    for name, p in out["patients"].items():
        assert p["same_after_strip"] is True and p["same_ranking"] is True, name
        assert set(p["differing_top_keys"]) <= OPEN_WORLD_KEYS, f"{name}: {p['differing_top_keys']}"
        assert p["preview_samples"] == 0 and p["preview_p"] is None, name
    # why the page must not read the first step as the answer: with no test it is "answered" even where the full analysis abstains
    assert any(p["preview_status"] == "answered" and p["full_status"] == "abstained" for p in out["patients"].values())


def test_the_first_step_is_the_full_analysis_without_the_test_on_the_committed_index_too(worker_runner):
    if not REAL_INDEX.exists():
        pytest.skip("web/data/index.json.gz is not present")
    out = worker_runner("preview_vs_full", real=True, patients=golden("ranking_before_imp10_real.json")["patients"])
    for name, p in out["patients"].items():
        assert p["same_after_strip"] is True and p["same_ranking"] is True and set(p["differing_top_keys"]) <= OPEN_WORLD_KEYS, name
    assert any(p["preview_status"] == "answered" and p["full_status"] == "abstained" for p in out["patients"].values())


# ------------------------------------------------------------------ the engine the page keeps on its own thread
def light_spec(real: bool) -> dict:
    gold = golden("ranking_before_imp10_real.json" if real else "ranking_before_imp10.json")
    ids = sorted({i for p in gold["patients"] for i in p["present"] + p["absent"]})
    pastes = [
        {"text": " ".join(ids[:3]), "current": []},
        {"text": "\n".join(ids[:2]), "current": [[ids[0], "absent"]]},
        {"text": "not a term name", "current": []},
        {"text": '{"phenotypicFeatures": [{"type": {"id": "%s"}}]}' % ids[0], "current": []},
    ]
    return {"ids": ids, "pastes": pastes, "terms": [[ids[0], "present"], [ids[1], "absent"]], "sample": 150 if real else 60, "seed": 11}


def check_light(out: dict, minimum: int) -> None:
    assert out["mode"] == "worker" and out["is_engine"] is True and out["version_equal"] is True and out["calibration_same"] is True
    assert out["mismatches"] == [], out["mismatches"][:3]
    assert sum(out["checks"].values()) >= minimum
    for name in ("resolve_id", "search_name", "exactTerms", "describeSearch", "broadInfo", "planPaste", "provenanceBlock", "permalink_roundtrip", "settings",
                 "resolveDiseases"):
        assert out["checks"].get(name, 0) > 0, name


def test_the_search_only_engine_answers_like_the_full_engine_on_the_mini_fixture(worker_runner):
    check_light(worker_runner("light_engine", **light_spec(False)), 400)


def test_the_search_only_engine_answers_like_the_full_engine_on_the_committed_index(worker_runner):
    if not REAL_INDEX.exists():
        pytest.skip("web/data/index.json.gz is not present")
    check_light(worker_runner("light_engine", real=True, **light_spec(True)), 1200)


def method_source(js: str, name: str) -> str:
    """The text of one method of class Engine in engine.js (methods start at four spaces; the body ends at the line '    }')."""
    m = re.search(rf"^    {re.escape(name)}\(.*$", js, re.M)
    assert m, f"method {name} not found in engine.js"
    first = m.group(0)
    if first.rstrip().endswith("}") and first.count("{") == first.count("}"):
        return first
    end = js.index("\n    }\n", m.end())
    return js[m.start():end + 6]


def page_side_fields() -> dict[str, set[str]]:
    """The index fields (kb.<name>) read by the code that runs on the page's thread: app.js, the page helpers of engine.js after the engine class, and the
    engine methods the page calls on its own thread."""
    engine_js = (WEB_JS / "engine.js").read_text()
    helpers = engine_js[engine_js.index("async function decodeIndexBytes"):]
    methods = ["termLabel", "diseaseLabel", "resolve", "settings", "resolveDiseases", "search", "exactTerms"]
    sources = {"app.js": (WEB_JS / "app.js").read_text(), "engine.js page helpers": helpers}
    sources.update({f"Engine.{m}": method_source(engine_js, m) for m in methods})
    return {where: set(re.findall(r"\bkb\.([A-Za-z_]\w*)", text)) for where, text in sources.items()}


def test_the_page_reads_only_index_fields_that_the_search_only_engine_holds(worker_runner):
    held = set(worker_runner("light_engine", **light_spec(False))["light_kb_keys"])
    seen = page_side_fields()
    # the scan does see them
    assert seen["Engine.search"] >= {"names", "synonyms", "cnt", "ic"} and seen["Engine.resolve"] >= {"termIndex", "altMap", "otherTerms"}
    for where, fields in seen.items():
        assert fields <= held, f"{where} reads {sorted(fields - held)}, which js/progress.js (lightEngine) does not give the page's engine"


def test_the_heavy_tables_stay_in_the_worker(worker_runner):
    held = set(worker_runner("light_engine", **light_spec(False))["light_kb_keys"])
    heavy = {"ancestors", "ancFlat", "annTerms", "annFreqs", "flatAnnTerm", "prop", "postFlat", "geneDiseases", "diseaseGenes", "children", "parents"}
    assert held.isdisjoint(heavy)


# ------------------------------------------------------------------ the messages, and every way the worker can be missing
def test_the_worker_answers_the_messages_of_its_protocol(worker_runner):
    out = worker_runner("protocol", present=["HP:0001166", "HP:0001083"])
    assert out["protocol"] == 1
    assert [m["type"] for m in out["before_init"]] == ["error", "pong"] and out["before_init"][0]["message"] == "The analysis worker has no index yet."
    init = out["init"]
    assert init["types"] == ["stage", "stage", "ready"] and init["stages"] == ["decode", "build"]
    assert init["protocol"] == 1 and init["engine_version"] == "0.1.0"
    assert init["ready_keys"] == ["engine_version", "light", "protocol", "type"]
    assert init["light_keys"] == sorted(out["light_fields"]) and init["n_terms"] > 0
    assert out["second_init"] == [{"type": "init-error", "message": "The analysis worker was started twice."}]
    assert out["analyze"]["types"] == ["result"] and out["analyze"]["id"] == 8 and out["analyze"]["top"]
    # an engine error reaches the page as the engine's own sentence, with the class name
    assert out["errors"] == [["error", 9, "QueryError", "At least one valid present HPO term (Phenotypic abnormality subtree) is required."],
                             ["error", 10, "QueryError", "beta must be >= 0"]]
    assert out["ping"] == [{"type": "pong", "id": 11}]
    assert out["bad_init"][-1][0] == "init-error"


def test_every_way_the_worker_can_be_missing_ends_on_the_main_thread_with_the_same_result(worker_runner):
    out = worker_runner("fallbacks", present=["HP:0001166", "HP:0001083"])
    worker_free = ["no_worker_global", "forced_main", "constructor_throws", "script_fails_to_load", "real_thread_cannot_read_script", "silent_worker_times_out",
                   "init_error", "older_engine_version", "other_protocol", "malformed_light_part"]
    assert all(out[k]["mode"] == "main" for k in worker_free)
    assert len({out[k]["bits"] for k in worker_free}) == 1 and len({out[k]["top"] for k in worker_free}) == 1  # one and the same analysis
    reasons = {k: out[k]["reason"] for k in worker_free}
    assert reasons["no_worker_global"] == "no Worker in this browser" and reasons["forced_main"] == "forced"
    assert "different versions" in reasons["older_engine_version"] and "different versions" in reasons["other_protocol"]
    assert "did not answer in time" in reasons["silent_worker_times_out"] and reasons["constructor_throws"] == "blocked by a content security policy"
    assert all(reasons.values())
    assert out["silent_worker_times_out"]["ms"] < 5000  # the time-out is the one given, not the 60 seconds of the page


def test_an_index_that_cannot_be_read_gives_the_pages_sentence_on_both_paths(worker_runner):
    out = worker_runner("fallbacks", present=["HP:0001166"])
    sentence = "The HPO index could not be read, so the file may be incomplete or damaged. Press Retry; if this message stays, the site files are incomplete."
    assert out["bad_bytes_main"]["error"].startswith(sentence) and out["bad_bytes_worker_then_main"]["error"].startswith(sentence)
    assert out["bad_bytes_main"]["error"] == out["bad_bytes_worker_then_main"]["error"]
    # the same words are in app.js (the page that runs without progress.js, and a body that cannot be read) and in progress.js (a body that cannot be decoded)
    assert sentence in (WEB_JS / "app.js").read_text() and sentence in (WEB_JS / "progress.js").read_text()


def test_a_burst_of_analyses_keeps_one_running_and_the_newest_waiting(worker_runner):
    out = worker_runner("queue", present=["HP:0001166"])
    assert out["mode"] == "worker"
    c = out["coalesce"]
    assert c["sent_before_first_reply"] == [[1, 1]]  # the first goes at once; the second was replaced by the third before it could go
    assert c["log_before"] == [["B", "rejected", "A newer analysis replaced this one.", True, None]]
    assert c["sent_after_first_reply"] == [[1, 1], [3, 3]] and c["sent_final"] == [[1, 1], [3, 3]]
    expected = [["A", "ok", "answer-A"], ["B", "rejected", "A newer analysis replaced this one.", True, None], ["C", "ok", "answer-C"]]
    assert sorted(c["log"], key=lambda x: x[0]) == expected
    assert c["terminated"] is True  # close() ends the worker


def test_an_engine_error_rejects_with_its_own_sentence_and_the_next_request_still_runs(worker_runner):
    out = worker_runner("queue", present=["HP:0001166"])
    assert out["error_reply"][0] == ["A", "rejected", "beta must be >= 0", False, "QueryError"]
    assert out["after_error"][1] == ["B", "ok", "after-error"]  # a reply for a request nobody made was ignored on the way


def test_a_worker_that_dies_rejects_what_it_held_and_everything_after_with_a_sentence_the_page_can_show(worker_runner):
    died = worker_runner("queue", present=["HP:0001166"])["died"]
    sentence = "The background analysis stopped unexpectedly. Reload the page to continue."
    assert [x[:3] for x in died["log"]] == [["A", "rejected", sentence], ["B", "rejected", sentence], ["C", "rejected", sentence]]
    assert died["sent"] == [[1, 1]]  # nothing was sent to a dead worker


# ------------------------------------------------------------------ the scripts themselves
def test_the_worker_and_the_progress_script_ask_for_nothing_but_relative_files():
    worker = (WEB_JS / "worker.js").read_text()
    progress = (WEB_JS / "progress.js").read_text()
    for name, js in (("worker.js", worker), ("progress.js", progress)):
        for api in ("XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "localStorage", "sessionStorage", "indexedDB", "document.cookie", "Math.random",
                    "Date.now", "new Date"):
            assert api not in js, f"{name} uses {api}"
        assert not re.search(r"""createElement\(\s*["'](?:script|link|img|iframe)["']""", js), name
        assert not re.search(r"""\bimport\(\s*["'`]""", js), name
    # worker.js loads one script next to itself; progress.js starts one worker from a relative path and makes one same-origin request
    assert re.findall(r"importScripts\(([^)]*)\)", re.sub(r"/\*.*?\*/", "", worker, flags=re.S)) == ['"engine.js"']
    assert "fetch(" not in re.sub(r"//[^\n]*|/\*.*?\*/", "", worker, flags=re.S)
    assert re.findall(r"""\bnew Ctor\(([^)]*)\)""", progress) == ['o.workerUrl || "js/worker.js"']
    assert re.findall(r"""\bo\.fetch\(\s*(["'])([^"']*)\1""", progress) == [('"', "data/build-info.json")]


def test_the_page_loads_the_new_script_before_app_js_and_works_without_it():
    html = (ROOT / "web" / "index.html").read_text()
    tags = re.findall(r'<script src="(js/[a-z0-9]+\.js)"></script>', html)
    assert tags == ["js/engine.js", "js/literature.js", "js/firstuse.js", "js/a11y.js", "js/progress.js", "js/app.js"]  # integration order: IMP12, IMP13, IMP19
    app = (WEB_JS / "app.js").read_text()
    assert "window.GenoarchProgress || null" in app  # every use of it is guarded: the DOM test with the script blocked runs the page on the main thread


def test_no_new_user_text_names_the_unregistered_domain_or_holds_a_personal_identifier():
    new = [WEB_JS / "worker.js", WEB_JS / "progress.js", ROOT / "tests" / "js" / "worker_host.mjs", ROOT / "tests" / "js" / "worker_check.mjs",
           ROOT / "tests" / "js" / "dom_worker_scenarios.mjs", Path(__file__)]
    for path in new:
        text = path.read_text()
        assert DOMAIN not in text, path.name
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text), f"{path.name} holds something that looks like an email address"
    html, css = (ROOT / "web" / "index.html").read_text(), (ROOT / "web" / "css" / "app.css").read_text()
    for added in ("Run abstention test now", "Run the abstention test only when I press the button", "Jump to results", "Hide phenotype list"):
        assert added in html
    assert html.count(DOMAIN) <= 1 and DOMAIN not in css  # at most the About page's own mention, which this work did not touch
