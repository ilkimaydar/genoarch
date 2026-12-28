"""IMP84 steward tests: each test is named after the finding it makes permanent and failed on the base branch (see the commit message of its fix).

SYNTHETIC data only: nothing here is a real person's data.
"""

from __future__ import annotations

import pytest
from genoarch_curation import ContractError, S03Variant, ScoreRow, make_item, score_variants, snapshot_for

from .helpers import DIGEST, VARIANT, bridge_input, payload, scenario

# `date.fromisoformat` of Python 3.11 and later takes the first two forms, which 3.10 refuses; the rest it refuses on every interpreter.
NOT_A_YYYY_MM_DD_DAY = ["20260601", "2026-W23-1", "2026-6-1", " 2026-06-01", "2026-06-01T00:00", "typed-by-the-caller-1"]
ARCHIVES = ["2026-01-01", "2026-05-01"]


# ---- IMP84-N02: the snapshot choice reads the as-of text and the archive dates only as YYYY-MM-DD -------------------------------------
@pytest.mark.parametrize("as_of", NOT_A_YYYY_MM_DD_DAY)
def test_imp84_n02_snapshot_for_reads_the_as_of_text_only_as_yyyy_mm_dd_and_repeats_no_text(as_of):
    with pytest.raises(ContractError) as caught:
        snapshot_for(as_of, ARCHIVES)
    assert (caught.value.code, caught.value.path) == ("NOT_A_DATE", "as_of") and str(caught.value) == "NOT_A_DATE at as_of"


@pytest.mark.parametrize("archive", NOT_A_YYYY_MM_DD_DAY)
def test_imp84_n02_snapshot_for_reads_an_archive_date_only_as_yyyy_mm_dd_and_repeats_no_text(archive):
    with pytest.raises(ContractError) as caught:
        snapshot_for("2026-06-01", [archive, "2026-05-01"])
    assert (caught.value.code, caught.value.path) == ("NOT_A_DATE", "archives") and str(caught.value) == "NOT_A_DATE at archives"


def test_imp84_n02_snapshot_for_still_chooses_by_day_for_dates_written_yyyy_mm_dd():
    assert snapshot_for("2026-06-01", ARCHIVES) == {"quality": "exact", "snapshot": "2026-05-01"}
    assert snapshot_for("2026-05-01", ARCHIVES) == {"quality": "exact", "snapshot": "2026-05-01"}  # the day itself counts
    assert snapshot_for("2025-12-31", ARCHIVES) == {"quality": "refused", "snapshot": None}
    assert snapshot_for(None, ARCHIVES) == {"quality": "current", "snapshot": "2026-05-01"}
    assert snapshot_for("2026-06-01", []) == {"quality": "refused", "snapshot": None}


# ---- IMP84-N03: the other readers of the package (4b splice scores, 4f bridge input, 4g item date) read their day texts only as YYYY-MM-DD ---------
def _code_and_path(caught) -> tuple:
    return caught.value.code, caught.value.path


@pytest.mark.parametrize("as_of", ["20240924", "2024-W39-2", "2024-9-24"])
def test_imp84_n03_a_bridge_input_reads_the_as_of_text_only_as_yyyy_mm_dd(as_of):
    with pytest.raises(ContractError) as caught:
        bridge_input({"s02": {"state": "OK", "permits": {"denovo": "n/a", "segregation": True}}, "as_of": as_of})
    assert _code_and_path(caught) == ("NOT_A_DATE", "as_of") and str(caught.value) == "NOT_A_DATE at as_of"


@pytest.mark.parametrize("as_of", ["20230622", "2023-W25-4", "2023-6-22"])
def test_imp84_n03_the_splice_scores_read_the_as_of_text_only_as_yyyy_mm_dd(as_of):
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    row = ScoreRow(VARIANT, "spliceai", "R", DIGEST, "T", "GRCh38", 0.5)
    with pytest.raises(ContractError) as caught:
        score_variants([v], [row], licence_mode="academic_nc", as_of=as_of)
    assert _code_and_path(caught) == ("NOT_A_DATE", "as_of")


@pytest.mark.parametrize("day", ["20261001", "2026-W40-4", "2026-10-1"])
def test_imp84_n03_an_item_reads_its_evidence_date_only_as_yyyy_mm_dd(day):
    with pytest.raises(ContractError) as caught:
        make_item("x", "4f", payload("PS2", 2, day, "SYN-CASE-1"))
    assert _code_and_path(caught) == ("NOT_A_DATE", "payload.evidence_date")


def test_imp84_n03_texts_written_yyyy_mm_dd_still_give_the_same_answers():
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    row = ScoreRow(VARIANT, "spliceai", "R", DIGEST, "T", "GRCh38", 0.5)
    assert score_variants([v], [row], licence_mode="academic_nc", as_of="2023-06-22")["variants"][0]["evidence"] == [{"code": "PP3", "points": 1}]
    assert make_item("x", "4f", payload("PS2", 2, "2026-10-01", "SYN-CASE-1")).payload["evidence_date"] == "2026-10-01"
    assert scenario(2).replay("2026-12-05T00:00:00Z")["counted"] == ["it1"]
    assert bridge_input({"s02": {"state": "OK", "permits": {"denovo": "n/a", "segregation": True}}, "as_of": "2024-09-24"}).as_of == "2024-09-24"
