"""F28 (WCAG 1.4.3, AA): text contrast of the colour tokens, computed here with the WCAG 2.x formula (relative luminance of sRGB).

--ink-3 was #6b727b: 4.53:1 on --surface (the Rank column header) and 4.16:1 on --accent-tint. It is #5f666f now: 5.81 on white, 5.41 on --surface, 4.97 on
--accent-tint, 5.20 on --warn-tint. The tests need no browser. tests/js/test_a11y_contrast_dom.py goes one step further and checks every text node that
the five views render (jsdom with the stylesheet's colours resolved); the report of IMP13 adds the same sweep in a real browser.
"""
from __future__ import annotations

import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[2] / "web" / "css" / "app.css").read_text()
TEXT_TOKENS = ["ink", "ink-2", "ink-3", "accent", "warn"]
SURFACE_TOKENS = ["bg", "surface", "accent-tint", "warn-tint"]


def tokens() -> dict[str, str]:
    root = re.search(r":root\s*\{(.*?)\n\}", CSS, re.S).group(1)
    return {m.group(1): m.group(2).lower() for m in re.finditer(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", root)}


def luminance(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_the_formula_reproduces_known_values():
    assert round(ratio("#000000", "#ffffff"), 2) == 21.0
    assert round(ratio("#14171a", "#ffffff"), 2) == 17.99  # --ink on --bg, as the stylesheet comment says
    assert round(ratio("#6b727b", "#f6f7f8"), 2) == 4.53 and round(ratio("#6b727b", "#e8eef5"), 2) == 4.16  # the old --ink-3, the values UX01 measured


def test_ink_3_is_the_darker_grey_and_every_text_token_passes_on_every_surface_it_can_meet():
    t = tokens()
    assert t["ink-3"] == "#5f666f"
    rows = {(a, b): ratio(t[a], t[b]) for a in TEXT_TOKENS for b in SURFACE_TOKENS}
    failing = {k: round(v, 2) for k, v in rows.items() if v < 4.5}
    assert failing == {}, failing
    assert [round(rows[("ink-3", b)], 2) for b in SURFACE_TOKENS] == [5.81, 5.41, 4.97, 5.20]
    assert round(min(rows.values()), 2) == 4.97  # the lowest pair of the whole matrix is ink-3 on accent-tint


def test_light_text_on_the_two_dark_fills_passes():
    t = tokens()  # the selected Present option (bg on accent), the selected Absent option (bg on ink), the text selection
    assert ratio(t["bg"], t["accent"]) >= 4.5 and ratio(t["bg"], t["ink"]) >= 4.5


def test_borders_of_controls_pass_the_non_text_minimum_of_3_to_1():
    t = tokens()
    assert ratio(t["ink-3"], t["bg"]) >= 3.0 and ratio(t["ink-3"], t["surface"]) >= 3.0  # input and toggle borders use --ink-3
    assert ratio(t["accent"], t["bg"]) >= 3.0  # the focus ring


def test_the_old_value_is_gone_and_the_comment_names_the_new_ratios():
    assert "#6b727b" not in re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)  # only a comment may still name it
    assert "5.81 on bg, 5.41 on surface, 4.97 on accent-tint" in CSS
