"""The structure viewer page (web/structure.html) booted in jsdom: what a person sees and what the page asks of the outside world.

tests/js/structview_dom_check.mjs boots the real page and scripts with every network API replaced by a recorder that fails and with a recording stand-in
for the canvas (jsdom has no drawing library), clicks through every synthetic example, uses the keyboard, pastes bad and hostile text, and prints one JSON
object. These tests assert on it. jsdom is not a dependency of the repository; the tests skip with a message when it is not found (see tests/js/conftest.py).
Drawing itself is checked by the headless-browser smoke run recorded in docs/impl/IMP20/README.md, not here.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tests" / "js" / "structview_dom_check.mjs"
PAGE_FILES = ["css/app.css", "css/structview.css", "js/structview_parse.js", "data/structure_fixtures/fixtures.js", "js/structview.js"]

# example id -> (origin label, banner title or None, picture drawn)
EXAMPLES = {
    "helix": ("Origin not stated (unknown): treated like a user-supplied file, shown only", None, True),
    "sheet": ("Origin not stated (unknown): treated like a user-supplied file, shown only", None, True),
    "complex_pdb": ("Origin not stated (unknown): treated like a user-supplied file, shown only", None, True),
    "complex_cif": ("Origin not stated (unknown): treated like a user-supplied file, shown only", None, True),
    "p0syn1": ("Experimental structure", None, True),
    "p0syn2": ("Predicted model (a prediction, not an observation)", "Structure-based analysis stopped", True),
    "no_structure": ("No structure", "No structure available", False),
    "class_d": ("User-supplied prediction (class D, shown only)", "Use restricted: this input is shown only", True),
}


@pytest.fixture(scope="session")
def page(node, jsdom_prefix) -> dict:
    proc = subprocess.run([node, str(SCRIPT)], capture_output=True, text=True, timeout=180, env=dict(os.environ, GENOARCH_JSDOM_PREFIX=jsdom_prefix))
    assert proc.returncode == 0, proc.stderr[-3000:]
    return json.loads(proc.stdout)


def scenario(page: dict, name: str):
    return page["scenarios"][name]


def test_the_page_asks_for_its_own_five_files_and_nothing_else_before_or_after_loading(page):
    assert scenario(page, "initial")["load_requests"] == PAGE_FILES
    assert page["requests_after_load"] == []
    assert page["network_attempts"] == []  # fetch, XMLHttpRequest, WebSocket, EventSource and sendBeacon were all replaced by recorders
    assert page["page_errors"] == []


def test_nothing_is_stored_in_the_browser(page):
    assert page["storage"] == {"local": 0, "session": 0, "cookie": ""}


def test_before_anything_is_loaded_the_page_says_so_and_draws_nothing(page):
    s = scenario(page, "initial")
    assert s["kind"] == "No structure loaded" and s["kind_attr"] == "empty"
    assert s["stage_hidden"] is True and s["draw_calls"] == 0 and s["banner_hidden"] is True
    assert s["desc"].startswith("No coordinates are loaded.")
    assert s["examples"] == list(EXAMPLES)


def test_the_page_states_privacy_and_the_research_use_line_and_has_no_identifier_field(page):
    s = scenario(page, "initial")
    assert s["has_privacy_line"] and s["has_ruo"]
    ids = [f.split()[0] for f in s["identifier_fields"]]
    assert ids == [
        "sv-file",
        "sv-paste",
        "sv-kind",
        "sv-s10-file",
        "sv-s10-paste",
        "sv-colour-confidence",
        "sv-colour-chain",
        "sv-colour-uniform",
        "sv-palette",
        "sv-showvar",
        "sv-resnum",
    ]
    assert not re.search(r"patient|name|mrn|dob|birth|email|case|subject|sample", " ".join(s["identifier_fields"]), re.I)
    autocomplete = {f.split()[0]: f.split()[-1] for f in s["identifier_fields"]}
    assert all(autocomplete[i] == "off" for i in ("sv-paste", "sv-s10-paste", "sv-resnum"))  # the text boxes are not offered to autofill


@pytest.mark.parametrize("example", list(EXAMPLES))
def test_each_example_says_what_it_is_and_keeps_keyboard_focus(page, example):
    label, banner, drawn = EXAMPLES[example]
    s = scenario(page, "examples")[example]
    assert s["kind"] == label
    assert (s["banner_title"] if not s["banner_hidden"] else None) == banner
    assert s["stage_hidden"] is (not drawn)
    assert (
        s["nograph_hidden"] is True
    )  # the notice for "the 2D surface could not start" stays hidden when the surface starts; the words for a stop are in the banner
    assert s["focus_kept"] is True  # the button that was activated still has focus after the page re-rendered
    assert s["status"].startswith("Loaded the synthetic example")
    assert s["error"] == ""


def test_no_structure_prints_the_s10_stop_in_words_with_no_picture(page):
    s = scenario(page, "examples")["no_structure"]
    assert "not a finding about the protein" in s["desc"] and "No view is drawn" in s["desc"] and "No view is drawn." in s["banner"]
    assert "S10 supplied no message text for this stop." in s["banner"]  # the fixture has message null: the viewer composed no message of its own
    assert "detail code no_structure" in s["banner"]


def test_a_stop_at_the_structure_gate_prints_the_message_first_and_shows_no_sites(page):
    s = scenario(page, "examples")["p0syn2"]
    assert s["banner"].index("Structure-based analysis stopped") < s["banner"].index("Gate: answered false")
    assert "not a finding of no site" in s["desc"] or "not resolved" in s["sites"].lower()
    assert s["site_toggles"] == []
    assert "No ligands modelled" in s["flags"] and s["flags_hidden"] is False


def test_the_answered_example_lists_sites_as_predictions_with_a_toggle_each(page):
    s = scenario(page, "examples")["p0syn1"]
    assert s["site_toggles"] == ["sv-site-1", "sv-site-2"]
    assert "Candidate ligand-binding sites (predicted), in the order S10 ranked them" in s["sites"]
    assert "6 of 6" in s["sites"] and "3 of 5" in s["sites"]  # residues 99 and 100 of the second site lie in the numbering gap of the file
    assert "A missing site is not a finding that there is no site." in s["sites"]
    assert "Variant position: residue 212" in s["desc"] and "no effect is implied" in s["desc"]
    assert s["colour"] == "uniform"  # a B-factor column is not a confidence, so the confidence colouring is not chosen for it


def test_class_d_is_shown_only_and_says_so(page):
    s = scenario(page, "examples")["class_d"]
    assert "Class D" in s["banner"] and s["site_toggles"] == []
    assert "shown only" in s["kind"]


def test_the_keys_do_what_the_key_map_says_and_browser_shortcuts_are_left_alone(page):
    taken = [k["prevented"] for k in scenario(page, "keys")]
    assert taken == [True, True, True, True, True, True, True, False, False, False, False, False]  # arrows, plus, minus, 0, Home | Tab, Ctrl, Meta, a, Enter
    first = scenario(page, "keys")[0]["status"]
    assert "45 degrees about the vertical axis" in first
    assert (
        scenario(page, "keys")[5]["status"].startswith("View reset. ")
        and "30 degrees about the vertical axis and 20 degrees" in scenario(page, "keys")[5]["status"]
    )
    after = scenario(page, "after_keys")
    assert "45 degrees about the vertical axis" in after["desc"] and after["cam"] in after["desc"] and after["cam"] in after["aria_label"]
    assert scenario(page, "after_key_draw_calls") > 0


def test_the_wheel_zooms_only_while_the_view_has_focus(page):
    w = scenario(page, "wheel")
    assert w["prevented_when_not_focused"] is False and w["prevented_when_focused"] is True and w["drew"] is True
    assert "120 percent zoom" in w["status"]


def test_the_buttons_match_the_key_map_and_have_text_names(page):
    b = scenario(page, "buttons")
    assert b["acts"] == ["yaw-", "yaw+", "pitch-", "pitch+", "zoom+", "zoom-", "reset"]
    assert b["names"] == ["Rotate left", "Rotate right", "Rotate up", "Rotate down", "Zoom in", "Zoom out", "Reset view"]
    assert "60 degrees about the vertical axis" in b["after_click_status"]
    rows = scenario(page, "page")["keymap_rows"]
    assert [r[0] for r in rows] == ["Left arrow", "Right arrow", "Up arrow", "Down arrow", "Plus", "Minus", "0 or Home"]
    assert all(r[1] for r in rows)


def test_the_high_contrast_palette_reaches_the_legend_and_the_legend_follows_the_colouring(page):
    p = scenario(page, "palette")
    e = p["expected"]
    assert p["strokes"] == [e["casing"], e["uniform"], e["casing"], e["gap"]] and set(p["rects"]) == {e["background"]}
    assert p["svg_children_ok"] is True and p["legend_items"] == 2
    assert p["status"] == "Palette: High contrast (dark background)."
    c = scenario(page, "colour")
    assert c["chain"]["checked"] is True and c["chain"]["legend"].startswith("Chain A: 299 residues, 20 to 340")
    assert "no confidence is shown" in c["uniform"]["legend"]


def test_site_toggles_and_the_residue_form_say_what_they_did(page):
    t = scenario(page, "site_toggle")
    assert t["off"] == {"checked": False, "status": "Candidate site S1 hidden."} and t["on_checked"] is True
    assert t["toggles"] == ["Show candidate site S1 (predicted)", "Show candidate site S2 (predicted)"]
    r = scenario(page, "residue")
    assert r["found"] == "Residue 212 (Arg), chain A, value 38.4."
    assert "variant position (position only); selected by you; candidate site S1 (predicted)" in r["selected_in_table"]
    assert r["absent"] == "Residue 5000 is not in this file." and r["gap"] == "Residue 100 is not in this file."
    assert r["bad"] == "Enter a whole residue number."


def test_text_that_is_not_a_structure_is_refused_with_a_code_and_leaves_no_picture(page):
    bad = scenario(page, "bad_input")
    assert (
        bad["error"].startswith("E_FORMAT_UNKNOWN: ")
        and bad["stage_hidden"] is True
        and bad["status"].startswith("Could not read the coordinates (E_FORMAT_UNKNOWN)")
    )
    after_good = scenario(page, "bad_input_after_good")  # a failed read must not leave the previous structure on screen
    assert after_good["error"].startswith("E_BAD_NUMBER: Line 1:") and after_good["stage_hidden"] is True
    s10 = scenario(page, "bad_s10")
    assert s10["error"] == "E_JSON: The S10 result is not valid JSON." and s10["banner_hidden"] is True


def test_text_from_a_file_is_shown_as_text_and_never_becomes_markup_or_script(page):
    h = scenario(page, "hostile")
    assert h["pwned"] is None and h["added"] == {"img": 0, "script": 0, "bold": 0}
    assert '<img src=x onerror="window.__pwned=1"> <b>bold</b>' in h["prov"]  # the title is there, as characters
    assert '<img src=x onerror="window.__pwned=3"><b>message</b>' in h["banner"]  # so is the S10 message, printed verbatim
    assert h["banner_children"] == ["h2", "p", "p", "p"]


def test_clear_empties_the_page_and_the_text_boxes(page):
    c = scenario(page, "cleared")
    assert c["status"] == "Cleared. Nothing is loaded." and c["stage_hidden"] is True and c["pastes"] == ["", ""] and c["error"] == ""
    assert c["desc"].startswith("No coordinates are loaded.")


def test_the_page_has_landmarks_one_h1_labels_and_live_regions(page):
    p = scenario(page, "page")
    assert p["lang"] == "en" and p["title"] == "Structure viewer - Genoarch"
    assert p["landmarks"] == {"main": 1, "nav": 1, "header": 1, "footer": 1}
    assert [h[1] for h in p["headings"] if h[0] == "H1"] == ["Structure viewer"]
    assert p["canvas"]["role"] == "img" and p["canvas"]["describedby"] == "sv-desc" and p["canvas"]["label"]
    assert p["stage"]["tabindex"] == "0" and p["stage"]["role"] == "group" and "arrow keys rotate" in p["stage"]["label"]
    assert p["live"] == {"status": ["status", "polite"], "desc": "polite", "error": "alert"}


def test_focus_order_skip_links_then_loading_then_the_view_then_its_controls(page):
    for order in (scenario(page, "tab_order_loaded"), scenario(page, "page")["tab_order"]):
        assert order[:2] == ["a.skip", "a.skip sv-skip2"]
        assert order.index("sv-file") < order.index("sv-paste") < order.index("sv-paste-go") < order.index("sv-clear")
        assert order[-1].startswith("a.")  # the footer link comes last
    loaded = scenario(page, "tab_order_loaded")
    stage = loaded.index("sv-stage")
    assert loaded.index("sv-clear") < stage < loaded.index("sv-palette") < loaded.index("sv-resnum") < loaded.index("sv-resbtn")
    assert loaded[stage + 1 : stage + 8] == ["button.sv-btn"] * 7  # the seven view buttons follow the view
    assert "sv-stage" not in scenario(page, "page")["tab_order"]  # nothing to focus when the view is hidden
    assert scenario(page, "page")["nav_hrefs"] == [
        "index.html#analyze",
        "index.html#method",
        "index.html#literature",
        "structure.html",
        "index.html#about",
        "index.html#legal",
    ]


def test_reading_a_file_as_a_prediction_draws_it_with_the_four_band_colours_at_once(page):
    k = scenario(page, "kind_change")
    assert set(k["bands"]) <= set(k["colours"])  # the renderer was told the new colouring before it drew, not one change later
    assert k["radio"] == "confidence" and "VH: Very high" in k["legend"]
    assert scenario(page, "kind_back")["radio"] == "uniform"  # back to "not stated": a B-factor-like column is not read as a confidence


def test_a_file_over_the_size_limit_is_refused_unread_and_leaves_nothing_of_the_earlier_file(page):
    big = scenario(page, "too_large")
    assert big["coordinates"]["error"] == "E_TOO_LARGE: The file is 10.5 MB; this viewer reads files up to 10 MB. The file was not read."
    assert big["coordinates"]["stage_hidden"] is True and big["coordinates"]["status"].startswith("Could not read the coordinates (E_TOO_LARGE)")
    assert "No coordinates are loaded." in big["coordinates"]["desc"]
    s10 = big["s10"]
    assert s10["error"] == "E_TOO_LARGE: The file is 2.0 MB; this viewer reads files up to 1 MB. The file was not read." and s10["banner_hidden"] is True
    assert s10["toggles"] == 0 and s10["status"].startswith("Could not read the S10 result (E_TOO_LARGE)")


def test_an_origin_chosen_for_one_file_is_not_carried_over_to_the_next(page):
    r = scenario(page, "kind_reset")
    assert r["select"] == "auto" and r["kind"].startswith("Origin not stated (unknown)") and r["colour"] == "uniform"
