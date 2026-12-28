"""F30: the Literature view shows 50 records at a time instead of all 619 in one table, with a pager above and below the table and a "Skip past the literature
table" link before it. The records of these tests are SYNTHETIC (130 of them: three pages of 50, 50 and 30). Needs jsdom.

The base page drew every record (619 rows and 2,256 links of the committed library, measured in Chrome for Testing 159 before this change); after it a page
holds at most 50 rows. The pager buttons use aria-disabled, so a keyboard user who reaches the end keeps focus on the control instead of losing it.
"""
from __future__ import annotations

from a11y_helpers import a11y_session  # noqa: F401

RECORDS = {"meta": {"last_checked_utc": "2026-01-01T00:00:00Z", "second_pass": False}, "entries": [
    {"id": f"SYN-{i:03d}", "authors": "Synthetic A; Synthetic B", "title": f"SYNTHETIC record {i}", "year": 2000 + i % 25, "venue": "Synthetic Journal",
     "topic": "RESOURCES", "role": "Method", "access": "SUBSCRIPTION_OR_UNKNOWN", "note": "SYNTHETIC note.", "flags": "", "doi": f"10.0000/syn{i}", "pmid": "",
     "pmcid": "", "pages": "", "volume": "1", "issue": "2", "pub_type": "Journal Article", "verified_utc": "2026-01-01T00:00:00Z"} for i in range(130)]}


def walk(a11y):
    out = a11y("literature_pages", literature=RECORDS)
    assert out["page_errors"] == []
    return out


def test_a_page_holds_at_most_fifty_rows_and_the_count_line_says_which(a11y):
    out = walk(a11y)
    first = out["first_page"]
    assert first["rows"] == 50 and first["live"] == "polite"
    assert first["count"] == "Showing 1 to 50 of 130 matching records (page 1 of 3); 130 in the library"
    assert out["second_page"]["rows"] == 50 and out["second_page"]["count"].startswith("Showing 51 to 100 of 130")
    assert out["last_page"]["rows"] == 30 and out["last_page"]["count"].startswith("Showing 101 to 130 of 130")
    assert first["first"] != out["second_page"]["first"] != out["last_page"]["first"]
    assert first["interactive"] < 50 * 5  # not the whole library: at most a page of rows with their links


def test_the_pager_is_above_and_below_and_disables_previous_on_the_first_page_and_next_on_the_last(a11y):
    out = walk(a11y)
    assert out["first_page"]["top_hidden"] is False and out["first_page"]["bottom_hidden"] is False
    assert out["first_page"]["top_text"] == "Previous page Page 1 of 3 Next page"
    assert out["first_page"]["disabled"] == ["true", "false"] and out["last_page"]["disabled"] == ["false", "true"]


def test_a_keyboard_user_keeps_focus_on_the_pager_and_is_not_dropped_at_the_end(a11y):
    out = walk(a11y)
    assert out["second_page"]["active"] == 'button.btn.neutral "Next page"'  # the button that was used is drawn again and focused
    assert out["last_page"]["active"].startswith("div.table-scroll.lit-scroll")  # its "Next page" is now disabled, so focus goes to the table
    assert out["past_the_end"]["count"] == out["last_page"]["count"]  # an aria-disabled button does nothing ...
    assert out["past_the_end"]["active"] == 'button.btn.neutral "Next page"'  # ... and keeps focus
    assert out["back_one"]["count"].startswith("Showing 51 to 100") and out["back_one"]["active"] == 'button.btn.neutral "Previous page"'


def test_a_new_sort_or_filter_goes_back_to_the_first_page(a11y):
    out = walk(a11y)
    assert out["back_one"]["count"].startswith("Showing 51 to 100")
    assert out["sorted"]["count"].startswith("Showing 1 to 50 of 130") and out["sorted"]["first"] != out["back_one"]["first"]
    assert out["filtered"]["rows"] == 12 and out["filtered"]["count"] == "Showing 12 of 130"  # one page: the old wording, no pager
    assert out["filtered"]["top_hidden"] is True and out["filtered"]["bottom_hidden"] is True


def test_the_skip_link_comes_before_the_table_and_moves_focus_after_it(a11y):
    skip = walk(a11y)["skip"]
    assert skip["before_table"] and skip["after_table"] and skip["prevented"] and skip["active"] == "lit-after"
    assert skip["hash"] == "#literature"  # the address and the view stay


def test_the_copy_buttons_say_that_they_copy_every_matching_record(a11y):
    assert walk(a11y)["copy"] == {"csv": "Copy all matching records as CSV", "ris": "Copy all matching records as RIS"}
