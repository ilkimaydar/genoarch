"""Regression tests added by the independent review VER12 (2026-12-25). Everything here is SYNTHETIC."""
from __future__ import annotations

from genoarch_pedigree import run

from ._helpers import family_request, nuclear


def test_the_report_lists_at_most_the_top_three_next_best_tests() -> None:
    """S16 section 4.6 keeps the three best tests; four relatives are untyped here (M, C4, C5, C6), so the cut must give exactly three."""
    out = run(family_request(nuclear(6), {"F": "het", "C1": "het", "C2": "het", "C3": "ref"}))
    seg = out["segregation"]
    assert seg["status"] == "OK"
    tests = seg["next_best_tests"]
    assert len(tests) == 3
    assert {t["id"] for t in tests} <= {"M", "C4", "C5", "C6"}
    gains = [t["expected_log10_bf_gain"] for t in tests]
    assert gains == sorted(gains, reverse=True)
