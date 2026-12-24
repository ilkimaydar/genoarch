"""F23: the skip link (WCAG 2.4.1).

The skip link focuses #main without changing the hash, so the current view and its title stay; the router also ignores a hash that is the id of
an element on the page. Tested on all four views other than Analyze (method, literature, about, legal). Needs jsdom (see tests/js/conftest.py).
"""
from __future__ import annotations

import pytest

TITLES = {"method": "Method | Genoarch", "literature": "Literature | Genoarch", "about": "About | Genoarch", "legal": "Legal | Genoarch"}


# ---------------------------------------------------------------- F23
@pytest.mark.parametrize("view", list(TITLES))
def test_the_skip_link_focuses_main_and_leaves_the_hash_view_and_title_alone(dom, view):
    rec = dom("skip_link")[view]
    after = rec["after_click"]
    assert rec["title_before"] == TITLES[view]
    assert after["hash"] == f"#{view}" and after["views"] == [view] and after["title"] == TITLES[view]
    assert after["active_id"] == "main"


@pytest.mark.parametrize("view", list(TITLES))
def test_a_hash_that_names_an_element_is_not_a_route(dom, view):
    after = dom("skip_link")[view]["after_hash"]
    assert after["hash"] == "#main" and after["views"] == [view] and after["title"] == TITLES[view]


def test_unknown_hashes_still_open_the_analysis_view(dom):
    unknown = dom("skip_link")["unknown"]
    assert unknown["views"] == ["analyze"] and unknown["title"] == "Analyze | Genoarch"
    assert dom("skip_link")["page_errors"] == []


def test_a_page_opened_at_the_old_skip_link_address_opens_the_analysis_view(dom):
    opened = dom("skip_link")["opened_at_main"]
    assert opened["views"] == ["analyze"] and opened["title"] == "Analyze | Genoarch" and opened["errors"] == []
