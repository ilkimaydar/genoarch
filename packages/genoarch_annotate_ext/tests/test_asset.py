"""SB2-03: size report, shift-window rule and terms gate for the pinned asset (SYNTHETIC only; a real MANE or RefSeq asset stays UNVERIFIED and is
refused)."""

import copy

import genoarch_annotate_ext.asset as asset
import pytest
from genoarch_annotate.hgvs3b import Reference
from genoarch_annotate_ext.decisions import AssetTermsPolicy

from ._helpers import fixture

REFERENCE = fixture("synthetic_reference.json")


def test_the_synthetic_asset_passes_with_its_size_and_every_span_covered():
    report = asset.check_asset(REFERENCE)
    assert report.ok and report.bases_held == 420 and report.transcripts == 2 and report.exons == 6
    assert all(row.covered for row in report.rows) and report.fits is None
    assert report.to_dict()["size"] == {"bases_held": 420, "transcripts": 2, "exons": 6, "budget_bases": None, "fits": None}


def test_a_budget_is_a_size_rule_with_a_boundary_on_each_side():
    assert asset.check_asset(REFERENCE, budget_bases=420).fits is True
    assert asset.check_asset(REFERENCE, budget_bases=419).fits is False
    with pytest.raises(asset.AssetRefused) as caught:
        asset.load_reference(REFERENCE, budget_bases=419)
    assert caught.value.code == "ASSET_OVER_BUDGET"


def test_the_whole_genomic_span_is_the_rule_and_the_margin_is_included_up_to_the_edge():
    # transcript SYNT_000001.1 spans 21..170 of a contig that holds 1..180
    assert asset.check_asset(REFERENCE, margin=10).ok
    assert asset.check_asset(REFERENCE, margin=10).rows[0].slack_left == 20
    refused = asset.check_asset(REFERENCE, margin=11)
    assert not refused.ok and ("ASSET_SPAN_NOT_COVERED", "SYNT_000001.1") in refused.problems
    for bad in (-1, True, 1.5):
        with pytest.raises(ValueError):
            asset.check_asset(REFERENCE, margin=bad)


def _windowed(start):
    data = copy.deepcopy(REFERENCE)
    for contig in data["contigs"]:
        if contig["accession"] == "SYNC_000001.1":
            contig["window_start"] = start
            contig["sequence"] = contig["sequence"][start - 1 :]
    return data


def test_a_window_that_cuts_the_span_is_refused_with_the_transcript_named():
    assert asset.check_asset(_windowed(21)).ok  # the span starts at 21: held exactly
    cut = asset.check_asset(_windowed(22))
    assert not cut.ok and cut.problems == (("ASSET_SPAN_NOT_COVERED", "SYNT_000001.1"),)


def test_problems_are_named_for_a_missing_contig_a_missing_pinned_transcript_and_a_bad_window():
    data = copy.deepcopy(REFERENCE)
    data["transcripts"][0]["contig"] = "SYNC_999999.1"
    assert ("ASSET_CONTIG_MISSING", "SYNT_000001.1") in asset.check_asset(data).problems
    data = copy.deepcopy(REFERENCE)
    data["pinned_set"].append("SYNT_000009.1")
    assert ("ASSET_PINNED_TRANSCRIPT_MISSING", "SYNT_000009.1") in asset.check_asset(data).problems
    assert any(code == "ASSET_WINDOW_INVALID" for code, _ in asset.check_asset(_windowed(0)).problems)


def test_a_synthetic_asset_loads_into_the_r12_reference():
    reference, report = asset.load_reference(REFERENCE)
    assert isinstance(reference, Reference) and report.ok


def test_a_real_asset_is_refused_until_a_person_records_the_terms_decision():
    real = {k: v for k, v in REFERENCE.items() if k != "synthetic"}
    with pytest.raises(asset.AssetRefused) as caught:
        asset.load_reference(real)
    assert caught.value.code == "ASSET_TERMS_NOT_RECORDED"
    # another owner value changes the answer: with the decision recorded the next gate speaks (the R12 reader takes SYNTHETIC assets only)
    with pytest.raises(asset.AssetRefused) as caught:
        asset.load_reference(real, terms=AssetTermsPolicy(terms_decision_recorded=True))
    assert caught.value.code == "ASSET_REAL_NOT_SUPPORTED"


def test_a_windowed_synthetic_asset_that_passes_the_check_is_still_not_a_complete_contig():
    data = copy.deepcopy(REFERENCE)
    for contig in data["contigs"]:
        if contig["accession"] == "SYNC_000001.1":
            contig["sequence"] = contig["sequence"][:175]
    assert asset.check_asset(data).ok
    with pytest.raises(asset.AssetRefused) as caught:
        asset.load_reference(data)
    assert caught.value.code == "ASSET_NOT_COMPLETE"


def test_the_refusal_names_the_code_and_the_accession_not_the_sequence():
    data = _windowed(22)
    with pytest.raises(asset.AssetRefused) as caught:
        asset.load_reference(data)
    assert caught.value.code == "ASSET_SPAN_NOT_COVERED" and caught.value.detail == "SYNT_000001.1"
    assert data["contigs"][0]["sequence"][:20] not in str(caught.value)


SEQUENCE = "CAGTTTTTTTGAC"  # a run of seven T at 0-based positions 3 to 9


def test_a_shift_computed_on_a_window_that_cuts_a_repeat_run_differs_from_the_whole_sequence():
    whole = asset.shift_changes_with_window(SEQUENCE, 6, 7, "", 1, 13)
    cut = asset.shift_changes_with_window(SEQUENCE, 6, 7, "", 6, 13)
    assert whole["same"] is True
    assert cut["same"] is False and cut["full"] != cut["windowed"]


def test_the_shift_probe_wants_the_edit_inside_the_held_part():
    with pytest.raises(ValueError):
        asset.shift_changes_with_window(SEQUENCE, 2, 3, "", 6, 13)
    with pytest.raises(ValueError):
        asset.shift_changes_with_window(SEQUENCE, 6, 14, "", 1, 13)
