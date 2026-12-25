"""A2 of S04 section 8: the interval table, its endpoints, its as-of rule; the encoded numbers equal the specification's reference."""

from __future__ import annotations

import pytest
from genoarch_evidence import tables

from ._helpers import load_reference

NAMES = {
    "BayesDel": "bayesdel",
    "MutPred2": "mutpred2",
    "REVEL": "revel",
    "VEST4": "vest4",
    "AlphaMissense": "alphamissense",
    "ESM1b": "esm1b",
    "VARITY_R": "varity_r",
}


def _reference():
    return load_reference()


def test_encoded_bands_equal_the_reference_file():
    ref = _reference()
    assert {NAMES[k]: tuple(tuple(b) for b in v) for k, v in ref.BANDS.items()} == {k: tuple(v) for k, v in tables.BANDS.items()}


def test_every_finite_endpoint_scores_its_own_band_and_agrees_with_the_reference():
    ref, checked = _reference(), 0
    for name, bands in tables.BANDS.items():
        for lo, hi, pts in bands:
            for endpoint in (lo, hi):
                if endpoint is not None:
                    assert tables.band_points(endpoint, bands) == pts, (name, endpoint)
                    assert tables.band_points(endpoint, bands) == ref.band_points(endpoint, ref.BANDS[[k for k, v in NAMES.items() if v == name][0]])
                    checked += 1
    assert checked == 2 * sum(len(b) for b in tables.BANDS.values()) - 2 * len(tables.BANDS)  # every band has two ends, except the open ones


def test_the_worked_example_bands():
    assert tables.band_points(0.93, tables.BANDS["alphamissense"]) == 2 and tables.band_label(0.93, tables.BANDS["alphamissense"]) == "[0.906,0.971]"
    assert tables.band_points(-13.0, tables.BANDS["esm1b"]) == 2 and tables.band_label(-13.0, tables.BANDS["esm1b"]) == "[-13.9,-12.2]"
    assert tables.band_points(0.99, tables.BANDS["alphamissense"]) == 4 and tables.band_points(-24.0, tables.BANDS["esm1b"]) == 4
    assert tables.band_points(-30.0, tables.BANDS["esm1b"]) == 4 and tables.band_points(0.0, tables.BANDS["alphamissense"]) == -3


def test_a_score_in_a_gap_takes_the_neighbour_with_fewer_points():
    bands = tables.BANDS["alphamissense"]
    assert tables.band_points(0.9055, bands) == 1  # between 0.792-0.905 (+1) and 0.906-0.971 (+2)
    assert tables.band_points(0.0705, bands) == -2  # between -3 and -2: the neighbour nearer zero
    assert tables.band_label(0.9055, bands) == "[0.792,0.905]"


def test_as_of_selection():
    assert tables.select_table(None).table_id == "BG25-T1"
    assert tables.select_table("2025-06-30").table_id == "BG25-T1"
    assert tables.select_table("2025-06-29") is None  # a month-only date is read at its last day
    assert tables.select_table("2024-01-04") is None  # before any encoded table (PE22 is registered without bands)
    assert tables.earliest_table_date() == "2025-06-30"


@pytest.mark.parametrize(
    "text,expected", [("2025-06", "2025-06-30"), ("2024-02", "2024-02-29"), ("2023-02", "2023-02-28"), ("2024-02-10", "2024-02-10"), ("2100-02", "2100-02-28")]
)
def test_period_end(text, expected):
    assert tables.period_end(text) == expected
