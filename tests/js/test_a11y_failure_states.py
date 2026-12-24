"""F34: failure states. When the index (or the calibration file) cannot be loaded, the phenotype controls are turned off instead of staying on and doing
nothing, a Retry button appears, and the message is plain (no raw "Detail: Failed to fetch"). A browser without DecompressionStream is told so before anything
is loaded. With JavaScript off the loading texts are hidden and one plain message stays. Needs jsdom (see tests/js/conftest.py); jsdom is not a browser, so the
focus and layout of these states in a real browser are in the report of IMP13, not here.
"""
from __future__ import annotations

import re

from a11y_helpers import ROOT, a11y_session  # noqa: F401


def test_a_blocked_index_turns_the_inputs_off_and_offers_retry(a11y):
    out = a11y("failure_state", index="http404")["failed"]
    assert out["status_error"] and "HTTP 404" in out["status"] and out["status"] == out["data_line"]
    assert out["controls"] > 10 and out["disabled"] == out["controls"]  # every control of the panel, including the settings
    assert out["search_disabled"] and out["examples_disabled"] == [True, True, True]
    assert out["retry_hidden"] is False and out["retry_text"] == "Retry" and "Use Retry" in out["input_status"]
    assert out["results_hidden"] is True


def test_a_network_error_and_a_damaged_file_give_plain_messages_without_raw_detail(a11y):
    net = a11y("failure_state", index="network")
    assert net["failed"]["status"] == "The HPO index could not be loaded. Check the network connection, then press Retry."
    bad = a11y("failure_state", index="garbage")
    assert bad["failed"]["status"].startswith("The HPO index could not be read, so the file may be incomplete or damaged. Press Retry")
    assert bad["console"] >= 1  # the technical detail goes to the console, not to the page
    for out in (net, bad, a11y("failure_state", index="truncated"), a11y("failure_state", index="http500")):
        assert out["failed"]["raw_detail"] is False and out["failed"]["retry_hidden"] is False and out["failed"]["disabled"] == out["failed"]["controls"]


def test_a_missing_calibration_file_also_turns_the_inputs_off(a11y):
    out = a11y("failure_state", calibration="missing")["failed"]
    assert out["status_error"] and "calibration file" in out["status"] and out["search_disabled"] and out["retry_hidden"] is False


def test_a_browser_without_decompressionstream_is_told_so_before_anything_is_loaded(a11y):
    out = a11y("failure_state", noDecompression=True)
    failed = out["failed"]
    assert failed["status"].startswith("This browser cannot run Genoarch: it lacks DecompressionStream (reads the gzip-compressed HPO index).")
    assert "Chrome 80, Edge 80, Firefox 113, Safari 16.4" in failed["status"] and "damaged" not in failed["status"]
    assert out["index_requests"] == 0  # nothing was fetched
    assert failed["retry_hidden"] is True  # a retry cannot give the browser a feature
    assert failed["search_disabled"] and failed["disabled"] == failed["controls"]


def test_retry_asks_the_network_again_and_turns_the_inputs_back_on(a11y):
    out = a11y("failure_state", index="http404", recover=True)
    assert out["failed"]["search_disabled"] and out["recovered"]["disabled"] == 0
    assert out["recovered"]["retry_hidden"] is True and not out["recovered"]["status_error"]
    assert out["requests"] == [None, "reload"]  # the first load used the default cache, the retry bypassed it
    # IMP12 (F05): the page starts with an empty list, so after a successful Retry the list is empty and no ranking is drawn by itself; the examples are on again
    # and choosing one gives a ranking (the earlier page showed the first example by itself, which is what this line used to expect).
    assert out["terms"] == 0 and out["recovered"]["results_hidden"] is True
    assert out["example_enabled"] is True
    assert out["after_example"]["terms"] > 0 and out["after_example"]["results_hidden"] is False and out["after_example"]["status_error"] is False
    assert out["recovered"]["active"] == "term-search"  # the Retry button is gone, so focus goes to the first control
    assert all("Failed to" not in e for e in out["page_errors"])


def test_javascript_off_hides_the_loading_texts_and_keeps_one_plain_message(a11y):
    out = a11y("no_script")
    assert out["loading_texts_shown"] == [] and out["workspace_shown"] is False
    shown = [m["text"] for m in out["noscript_messages"] if m["shown"]]
    assert "This page needs JavaScript: the analysis runs in your browser." in shown
    html = (ROOT / "web" / "index.html").read_text()
    head = html.split("</head>", 1)[0]
    assert re.search(r"<noscript><style>[^<]*#data-line[^<]*#status[^<]*\{ display: none; \}</style></noscript>", head)
