"""S09, S11, S14 and S18 into S15 (IFC03 rows 55 to 82): pins, rows, envelopes."""

from __future__ import annotations

import re
from datetime import date

import pytest
from genoarch_feasibility.models import Note
from genoarch_handoff_target import HandoffRefused
from genoarch_handoff_target.to_s15 import (
    PinTable,
    envelope_from_s09,
    envelope_from_s11,
    envelope_from_s14,
    s15_retrieval_rows,
    s15_safety_rows,
    s15_sub_block_from_s18,
    s15_target,
    skipped_envelope,
)
from genoarch_safety.models import S14Output

from .helpers import s09_outputs, s11_output, s14_outputs, sibling_example

DAY = date(2026, 12, 25)


def table() -> PinTable:
    pins = PinTable()
    for out in (s09_outputs()[0], s11_output(), s14_outputs()[0]):
        pins.add_all(out["resources"])
    return pins


def test_pins_are_numbered_once_and_carry_the_flags_a_reader_needs():
    pins = table()
    listed = pins.pins()
    assert [p.pin_id for p in listed] == list(range(1, len(listed) + 1))
    assert all(re.fullmatch(r"sha256:[0-9a-f]{64}", p.digest) for p in listed)
    assert not any(p.verified or p.licence_verified for p in listed)
    again = PinTable()
    first = again.add(s09_outputs()[0]["resources"][0])
    assert again.add(s09_outputs()[0]["resources"][0]) == first


def test_a_month_only_release_has_no_day_and_is_not_invented():
    pins = PinTable()
    pins.add({"name": "Open Targets Platform", "version": "26.09", "released": "2026-09", "retrieved_utc": "2026-12-23T10:00:00Z", "licence_class": "A"})
    pin = pins.pins()[0]
    assert pin.published_at is None and pin.date_quality == "unknown"


def test_a_stage_pin_text_resolves_to_one_pin_or_is_refused():
    pins = table()
    flag_pin = s14_outputs()[0]["flags"][0]["pin"]
    assert pins.id_for_label(flag_pin) >= 1
    with pytest.raises(HandoffRefused) as caught:
        pins.id_for_label("Not a known resource 0.0")
    assert caught.value.refusal.code == "HO_BAD_SHAPE"


def test_a_resource_row_without_a_retrieval_time_is_refused():
    with pytest.raises(HandoffRefused):
        PinTable().add({"name": "X", "version": "1", "licence_class": "A"})


def test_target_row_round_trip_uses_the_s15_words():
    pins = PinTable()
    pins.add_all(s09_outputs()[0]["resources"])
    row = s15_target(s09_outputs()[0], pins)
    assert row.mechanism_tier == "tier_2" and row.direction == "increase" and row.decision == "proceed_with_flags"
    assert "potentiate_correct_readthrough" in row.modalities_supported
    stopped = s15_target(s09_outputs()[2], pins)
    assert stopped.decision == "abstain" and stopped.mechanism_tier is None


def test_retrieval_rows_keep_the_strictest_class_and_never_an_empty_limit_list():
    out = s11_output()
    rows = s15_retrieval_rows(out, table(), symbol="GENE_X", s09_direction="decrease")
    assert rows and all(row.limitations for row in rows)
    assert rows[0].licence_class == "C" and rows[0].taint == "CC-BY-SA-3.0"
    assert rows[0].entity_id == out["compounds"][0]["compound"]["parent_chembl"]


def test_a_compound_with_only_class_d_evidence_is_refused():
    out = s11_output()
    for item in out["compounds"][0]["evidence"]:
        item["licence_class"] = "D"
    with pytest.raises(HandoffRefused) as caught:
        s15_retrieval_rows(out, table(), symbol="GENE_X", s09_direction="decrease")
    assert caught.value.refusal.code == "HO_CLASS_D_ROW"


def test_safety_rows_round_trip_from_the_real_s14_output():
    output = S14Output.model_validate(s14_outputs()[0])
    rows, notes = s15_safety_rows(output, table())
    assert len(rows) == len(output.flags)
    assert {row.applies_to for row in rows} <= {"increase", "decrease", "both", "direction_unknown", "unspecified"}
    assert isinstance(notes, dict)


def test_a_refused_s18_note_reads_as_abstained_at_the_s15_boundary():
    golden = sibling_example("genoarch_feasibility/examples/s18_example.golden.json")
    if golden is None:
        pytest.skip("the S18 example folder is not beside this package")
    seen = {}
    for raw in golden["notes"]:
        block = s15_sub_block_from_s18(Note.model_validate(raw))
        seen[raw["screen_state"]] = (raw["status"], block.status)
    assert seen["REFUSED"] == ("ABSTAINED", "ABSTAINED")
    assert seen["NOTE_ISSUED"][1] == "SUCCEEDED" and seen["SKIPPED"][1] == "SKIPPED"
    assert all(status == block for status, block in seen.values())


def test_envelopes_for_the_stages_with_packages():
    pins = table()
    s09 = envelope_from_s09(s09_outputs(), pins, version="0.1.0", case_date=DAY)
    s11 = envelope_from_s11([s11_output()], pins, version="0.1.0", case_date=DAY)
    s14 = envelope_from_s14([S14Output.model_validate(o) for o in s14_outputs()], pins, version="0.1.0", case_date=DAY)
    assert (s09.stage, s11.stage, s14.stage) == ("S09", "S11", "S14")
    assert s14.status == "SUCCEEDED" and s09.research_use_only and s09.output_hash is None
    assert s09.knowledge_asof == DAY


def test_a_skipped_stage_says_why_without_a_result():
    envelope = skipped_envelope("S11", "HO_UPSTREAM_ABSTAINED", "S09 gave no direction of effect", version="0.1.0", case_date=DAY)
    assert envelope.status == "SKIPPED" and envelope.abstentions and envelope.abstentions[0]["code"] == "HO_UPSTREAM_ABSTAINED"
