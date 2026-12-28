"""Phase B target registry and the end-to-end event corpus (task 13)."""

from __future__ import annotations

import pytest
from genoarch_release_gate import PHASE_B_ROWS, UNSET, EventRecord, LabelSource, PhaseBRow, build_corpus, readiness, readiness_table
from genoarch_release_gate.phase_b import rejection_counts

ROWS = {r.row_id: r for r in PHASE_B_ROWS}
LICENCES = {
    "SRC-A": LabelSource(source_id="SRC-A", name="fixture source", licence_class="OPEN_CC0"),
    "SRC-U": LabelSource(source_id="SRC-U", name="fixture source, class unresolved", licence_class="UNKNOWN"),
}


def rec(event_id, row="PB-S11", unit="T1", asof="2018-12-31", observed=True, evidence="2019-02-01", maturity=None, approval_year=None):
    return EventRecord(
        event_id=event_id,
        row_id=row,
        unit_id=unit,
        output_frozen_asof=asof,
        label_observed=observed,
        label_evidence_date=evidence,
        label_source="SRC-A",
        knowledge_maturity=maturity,
        approval_year=approval_year,
    )


def test_the_registry_has_the_seven_rows_of_the_section_5_table_with_the_spec_numbers():
    assert [r.stage for r in PHASE_B_ROWS] == ["S09", "S10 C1", "S10 C2", "S11", "S12", "S13", "End to end"]
    minimums = {r.row_id: [(m.count, m.unit_label, m.status_if_below) for m in r.minimums] for r in PHASE_B_ROWS}
    assert minimums["PB-S09"] == [(50, "held-out genes per class", UNSET)] and minimums["PB-S10-C1"] == [(100, "per stratum", UNSET)] == minimums["PB-S10-C2"]
    assert minimums["PB-S11"] == [(1000, "replicated pairs", UNSET), (100, "targets", "guarantee: none")]
    assert minimums["PB-S12"] == [(300, "compounds", UNSET), (50, "actives", UNSET), (50, "inactives", UNSET)]
    assert minimums["PB-S13"] == [(100, "units", "not_calibrated")] and minimums["PB-E2E"] == [(None, UNSET, UNSET)]


def test_every_row_states_its_items_and_no_coverage_number_exists_yet():
    for row in PHASE_B_ROWS:
        assert row.event and row.label_source and row.split_rule and row.strata and row.minimums
        assert row.coverage == UNSET and row.spec_section == "5" and row.row_id.startswith("PB-")
    assert ROWS["PB-S10-C1"].date_field.startswith("model_created_date") and ROWS["PB-E2E"].date_field == "evidence timestamp"
    assert ROWS["PB-S12"].date_field == UNSET and ROWS["PB-S13"].other_rules == ("unknown training inventory: leakage_unknown",)
    assert len({r.row_id for r in PHASE_B_ROWS}) == 7


def test_a_row_cannot_be_edited_or_extended():
    with pytest.raises(ValueError):
        PHASE_B_ROWS[0].event = "other"  # frozen
    with pytest.raises(ValueError):
        PhaseBRow.model_validate({**PHASE_B_ROWS[0].model_dump(), "email": "x"})


def test_a_label_counts_only_with_an_evidence_timestamp_after_the_as_of_date():
    corpus = build_corpus(
        [
            rec("E1"),
            rec("E2", evidence="2018-12-31"),
            rec("E3", evidence="2018-01-01"),
            rec("E4", evidence=None, approval_year=2019),
            rec("E5", observed=None, evidence=None),
            rec("E6", row="PB-NONE"),
        ]
    )
    assert rejection_counts(corpus) == {"LABEL_NOT_AFTER_ASOF": 2, "NO_EVIDENCE_TIMESTAMP": 1, "UNKNOWN_ROW": 1}
    block = corpus.rows[0]
    assert (block.row_id, block.outputs, block.observable, block.positives, block.negatives) == ("PB-S11", 2, 1, 1, 0) and block.coverage == 0.5


def test_a_repeated_event_id_is_refused_and_input_order_does_not_matter():
    a, b = rec("E1"), rec("E2", unit="T2", observed=False)
    assert rejection_counts(build_corpus([a, a])) == {"DUPLICATE_EVENT_ID": 1}
    assert build_corpus([a, b]) == build_corpus([b, a])


def test_counts_by_stratum_and_unit():
    corpus = build_corpus(
        [
            rec("E1", row="PB-S09", unit="G1", maturity="x"),
            rec("E2", row="PB-S09", unit="G1", maturity="x"),
            rec("E3", row="PB-S09", unit="G2", maturity="y"),
            rec("E4", row="PB-S09", unit="G3", maturity=None),
        ]
    )
    assert corpus.rows[0].by_stratum == (("UNSET", 1, 1), ("x", 2, 1), ("y", 1, 1)) and corpus.rows[0].units == 3


def test_readiness_words_come_from_the_spec_and_claims_are_never_allowed():
    many = build_corpus([rec(f"E{i}", unit=f"T{i}", observed=i % 2 == 0) for i in range(5)])
    s11 = readiness(ROWS["PB-S11"], many.rows[0], LICENCES, ["SRC-A"])
    assert s11.count_status == "guarantee: none" and s11.licence_status == "UNVERIFIED" and s11.claims_allowed is False and len(s11.notes) == 2
    e2e = readiness(ROWS["PB-E2E"], build_corpus([rec("E1", row="PB-E2E")]).rows[0], LICENCES, ["SRC-A"])
    assert e2e.count_status == "MINIMUM_UNSET" and "first baseline" in e2e.notes[0] and e2e.claims_allowed is False
    assert readiness(ROWS["PB-S11"], None, LICENCES, ["SRC-A"]).count_status == "NO_CORPUS"


def test_a_row_that_meets_every_minimum_is_still_not_allowed_to_claim():
    big = build_corpus([rec(f"E{i}", row="PB-S11", unit=f"T{i % 120}", observed=True) for i in range(1100)])
    done = readiness(ROWS["PB-S11"], big.rows[0], LICENCES, ["SRC-A"])
    assert done.count_status == "MEETS_MINIMUM" and done.claims_allowed is False and done.licence_status == "UNVERIFIED"


def test_the_first_unmet_minimum_without_a_spec_word_is_below_minimum():
    only_units = build_corpus([rec(f"E{i}", row="PB-S12", unit=f"T{i}") for i in range(10)])
    assert readiness(ROWS["PB-S12"], only_units.rows[0], LICENCES, ["SRC-A"]).count_status == "BELOW_MINIMUM"


def test_per_stratum_minimums_list_the_strata_below():
    corpus = build_corpus([rec(f"E{i}", row="PB-S10-C1", unit=f"U{i}", maturity="s1" if i < 120 else "s2") for i in range(130)])
    r = readiness(ROWS["PB-S10-C1"], corpus.rows[0], LICENCES, ["SRC-A"])
    assert r.count_status == "STRATA_BELOW_MINIMUM" and "s2" in r.notes[0] and "s1" not in r.notes[0]
    ok = build_corpus([rec(f"E{i}", row="PB-S10-C1", unit=f"U{i}", maturity="s1") for i in range(100)])
    assert readiness(ROWS["PB-S10-C1"], ok.rows[0], LICENCES, ["SRC-A"]).count_status == "MEETS_MINIMUM"


def test_s13_is_leakage_unknown_unless_the_inventory_is_known():
    units = build_corpus([rec(f"E{i}", row="PB-S13", unit=f"U{i}") for i in range(100)])
    for known in (None, False):
        assert readiness(ROWS["PB-S13"], units.rows[0], LICENCES, ["SRC-A"], known).count_status == "leakage_unknown"
    assert readiness(ROWS["PB-S13"], units.rows[0], LICENCES, ["SRC-A"], True).count_status == "MEETS_MINIMUM"
    few = build_corpus([rec(f"E{i}", row="PB-S13", unit=f"U{i}") for i in range(99)])
    assert readiness(ROWS["PB-S13"], few.rows[0], LICENCES, ["SRC-A"], True).count_status == "not_calibrated"


def test_licence_statuses_never_reach_verified():
    block = build_corpus([rec("E1")]).rows[0]
    assert readiness(ROWS["PB-S11"], block, LICENCES, ["SRC-U"]).licence_status == "UNRESOLVED_CLASS"
    assert readiness(ROWS["PB-S11"], block, LICENCES, ["SRC-MISSING"]).licence_status == "LICENCE_ROW_MISSING"
    assert readiness(ROWS["PB-S11"], block, LICENCES, []).licence_status == "NO_LABEL_SOURCE"
    with pytest.raises(ValueError):
        LabelSource(source_id="X", name="x", licence_class="OPEN_CC0", status="VERIFIED")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        LabelSource(source_id="X", name="x", licence_class="free")


def test_the_table_has_one_entry_per_row_in_row_order():
    table = readiness_table(build_corpus([rec("E1")]), LICENCES, {"PB-S11": ["SRC-A"]})
    assert [t.row_id for t in table] == [r.row_id for r in PHASE_B_ROWS] and table[3].count_status == "guarantee: none"


@pytest.mark.parametrize("row_id", ["PB-S09", "PB-S10-C1", "PB-S10-C2"])
def test_a_per_stratum_minimum_with_no_stratum_recorded_is_not_met(row_id):
    # VER20-59-3: 120 events of 60 units with no stratum at all pooled into one "UNSET" stratum and read as MEETS_MINIMUM.
    records = [rec(f"E{i:03d}", row=row_id, unit=f"U{i % 60:02d}") for i in range(120)]
    corpus = build_corpus(records)
    result = readiness(ROWS[row_id], corpus.rows[0], LICENCES, ["SRC-A"])
    assert result.count_status == "STRATA_UNSET" and result.claims_allowed is False
    staged = [rec(f"F{i:03d}", row=row_id, unit=f"U{i % 60:02d}", maturity="m1") for i in range(120)]
    assert readiness(ROWS[row_id], build_corpus(staged).rows[0], LICENCES, ["SRC-A"]).count_status == "MEETS_MINIMUM"


def test_a_per_stratum_row_with_no_labelled_event_is_not_met():
    unobserved = [rec(f"E{i:03d}", row="PB-S10-C1", observed=None, evidence=None) for i in range(5)]
    result = readiness(ROWS["PB-S10-C1"], build_corpus(unobserved).rows[0], LICENCES, ["SRC-A"])
    assert result.count_status == "STRATA_UNSET"
