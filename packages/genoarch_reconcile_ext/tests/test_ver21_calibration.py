"""Review VER21 (SB5-13): thresholds that contradict each other are refused, never used. SYNTHETIC data only."""

import json

import pytest
from genoarch_reconcile_ext import mavedb
from pydantic import ValidationError


@pytest.mark.parametrize("low, high", [(0.8, 0.2), (0.5, 0.5), (float("nan"), 0.2), (0.2, float("inf")), (float("-inf"), 0.8)])
def test_thresholds_that_contradict_each_other_or_are_not_finite_are_refused(low, high):
    with pytest.raises(ValidationError) as caught:
        mavedb.Calibration(provenance="SYNTHETIC thresholds", abnormal_at_or_below=low, normal_at_or_above=high)
    assert "must be a finite number below" in str(caught.value) and "input_value" not in str(caught.value)  # the rule is named, the numbers are not echoed


def test_ordered_finite_thresholds_are_accepted_and_classify_all_three_ways():
    cal = mavedb.Calibration(provenance="SYNTHETIC thresholds", abnormal_at_or_below=0.2, normal_at_or_above=0.8)
    assert [mavedb.classify(s, cal) for s in (0.1, 0.5, 0.9)] == ["abnormal", "indeterminate", "normal"]


def test_a_snapshot_with_contradicting_thresholds_is_refused_as_a_whole():
    doc = json.loads(_snapshot_text())
    doc["sets"][0]["calibration"]["abnormal_at_or_below"] = 0.9
    doc["sets"][0]["calibration"]["normal_at_or_above"] = 0.1
    with pytest.raises(mavedb.SnapshotError):
        mavedb.parse_snapshot(json.dumps(doc))


def _snapshot_text():
    from pathlib import Path

    return (Path(__file__).resolve().parents[1] / "examples" / "score_snapshot.synthetic.json").read_text(encoding="utf-8")
