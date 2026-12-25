"""IMP84 steward tests: each test is named after the finding it makes permanent and failed on the base branch (see the commit message of its fix).

SYNTHETIC data only: nothing here is a real person's data.
"""

from __future__ import annotations

import pytest
from genoarch_curation import ContractError, snapshot_for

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
