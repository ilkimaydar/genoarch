"""S01-17: abstention by annotation-depth tertile and source."""
import pytest
from genoarch_phenotyping_ext import DepthRecord, annotation_depth, depth_report, source_of, tertile_cuts, tertile_of
from genoarch_phenotyping_ext import constants as C


def rec(n, depth, verdict="proceed", source="OMIM", reason="SET_WITHIN_KMAX"):
    return DepthRecord(case_id=f"c{n:03d}", gold_disease=f"{source}:{n}", annotation_depth=depth, source=source, verdict=verdict, reason_code=reason)


def test_cuts_are_nearest_rank_and_equal_depths_share_a_tertile():
    assert tertile_cuts(list(range(1, 10))) == (3, 6)
    assert tertile_cuts([5] * 9) == (5, 5) and {tertile_of(5, (5, 5))} == {"low"}
    assert [tertile_of(d, (3, 6)) for d in (1, 3, 4, 6, 7, 9)] == ["low", "low", "mid", "mid", "high", "high"]


def test_no_records_is_an_error():
    with pytest.raises(ValueError):
        tertile_cuts([])
    with pytest.raises(ValueError):
        depth_report([])


def mixed():
    rows = [rec(n, n, "abstain" if n <= 5 else "proceed", reason="SET_TOO_LARGE" if n % 2 else "SET_EMPTY") for n in range(1, 10)]
    rows += [rec(10 + n, 20 + n, "proceed", source="ORPHA") for n in range(3)]
    return rows


def test_counts_rates_and_the_gap_by_tertile():
    report = depth_report(mixed())
    assert report["n_records"] == 12 and report["tertile_cuts"] == [4, 8]
    low, mid, high = (report["by_tertile"][t] for t in C.TERTILES)
    assert (low["n"], low["n_abstain"], low["abstain_rate"]) == (4, 4, 1.0)
    assert (mid["n"], mid["n_abstain"], mid["abstain_rate"]) == (4, 1, 0.25) and (high["n"], high["n_abstain"], high["abstain_rate"]) == (4, 0, 0.0)
    assert report["gap_low_minus_high"] == 1.0 and report["interpretable"] is True
    assert low["abstain_reasons"] == {"SET_EMPTY": 2, "SET_TOO_LARGE": 2} and (low["depth_min"], low["depth_max"]) == (1, 4)


def test_by_source_and_the_cross_table():
    report = depth_report(mixed())
    assert report["by_source"]["OMIM"]["n"] == 9 and report["by_source"]["ORPHA"]["n"] == 3 and report["by_source"]["ORPHA"]["abstain_rate"] == 0.0
    assert report["tertile_by_source"]["high"]["ORPHA"]["n"] == 3 and report["tertile_by_source"]["low"]["ORPHA"]["n"] == 0
    assert report["tertile_by_source"]["low"]["ORPHA"]["abstain_rate"] is None


def test_the_cells_partition_the_records():
    report = depth_report(mixed())
    assert sum(report["by_tertile"][t]["n"] for t in C.TERTILES) == sum(c["n"] for c in report["by_source"].values()) == 12


def test_all_missing_calibration_abstentions_make_the_rates_uninterpretable():
    rows = [rec(n, n, "abstain", reason="GATE_NOT_CALIBRATED") for n in range(1, 7)]
    report = depth_report(rows)
    assert report["interpretable"] is False and any("missing calibration" in note for note in report["notes"])
    assert report["gap_low_minus_high"] == 0.0


def test_the_equity_note_is_always_there_and_says_the_gap_is_not_caution():
    assert depth_report(mixed())["notes"][0] == C.DISPARITY_NOTE and "not evidence of caution" in C.DISPARITY_NOTE


def test_source_prefixes():
    assert [source_of(x) for x in ("OMIM:1", "orpha:2", "DECIPHER:3", "MONDO:4", "plain")] == ["OMIM", "ORPHA", "DECIPHER", "other", "other"]


def test_annotation_depth_is_the_number_of_annotated_terms(mini_engine):
    assert annotation_depth(mini_engine.kb, "OMIM:100001") == 5 and annotation_depth(mini_engine.kb, "OMIM:100004") == 1
    with pytest.raises(KeyError):
        annotation_depth(mini_engine.kb, "OMIM:999999")
