"""S07 engine: the as-of edges and the hit edge pinned on both sides (rows S07/12 and S07/13, the gates of sections 4 and 6). SYNTHETIC data only.

The spec words them as "a reference needs published_at at most D", "assay_date after D is refused", "a calibration cell built from sources after D is
unavailable" and, for a hit, an adjusted p "at most alpha". A flip of the comparator at the edge itself left the whole suite green for each of the four.
"""

import pytest
from genoarch_omics import ASOF_CODE, run_s07
from helpers import REFERENCE, flat_calibration, load_bundle, load_calibration, single_lane_input


def run(raw, cal):
    return run_s07(load_bundle(raw), load_calibration(cal))


def only_lane(out):
    return next(c for c in out.candidates if c.id == "c1").lanes[0]


@pytest.mark.parametrize(("published", "refused"), [("2026-12-22", False), ("2026-12-23", False), ("2026-12-24", True)])
def test_a_reference_published_on_the_as_of_day_is_usable_and_a_day_later_is_not(published, refused):
    raw = single_lane_input(reference=dict(REFERENCE, published_at=published))  # the as-of date of this input is 2026-12-23
    assert raw["knowledge_asof"] == "2026-12-23"
    out = run(raw, flat_calibration(0.93))
    assert [a.code for a in out.abstentions] == ([ASOF_CODE] if refused else [])
    assert (only_lane(out).outcome == "not_testable") is refused


@pytest.mark.parametrize(("assay", "refused"), [("2026-12-22", False), ("2026-12-23", False), ("2026-12-24", True)])
def test_an_assay_dated_on_the_as_of_day_is_accepted_and_a_day_later_is_refused(assay, refused):
    out = run(single_lane_input(assay_date=assay), flat_calibration(0.93))
    assert (out.verdict == "abstained") is refused
    assert [a.code for a in out.abstentions] == ([ASOF_CODE] if refused else [])


@pytest.mark.parametrize(("sources", "calibrated"), [("2026-12-22", True), ("2026-12-23", True), ("2026-12-24", False)])
def test_a_calibration_cell_built_from_sources_dated_on_the_as_of_day_is_available_and_a_day_later_is_not(sources, calibrated):
    lane = only_lane(run(single_lane_input(), flat_calibration(0.93, sources=sources)))
    assert lane.calibrated is calibrated and (lane.lr < 1.0) is calibrated


@pytest.mark.parametrize(("p", "outcome"), [(0.0499, "hit"), (0.05, "hit"), (0.0501, "no_hit")])
def test_an_adjusted_p_equal_to_alpha_is_a_hit_and_just_above_is_not(p, outcome):
    row = {"candidate_id": "c1", "p": p, "effect": -1.2, "mu": 380.0, "phi": 0.02}  # one pre-specified test, so the adjusted p is the raw p
    lane = only_lane(run(single_lane_input(row=row), flat_calibration(0.93, xs=40, ns=40, xf=0, nf=1000)))
    assert lane.outcome == outcome
