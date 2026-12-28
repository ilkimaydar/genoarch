"""F28 (WCAG 1.4.3): every text node that the five views render, with the colour and the background the stylesheet gives it, has a contrast of at least 4.5:1.

The sweep runs in jsdom with the stylesheet's custom properties resolved (jsdom does not resolve var()): the Analyze view in four states (answered with the
settings open, the link box and a ruled-out disease, abstained, with an absent term), the Method, Literature (SYNTHETIC records), About and Legal views, and the
failure look of the status line. It sees text nodes only: placeholder text, borders and the focus ring are not text nodes and are covered by
tests/core/test_a11y_contrast.py (token matrix). jsdom is not a browser; the report of IMP13 has the same sweep in Chrome for Testing. Needs jsdom.
"""
from __future__ import annotations

from a11y_helpers import a11y_session  # noqa: F401

LITERATURE = {"meta": {"last_checked_utc": "2026-01-01T00:00:00Z", "second_pass": False}, "entries": [
    {"id": f"SYN-{i}", "authors": "Synthetic A; Synthetic B", "title": f"SYNTHETIC record {i}", "year": 2020 + i, "venue": "Synthetic Journal",
     "topic": "RESOURCES", "role": "Method", "access": "SUBSCRIPTION_OR_UNKNOWN", "note": "SYNTHETIC note.", "flags": "", "doi": f"10.0000/syn{i}",
     "pmid": "", "pmcid": "", "pages": "", "volume": "1", "issue": "2", "pub_type": "Journal Article", "verified_utc": "2026-01-01T00:00:00Z"}
    for i in range(3)]}
SPEC = dict(abstain_terms=["HP:0001083", "HP:0000545"], extra_terms=["HP:0001250"], literature=LITERATURE)


def lum(rgb) -> float:
    lin = [c / 255 / 12.92 if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(fg, bg) -> float:
    hi, lo = sorted((lum(fg), lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_every_rendered_text_pair_on_the_five_views_is_at_least_4_5_to_1(a11y):
    out = a11y("contrast_sweep", **SPEC)
    assert out["page_errors"] == []
    assert {"method", "literature", "about", "legal"} <= set(out["states"]) and len([s for s in out["states"] if s.startswith("analyze")]) == 5
    rows = sorted(((ratio(p["fg"], p["bg"]), p) for p in out["pairs"].values()), key=lambda r: r[0])
    low = [(round(r, 2), p["fg"], p["bg"], p["sample"], p["where"], p["seen_in"]) for r, p in rows if r < 4.5]
    assert low == [], low
    assert len(rows) >= 12  # the sweep saw the real variety of pairs, not one colour


def test_the_sweep_sees_the_darkened_ink_3_and_the_pairs_of_each_view(a11y):
    out = a11y("contrast_sweep", **SPEC)
    pairs = list(out["pairs"].values())
    ink3 = [p for p in pairs if p["fg"] == [95, 102, 111]]  # #5f666f
    assert ink3, "no text uses --ink-3 in the sweep: the pairs the finding is about were not seen"
    assert not [p for p in pairs if p["fg"] == [107, 114, 123]]  # the old #6b727b is nowhere
    seen = {s for p in pairs for s in p["seen_in"]}
    assert {"method", "literature", "about", "legal", "analyze: abstained", "analyze: load failure"} <= seen
