"""F29 (WCAG 2.5.8, AA): the Remove button and the Present and Absent options of each term are at least 24 by 24 CSS pixels on their own, so that the
criterion does not depend on its spacing exception.

What this tests and what it cannot: jsdom has no layout engine (getBoundingClientRect returns zeros), so these tests read the sizes the stylesheet DECLARES
for the real elements of the page (computed style through the cascade: min-width, min-height and fixed sizes). The sizes are minimums, so a larger text size
or a text-spacing override makes the box grow instead of clipping the glyph. The boxes measured in Chrome for Testing 159 are in the report of IMP13.
Other controls (text buttons, links, the radios under Settings) are still under 24 by 24 on their own; docs/ACCESSIBILITY.md lists them. Needs jsdom.
"""
from __future__ import annotations

import re

from a11y_helpers import ROOT, a11y_session  # noqa: F401

TERMS = ["HP:0001166", "HP:0001083", "HP:0002616"]
CSS = (ROOT / "web" / "css" / "app.css").read_text()


def px(value: str) -> float:
    m = re.fullmatch(r"([0-9.]+)px", value.strip())
    return float(m.group(1)) if m else 0.0


def declared(sizes: dict) -> tuple[float, float]:
    """The smallest box the declaration guarantees: the larger of the minimum and the fixed size, per axis."""
    return max(px(sizes["min_width"]), px(sizes["width"])), max(px(sizes["min_height"]), px(sizes["height"]))


def test_remove_and_the_two_options_declare_at_least_24_by_24(a11y):
    out = a11y("target_sizes", terms=TERMS)
    assert out["page_errors"] == [] and out["rows"] == 3 and out["removes"] == 3 and out["options"] == 6
    for name in ("remove", "option"):
        w, h = declared(out[name])
        assert w >= 24 and h >= 24, f"{name} declares only {w} x {h}"


def test_the_sizes_are_minimums_so_that_a_larger_text_size_cannot_clip_them(a11y):
    out = a11y("target_sizes", terms=TERMS)
    assert px(out["remove"]["min_width"]) >= 24 and px(out["remove"]["min_height"]) >= 24
    assert px(out["option"]["min_width"]) >= 24 and px(out["option"]["min_height"]) >= 24
    assert not re.search(r"\.(?:remove|seg-opt)\s*\{[^}]*[^-]\b(?:height|width):\s*\d+px", CSS)  # no fixed height or width left on either


def test_the_declared_sizes_are_in_the_stylesheet_and_the_radio_fills_its_label():
    assert re.search(r"\.seg-opt\s*\{[^}]*min-width:\s*24px;\s*min-height:\s*24px", CSS)
    assert re.search(r"\.remove\s*\{[^}]*min-width:\s*26px;\s*min-height:\s*26px", CSS)
    assert re.search(r"\.seg-opt input\s*\{[^}]*width:\s*100%;\s*height:\s*100%", CSS)  # the radio is as large as its label, so the whole label is the target


def test_jsdom_has_no_layout_so_the_boxes_are_not_claimed_here(a11y):
    assert a11y("target_sizes", terms=TERMS)["layout_available"] is False
