"""F32: on a screen below 600 CSS pixels a "Jump to results" bar stays at the top once there are results, and the phenotype list folds behind a button.

UX01 measured the summary 1,034 px down a 390 px phone and the first ranking row at 1,595 px (default example). The jsdom tests here check the behaviour
the script gives the page (what is shown, the button's state, the announcement, focus); jsdom does not apply CSS, so the style rules are checked as text
and in a real browser by tests/browser (Chrome, opt in). The DOM tests need jsdom (see tests/js/conftest.py). Inputs are SYNTHETIC (the mini fixture).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TERMS = ["HP:0002373", "HP:0001249"]


def media_block(css: str, query: str) -> str:
    start = css.index(f"@media {query}")
    depth, i = 0, css.index("{", start)
    begin = i + 1
    while True:
        depth += css[i] == "{"
        depth -= css[i] == "}"
        if depth == 0:
            return css[begin:i]
        i += 1


# ------------------------------------------------------------------ narrow screen
def test_before_there_is_a_result_neither_control_is_shown(dom):
    out = dom("small_screen_flow", narrow=True, terms=TERMS)
    before = out["before_boot"]
    assert before["bar_hidden"] is True and before["toggle_hidden"] is True and before["collapsed"] is False and before["fold_status"] == ""


def test_once_results_exist_the_jump_bar_is_there_and_the_phenotype_list_is_folded_and_the_fold_is_announced(dom):
    out = dom("small_screen_flow", narrow=True, terms=TERMS)
    s = out["steps"]["after_first_analysis"]
    assert out["page_errors"] == []
    assert s["bar_hidden"] is False and s["bar_link"] == "#results-title"
    # a real button that says what it controls and in what state it is
    assert s["toggle_tag"] == "BUTTON" and s["toggle_type"] == "button" and s["toggle_hidden"] is False
    assert s["controls"] == "term-fold" and s["controls_exist"] is True and s["expanded"] == "false" and s["collapsed"] is True
    assert re.fullmatch(r"Show phenotype list \(\d+\)", s["toggle_text"])
    assert s["term_rows"] > 0  # folded, not removed: the list is still in the page (and in the export, and on paper)
    assert s["fold_status"].startswith("Phenotype list collapsed") and "Use Show phenotype list to see or change it." in s["fold_status"]


def test_the_button_opens_and_closes_the_list_and_its_label_and_state_follow(dom):
    s = dom("small_screen_flow", narrow=True, terms=TERMS)["steps"]
    opened = s["after_toggle_open"]
    assert opened["expanded"] == "true" and opened["collapsed"] is False and opened["toggle_text"] == "Hide phenotype list"
    assert (
        s["after_toggle_close"]["expanded"] == "false"
        and s["after_toggle_close"]["collapsed"] is True
        and s["after_toggle_close"]["toggle_text"].startswith("Show phenotype list (")
    )
    # the keyboard user's focus stays on the button that was pressed
    assert s["after_toggle_open"]["active"]["id"] == "toggle-terms" and s["after_toggle_close"]["active"]["id"] == "toggle-terms"


def test_the_list_is_folded_by_itself_only_once_and_a_choice_of_the_user_is_kept(dom):
    s = dom("small_screen_flow", narrow=True, terms=TERMS)["steps"]
    # the user opened the list, then entered a new list: the next ranking does not fold it again
    assert s["after_edit_with_list_open"]["collapsed"] is False and s["after_edit_with_list_open"]["expanded"] == "true"
    assert s["after_edit_with_list_open"]["term_rows"] == len(TERMS)
    assert re.search(r"Show phenotype list \(2\)", s["after_toggle_close"]["toggle_text"]) is None  # the count is the example's, not this list's


def test_the_jump_control_moves_keyboard_focus_to_the_results_heading_and_leaves_the_address_alone(dom):
    s = dom("small_screen_flow", narrow=True, terms=TERMS)["steps"]["after_jump"]
    assert s["default_prevented"] is True and s["active"]["id"] == "results-title" and s["hash"] == ""


def test_a_wider_screen_shows_the_whole_list_and_no_toggle_and_a_narrower_one_folds_it_again(dom):
    s = dom("small_screen_flow", narrow=True, terms=TERMS)["steps"]
    assert s["after_resize"]["toggle_hidden"] is True and s["after_resize"]["collapsed"] is False  # the screen became wide
    assert s["after_resize_back"]["toggle_hidden"] is False  # and narrow again


def test_with_no_phenotype_left_the_controls_go_away_and_the_empty_list_is_shown(dom):
    s = dom("small_screen_flow", narrow=True, terms=TERMS)["steps"]["after_clear"]
    assert s["bar_hidden"] is True and s["toggle_hidden"] is True and s["collapsed"] is False and s["term_rows"] == 0 and s["results_hidden"] is True


def test_focus_inside_the_list_keeps_it_open_and_it_folds_at_the_next_ranking(dom):
    out = dom("small_screen_focus", terms=TERMS)
    assert out["page_errors"] == []
    assert out["collapsed_while_focus_inside"] is False and out["active"]["tag"] in ("BUTTON", "INPUT") and out["fold_status"] == ""
    assert out["later"]["collapsed"] is True and out["later"]["fold_status"].startswith("Phenotype list collapsed")


# ------------------------------------------------------------------ wide screen
def test_on_a_wide_screen_the_list_is_never_folded_and_there_is_no_toggle(dom):
    out = dom("small_screen_flow", narrow=False, terms=TERMS)
    for name in ("after_first_analysis", "after_toggle_open", "after_edit_with_list_open", "after_jump"):
        s = out["steps"][name]
        assert s["toggle_hidden"] is True and s["collapsed"] is False and s["expanded"] == "true", name
        assert s["fold_status"] == "", name


def test_without_a_media_query_api_the_page_behaves_as_on_a_wide_screen(dom):
    out = dom("small_screen_flow", terms=TERMS)  # jsdom has no matchMedia
    assert out["steps"]["after_first_analysis"]["toggle_hidden"] is True and out["steps"]["after_first_analysis"]["collapsed"] is False


# ------------------------------------------------------------------ the style rules (jsdom applies none)
def test_the_jump_bar_is_sticky_only_below_600_px_and_big_enough_to_touch():
    css = (ROOT / "web" / "css" / "app.css").read_text()
    assert re.search(r"\.jump-bar\s*\{\s*display:\s*none;\s*\}", css)  # off by default: wide screens never see it
    small = media_block(css, r"(max-width: 599.98px)")
    assert re.search(r"\.jump-bar\s*\{[^}]*display:\s*block[^}]*position:\s*sticky[^}]*top:\s*0", small)
    assert re.search(r"\.jump-link\s*\{[^}]*min-height:\s*44px", small)  # a touch target of at least 44 CSS pixels
    assert re.search(r"html\s*\{\s*scroll-padding-top:\s*4rem", small)  # a focused control is not left behind the bar (WCAG 2.4.11)
    assert re.search(r"\.term-fold\.is-collapsed\s*\{\s*display:\s*none", small)
    js = (ROOT / "web" / "js" / "progress.js").read_text()
    assert "const SMALL_PX = 600" in js and "SMALL_PX - 0.02" in js  # the script asks the same question as the style sheet: 600 - 0.02 = 599.98


def test_the_printout_keeps_the_folded_list_and_leaves_out_the_new_controls():
    css = (ROOT / "web" / "css" / "app.css").read_text()
    printed = media_block(css, "print")
    assert re.search(r"\.term-fold\.is-collapsed\s*\{\s*display:\s*block\s*!important", printed)
    hidden = re.search(r"\.footer \.links,([^{]*)\{\s*display:\s*none", printed)
    assert hidden and all(sel in hidden.group(1) for sel in ("#jump-bar", "#toggle-terms", "#run-null", "#load-progress-box"))
    assert "#null-pending" not in hidden.group(0)  # the provisional notice, if it is on screen, is on paper too


def test_the_markup_gives_the_button_and_the_live_region_their_place():
    html = (ROOT / "web" / "index.html").read_text()
    button = r'<button type="button" class="text-button sm fold-toggle" id="toggle-terms" aria-expanded="true" aria-controls="term-fold" hidden>'
    assert re.search(button + "Hide phenotype list</button>", html)
    assert re.search(r'<p id="fold-status" class="sr-only" role="status" aria-live="polite"></p>', html)
    fold = re.search(r'<div id="term-fold" class="term-fold">(.*?)</div>', html, re.S)
    # the empty-list message stays visible
    assert fold and 'id="term-list"' in fold.group(1) and 'id="absent-note"' in fold.group(1) and 'id="term-empty"' not in fold.group(1)
    assert re.search(r'<div id="jump-bar" class="jump-bar" hidden><a id="jump-results" class="jump-link" href="#results-title">Jump to results</a></div>', html)
