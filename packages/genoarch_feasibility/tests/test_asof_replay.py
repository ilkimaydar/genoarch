"""As-of replay (S18 AT6, C4 and E1): the same stored records at an earlier as-of date give the earlier counts, and the same run twice gives the same bytes."""
from __future__ import annotations

from genoarch_feasibility import render_run_json

from .helpers import example_target, run_target


def counts(note, row="redirect_splicing"):
    precedent = {item["modality"]: item for item in note["rows"]}[row]["evidence"]["precedent"]
    return precedent["literature"], precedent["individual_patient"], precedent["registered"]["interventional"], note["excluded"]["after_asof"]


def test_an_earlier_as_of_date_gives_the_earlier_counts_and_counts_the_records_it_hides(bundle):
    raw, fixture = example_target(bundle, "T1"), bundle["precedent_fixtures"]["T1"]
    later, _, _ = run_target(bundle, raw, fixture)
    earlier, _, _ = run_target(bundle, raw, fixture, asof="2024-06-01")
    assert counts(later) == (2, 1, 1, 1)
    assert counts(earlier) == (2, 1, 0, 5), "two registered studies posted in 2025 and three papers dated 2025 to 2027 are after 2024-06-01"
    assert earlier["knowledge_asof"] == "2024-06-01" and earlier["screen_state"] == "NOTE_ISSUED"


def test_the_same_as_of_date_twice_gives_the_same_bytes(bundle):
    raw, fixture = example_target(bundle, "T1"), bundle["precedent_fixtures"]["T1"]
    first = render_run_json(run_target(bundle, raw, fixture, asof="2025-06-01")[1])
    second = render_run_json(run_target(bundle, raw, fixture, asof="2025-06-01")[1])
    assert first == second


def test_no_evidence_row_is_dated_after_the_as_of_date_at_any_as_of_date(bundle):
    raw, fixture = example_target(bundle, "T1"), bundle["precedent_fixtures"]["T1"]
    for asof in ("2024-01-01", "2024-06-01", "2025-06-01", "2026-12-23"):
        note, _, _ = run_target(bundle, raw, fixture, asof=asof)
        assert [row for row in note["evidence_rows"] if row.get("date") and row["date"] > asof] == [], asof


def test_a_therapy_triage_searched_after_the_as_of_date_is_not_shown_and_is_flagged(bundle):
    raw, fixture = example_target(bundle, "T1"), bundle["precedent_fixtures"]["T1"]
    early, _, _ = run_target(bundle, raw, fixture, asof="2024-06-01")
    late, _, _ = run_target(bundle, raw, fixture)
    assert early["therapy_on_record"] is None and "UNVERIFIED:therapy_on_record:searched_after_asof" in early["unverified"]
    assert late["therapy_on_record"]["status"] == "NO_THERAPY_FOUND_IN_SCOPE" and "UNVERIFIED:therapy_on_record:searched_after_asof" not in late["unverified"]
    assert "therapy_on_record" not in {item["kind"] for item in early["evidence_rows"]}
