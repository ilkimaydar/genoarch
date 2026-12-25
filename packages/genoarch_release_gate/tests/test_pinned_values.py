"""Two numbers of the release gate that earlier tests imported from the source and so never held by value (VER20-14): the 15 bins of ECE and the 12
not-run rows that the release notes list before they fold the rest into one counted line. Every case here is SYNTHETIC (invented numbers)."""

from __future__ import annotations

import inspect
import math

import pytest
from genoarch_qa import load_registry
from genoarch_release_gate import build_leakage_record, ece, render_release_notes
from genoarch_release_gate.constants import ECE_BINS
from genoarch_release_gate.overlap import stratum_ece
from genoarch_release_gate.release_notes import MAX_NOT_RUN_LISTED

from .test_release_notes import notes_input, verdict


def _stream(seed, count):
    """A fixed pseudo-random stream in [0, 1) from a linear congruential step (no clock, no random module): the same numbers on every interpreter."""
    out, state = [], seed
    for _ in range(count):
        state = (1103515245 * state + 12345) % 2**31
        out.append(state / 2**31)
    return out


# 120 invented confidences and outcomes; the chance of a hit rises with the confidence. No value sits on a bin edge.
CONFIDENCES = _stream(20261225, 120)
OUTCOMES = [draw < 0.25 + 0.5 * conf for draw, conf in zip(_stream(7, 120), CONFIDENCES)]


def _binned_gap(confidences, correct, bins):
    """E0's binning written out again in plain loops: equal-width bins, the first closed on both sides, the others open on the left."""
    cells = {}
    for conf, hit in zip(confidences, correct):
        cell = cells.setdefault(min(bins - 1, max(0, math.ceil(conf * bins) - 1)), [0, 0.0, 0.0])
        cell[0] += 1
        cell[1] += conf
        cell[2] += float(hit)
    n = len(confidences)
    return sum(count / n * abs(conf_sum / count - hit_sum / count) for count, conf_sum, hit_sum in cells.values())


def test_the_default_bin_count_is_fifteen_by_value():
    assert ECE_BINS == 15
    assert inspect.signature(ece).parameters["bins"].default == 15
    assert inspect.signature(stratum_ece).parameters["bins"].default == 15
    assert inspect.signature(build_leakage_record).parameters["ece_bins"].default == 15


def test_ece_without_a_bin_count_equals_the_fifteen_bin_value_and_no_neighbour():
    default = ece(CONFIDENCES, OUTCOMES)
    assert default == pytest.approx(_binned_gap(CONFIDENCES, OUTCOMES, 15), abs=1e-9)
    assert default == pytest.approx(ece(CONFIDENCES, OUTCOMES, bins=15), abs=1e-12)
    for other in (10, 12, 13, 14, 16, 17, 20):  # the sample is built so that none of these gives the 15-bin value (the least gap is about 0.007)
        assert abs(default - ece(CONFIDENCES, OUTCOMES, bins=other)) > 1e-3


def _not_run_section(count):
    """The "Not run" section of the notes for a verdict with exactly `count` NOT_RUN rows, taken from the registry's R1 rows."""
    ids = [c.criterion_id for c in load_registry().criteria if c.target == "R1"]
    unmeasured = [r.criterion_id for r in verdict(ids=ids).rows if r.status == "NOT_RUN"]
    assert len(unmeasured) > MAX_NOT_RUN_LISTED + 1, "the registry no longer has enough unmeasured R1 rows for this pin"
    v = verdict(ids=unmeasured[:count])
    assert sum(1 for r in v.rows if r.status == "NOT_RUN") == count
    return render_release_notes(notes_input(v)).split("## Not run")[1].split("## Pins")[0]


def test_twelve_not_run_rows_are_all_listed_and_the_thirteenth_is_folded_into_a_counted_line():
    assert MAX_NOT_RUN_LISTED == 12
    twelve = _not_run_section(12)
    assert twelve.count("reason code") == 12 and "more row(s) not run" not in twelve
    thirteen = _not_run_section(13)
    assert thirteen.count("reason code") == 12 and "- 1 more row(s) not run: 1 with NOT_RUN." in thirteen
