"""The abstention and status converter for the five shapes (V01 F15) and the cascade check (SF4 section 5)."""

import pytest
from genoarch_interop import abstention as ab
from genoarch_schema import AbstentionReason, StageStatus
from genoarch_schema.runs import Denial

A10_OBJ = {
    "reason": "below_threshold",
    "detail": "the score is under the calibrated threshold",
    "statistic": {"score": 0.42, "n": 12},
    "next_action": "add_evidence",
}
S04_OBJ = {"code": "NO_EVIDENCE", "message": "no usable evidence for this variant", "resolves_with": [{"action": "supply_annotations", "quantity": 3}]}
S13_OBJ = {
    "code": "TARGET_UNCOVERED",
    "reason": "input_out_of_domain",
    "message": "the target is outside the screen",
    "resolves_with": [{"action": "choose_target"}],
}
S11_OBJ = {
    "reason": "no_evidence_found",
    "detail_code": "no_structure",
    "message": "no structure for the target",
    "resolves_with": [{"action": "add_structure"}],
}
S01_OBJ = {"code": "NOT_ENOUGH_TERMS", "message": "too few phenotype terms"}


def test_the_five_shapes_and_the_stage_that_never_abstains():
    assert set(ab.SHAPES) == {"a10", "code_message_resolves", "code_reason_message_resolves", "reason_detail_code", "code_message"}
    assert set(ab.NO_ABSTENTION_STAGES) == {"S14"}
    assert ab.FINDING.endswith("(and V01_plan_consistency.md)") and "F15" in ab.FINDING


def test_every_shape_names_its_fields_stages_and_source_files():
    for key, shape in ab.SHAPES.items():
        assert shape.key == key and shape.fields and shape.stages and shape.sources
        assert all(".md" in s for s in shape.sources)
    assert ab.SHAPES["a10"].sources[0].startswith("A10_platform_architecture.md")
    assert ab.SHAPES["code_message"].stages == ("S01",)


def test_stage_to_shape_covers_s01_to_s13_and_not_s14():
    assert {f"S{n:02d}" for n in range(1, 14)} == set(ab.STAGE_SHAPE)
    assert ab.STAGE_SHAPE["S04"] == "code_message_resolves" and ab.STAGE_SHAPE["S13"] == "code_reason_message_resolves"
    assert ab.STAGE_SHAPE["S11"] == "reason_detail_code" and ab.STAGE_SHAPE["S10"] == "reason_detail_code" and ab.STAGE_SHAPE["S05"] == "a10"


@pytest.mark.parametrize(
    ("obj", "shape"),
    [
        (A10_OBJ, "a10"),
        (S04_OBJ, "code_message_resolves"),
        (S13_OBJ, "code_reason_message_resolves"),
        (S11_OBJ, "reason_detail_code"),
        (S01_OBJ, "code_message"),
    ],
)
def test_detect_shape(obj, shape):
    assert ab.detect_shape(obj) == shape


def test_detect_shape_s10_gate_block_and_unknown_inputs():
    gate = {
        "answered": False,
        "stopped_at": "S10",
        "reason": "no_evidence_found",
        "detail_code": "no_structure",
        "message": "x",
        "next_evidence": ["add_structure"],
    }
    assert ab.detect_shape(gate) == "reason_detail_code"
    with pytest.raises(ab.ConversionError) as info:
        ab.detect_shape({"status": "SUCCEEDED", "value": 3})
    assert info.value.code == "SHAPE_UNKNOWN"
    with pytest.raises(ab.ConversionError) as info:
        ab.detect_shape(["not", "a", "mapping"])
    assert info.value.code == "NOT_AN_ABSTENTION"


def test_a10_shape_converts_with_statistic_and_next_action():
    out = ab.to_abstention(A10_OBJ, stage="S05")
    assert out.kind == "abstention" and out.shape == "a10"
    a = out.abstention
    assert a.reason is AbstentionReason.BELOW_THRESHOLD and a.statistic == {"score": 0.42, "n": 12.0}
    assert [x.action for x in a.resolves_with] == ["add_evidence"]


def test_code_message_resolves_shape_maps_through_the_stated_table():
    a = ab.to_abstention(S04_OBJ, stage="S04").abstention
    assert a.reason is AbstentionReason.NO_EVIDENCE_FOUND and a.code == "NO_EVIDENCE"
    assert [(x.action, x.quantity) for x in a.resolves_with] == [("supply_annotations", 3)]


def test_code_reason_message_resolves_shape_checks_the_stated_reason():
    a = ab.to_abstention(S13_OBJ, stage="S13").abstention
    assert a.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN and a.code == "TARGET_UNCOVERED"
    with pytest.raises(ab.ConversionError) as info:
        ab.to_abstention({**S13_OBJ, "reason": "below_threshold"}, stage="S13")
    assert info.value.code == "REASON_CONFLICT"


def test_reason_detail_code_shape_and_s10_gate_block():
    assert ab.to_abstention(S11_OBJ, stage="S11").abstention.reason is AbstentionReason.NO_EVIDENCE_FOUND
    gate = {
        "answered": False,
        "stopped_at": "S10",
        "reason": "no_evidence_found",
        "detail_code": "no_structure",
        "message": "no structure",
        "next_evidence": ["add_structure"],
    }
    a = ab.to_abstention(gate, stage="S10").abstention
    assert a.code == "no_structure" and [x.action for x in a.resolves_with] == ["add_structure"]


def test_code_message_shape_has_no_reason_so_it_is_not_guessed():
    with pytest.raises(ab.ConversionError) as info:
        ab.to_abstention(S01_OBJ, stage="S01")
    assert info.value.code == "CODE_UNMAPPED"
    mapped = ab.to_abstention(S01_OBJ, stage="S01", code_reasons={"NOT_ENOUGH_TERMS": ("input_out_of_domain", "caller's own table")})
    assert mapped.abstention.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN


def test_inferred_mappings_are_used_only_when_allowed():
    obj = {"code": "CRITERIA_CONFLICT", "message": "the criteria disagree", "resolves_with": []}
    with pytest.raises(ab.ConversionError) as info:
        ab.to_abstention(obj, stage="S04")
    assert info.value.code == "CODE_UNMAPPED"
    assert ab.to_abstention(obj, stage="S04", allow_inferred=True).abstention.reason is AbstentionReason.EVIDENCE_CONFLICT


def test_unknown_codes_and_unknown_reasons_raise_never_default():
    with pytest.raises(ab.ConversionError) as info:
        ab.to_abstention({"code": "SOMETHING_NEW", "message": "x", "resolves_with": []}, stage="S04")
    assert info.value.code == "CODE_UNMAPPED"
    with pytest.raises(ab.ConversionError) as info:
        ab.to_abstention({"reason": "because", "detail": "x"})
    assert info.value.code == "REASON_UNKNOWN"


def test_a_stage_that_names_a_shape_the_fields_contradict_raises():
    with pytest.raises(ab.ConversionError) as info:
        ab.to_abstention(A10_OBJ, stage="S04")
    assert info.value.code == "SHAPE_UNKNOWN"
    with pytest.raises(ab.ConversionError):
        ab.to_abstention(A10_OBJ, shape="not_a_shape")
    with pytest.raises(ab.ConversionError) as info:
        ab.to_abstention(A10_OBJ, stage="S14")
    assert info.value.code == "NOT_AN_ABSTENTION"


def test_s04_may_leave_resolves_with_out():
    a = ab.to_abstention({"code": "NO_EVIDENCE", "message": "none"}, stage="S04")
    assert a.abstention.reason is AbstentionReason.NO_EVIDENCE_FOUND and a.abstention.resolves_with == []


def test_denial_reasons_give_a_denial_not_an_abstention():
    out = ab.to_abstention({"code": "LICENCE_BLOCKED", "reason": "licence_forbids", "message": "the licence forbids this", "resolves_with": []}, stage="S13")
    assert out.kind == "denial" and isinstance(out.denial, Denial) and out.abstention is None
    out = ab.to_abstention({"code": "CREDITS", "reason": "insufficient_credits", "message": "no credits left", "resolves_with": []}, stage="S13")
    assert out.denial is not None and out.denial.code == "insufficient_credits"


def test_bad_fields_are_dropped_and_noted_not_carried():
    obj = {**A10_OBJ, "statistic": {"Bad Key": 1}, "next_action": "Not A Token!", "extra_field": 1}
    out = ab.to_abstention(obj, stage="S05")
    assert out.abstention.statistic is None and out.abstention.resolves_with == []
    assert {"STATISTIC_DROPPED", "NEXT_ACTION_NOT_A_TOKEN", "UNKNOWN_FIELDS_IGNORED"} <= set(out.notes)


def test_a_message_that_looks_like_an_identifier_is_replaced_by_a_fixed_sentence():
    email = "someone" + chr(64) + "example.org"
    out = ab.to_abstention({"code": "NO_EVIDENCE", "message": f"contact {email} for help", "resolves_with": []}, stage="S04")
    assert email not in out.abstention.detail and "DETAIL_WITHHELD" in out.notes
    assert "detail withheld" in out.abstention.detail


def test_long_messages_are_truncated_to_the_schema_limit():
    out = ab.to_abstention({"code": "NO_EVIDENCE", "message": "x" * 500, "resolves_with": []}, stage="S04")
    assert len(out.abstention.detail) == 300 and "DETAIL_TRUNCATED" in out.notes


def test_no_conversion_ever_returns_a_result_like_object():
    for bad in ({"status": "SUCCEEDED"}, {"result": {"score": 1}}, {"verdict": "complete"}, {}, "SUCCEEDED", None, 5):
        with pytest.raises(ab.ConversionError):
            ab.to_abstention(bad)


@pytest.mark.parametrize("shape", ["a10", "code_message_resolves", "code_reason_message_resolves", "reason_detail_code"])
def test_round_trip_through_each_full_shape(shape):
    original = ab.to_abstention(A10_OBJ, stage="S05").abstention
    written = ab.from_abstention(original, shape)
    table = {original.code or original.reason.value.upper(): (original.reason.value, "test table")}
    again = ab.to_abstention(written, shape=shape, code_reasons=table, allow_inferred=True).abstention
    assert (again.reason, again.detail, [x.action for x in again.resolves_with]) == (
        original.reason,
        original.detail,
        [x.action for x in original.resolves_with],
    )


def test_the_code_message_shape_drops_what_it_has_no_slot_for():
    original = ab.to_abstention(S04_OBJ, stage="S04").abstention
    assert ab.from_abstention(original, "code_message") == {"code": "NO_EVIDENCE", "message": original.detail}


def test_from_abstention_accepts_only_imp01_objects_and_known_shapes():
    original = ab.to_abstention(S04_OBJ, stage="S04").abstention
    with pytest.raises(ab.ConversionError):
        ab.from_abstention({"reason": "x"}, "a10")
    with pytest.raises(ab.ConversionError):
        ab.from_abstention(original, "nope")
    denial = Denial(code="insufficient_credits", detail="none left")
    assert ab.from_abstention(denial, "code_reason_message_resolves")["reason"] == "insufficient_credits"


def test_imp01_dump_is_read_back_as_the_a10_shape():
    original = ab.to_abstention(A10_OBJ, stage="S05").abstention
    assert ab.detect_shape(original.model_dump(mode="json")) == "a10"


# ---- statuses ---------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "status", "completeness"),
    [
        ("SUCCEEDED", StageStatus.SUCCEEDED, "complete"),
        ("abstained", StageStatus.ABSTAINED, None),
        ("SKIPPED", StageStatus.SKIPPED, None),
        ("FAILED", StageStatus.FAILED, None),
        ("blocked", StageStatus.BLOCKED, None),
        ("DENIED", StageStatus.DENIED, None),
        ("cancelled", StageStatus.CANCELLED, None),
        ("complete", StageStatus.SUCCEEDED, "complete"),
        ("partial", StageStatus.SUCCEEDED, "partial"),
        ("ANSWERED", StageStatus.SUCCEEDED, "complete"),
        ("COMPLETED", StageStatus.SUCCEEDED, "complete"),
        ("proceed", StageStatus.SUCCEEDED, "complete"),
        ("pass", StageStatus.SUCCEEDED, "complete"),
        ("abstain", StageStatus.ABSTAINED, None),
        ("ranked", StageStatus.SUCCEEDED, "complete"),
    ],
)
def test_status_words_of_the_specs(word, status, completeness):
    mapped = ab.normalise_status(word)
    assert (mapped.status, mapped.completeness, mapped.inferred) == (status, completeness, False)


@pytest.mark.parametrize(
    ("word", "status", "completeness"),
    [
        ("proceed_with_flags", StageStatus.SUCCEEDED, "partial"),
        ("ranked_with_flags", StageStatus.SUCCEEDED, "partial"),
        ("no_modality_fit", StageStatus.SKIPPED, None),
        ("not_applicable", StageStatus.SKIPPED, None),
    ],
)
def test_inferred_status_words_pick_the_less_positive_reading(word, status, completeness):
    mapped = ab.normalise_status(word)
    assert (mapped.status, mapped.completeness, mapped.inferred) == (status, completeness, True)


@pytest.mark.parametrize("word", ["pending", "READY", "Running", "cancelling"])
def test_non_terminal_words_are_refused(word):
    with pytest.raises(ab.ConversionError) as info:
        ab.normalise_status(word)
    assert info.value.code == "NOT_TERMINAL"


@pytest.mark.parametrize("word", ["great", "", None, 5, "SUCCEEDED "])
def test_unknown_words_are_refused(word):
    with pytest.raises(ab.ConversionError) as info:
        ab.normalise_status(word)
    assert info.value.code == "STATUS_UNMAPPED"


def test_positivity_orders_outcomes_and_a_status_never_gains_positivity():
    complete, partial = ab.positivity("SUCCEEDED", "complete"), ab.positivity("SUCCEEDED", "partial")
    ranks = [ab.positivity(s) for s in ("ABSTAINED", "SKIPPED", "BLOCKED", "DENIED", "CANCELLED", "FAILED")]
    assert complete > partial > ranks[0] > ranks[1] >= ranks[2] == ranks[3] == ranks[4] > ranks[5]
    with pytest.raises(ab.ConversionError):
        ab.positivity("RUNNING")


# ---- stage entries and the cascade -------------------------------------------------------------------------------------------

STAGES = [
    {
        "stage": "phenotype_rank",
        "status": "SUCCEEDED",
        "output_hash": "a" * 64,
        "ledger": {"guarantee": "stratum", "stratum": "s1", "n_cal": 200, "alpha_spent": 0.05, "calibration_asof": "2026-11-01"},
    },
    {"stage": "variant_prioritise", "status": "partial", "output_hash": "b" * 64, "unit_of_analysis": "variant"},
    {"stage": "pathogenicity", "status": "abstained", "abstention": S04_OBJ},
    {"stage": "reconcile", "status": "skipped", "abstention": A10_OBJ},
    {"stage": "routing", "status": "denied", "denial": {"code": "licence_forbids", "detail": "not licensed"}},
    {"stage": "report", "status": "blocked"},
]


def test_export_entries_absent_payload_for_every_non_answer():
    out = ab.export_stage_entries(STAGES)
    by = {e["stage"]: e for e in out.entries}
    assert (
        by["phenotype_rank"]["status"] == "SUCCEEDED" and by["phenotype_rank"]["result_ref"] == "a" * 64 and by["phenotype_rank"]["completeness"] == "complete"
    )
    assert by["variant_prioritise"]["completeness"] == "partial" and by["variant_prioritise"]["unit_of_analysis"] == "variant"
    for name in ("pathogenicity", "reconcile", "routing", "report"):
        assert "result_ref" not in by[name] and "completeness" not in by[name]
    assert by["pathogenicity"]["abstention"]["code"] == "NO_EVIDENCE" and by["routing"]["denial"]["code"] == "licence_forbids"
    assert ab.check_cascade(STAGES, out.entries) == []


def test_the_s15_ledger_travels_intact():
    out = ab.export_stage_entries(STAGES)
    assert out.entries[0]["ledger"] == STAGES[0]["ledger"] and set(out.entries[0]["ledger"]) == {
        "guarantee",
        "stratum",
        "n_cal",
        "alpha_spent",
        "calibration_asof",
    }


def test_an_item_level_abstention_downgrades_a_complete_answer_to_partial():
    out = ab.export_stage_entries([{"stage": "rank", "status": "SUCCEEDED", "item_abstentions": [{"code": "NO_EVIDENCE"}]}])
    assert out.entries[0]["completeness"] == "partial"
    assert ab.check_cascade([{"stage": "rank", "status": "SUCCEEDED", "item_abstentions": [{"code": "NO_EVIDENCE"}]}], out.entries) == []


def test_an_abstained_stage_needs_its_abstention_and_a_denied_stage_its_denial():
    with pytest.raises(ab.ConversionError) as info:
        ab.export_stage_entries([{"stage": "x_stage", "status": "ABSTAINED"}])
    assert info.value.code == "ABSTENTION_MISSING"
    with pytest.raises(ab.ConversionError) as info:
        ab.export_stage_entries([{"stage": "x_stage", "status": "DENIED"}])
    assert info.value.code == "ABSTENTION_MISSING"


def test_a_stage_that_has_not_finished_cannot_be_exported():
    with pytest.raises(ab.ConversionError) as info:
        ab.export_stage_entries([{"stage": "x_stage", "status": "RUNNING"}])
    assert info.value.code == "NOT_TERMINAL"


def test_inferred_status_words_need_the_flag_in_an_export():
    stage = [{"stage": "x_stage", "status": "proceed_with_flags"}]
    with pytest.raises(ab.ConversionError):
        ab.export_stage_entries(stage)
    assert ab.export_stage_entries(stage, allow_inferred=True).entries[0]["completeness"] == "partial"


def test_invalid_stage_names_and_ledgers_are_refused():
    for stage in ({"stage": "Bad Name", "status": "SUCCEEDED"}, {"stage": None, "status": "SUCCEEDED"}):
        with pytest.raises(ab.ConversionError) as info:
            ab.export_stage_entries([stage])
        assert info.value.code == "STAGE_INVALID"
    for ledger in ({"guarantee": "certain"}, {"n_cal": -1}, {"alpha_spent": 2}, {"calibration_asof": "yesterday"}, {"stratum": "has space"}, "text"):
        with pytest.raises(ab.ConversionError) as info:
            ab.export_stage_entries([{"stage": "x_stage", "status": "SUCCEEDED", "ledger": ledger}])
        assert info.value.code == "LEDGER_INVALID"


def test_unknown_ledger_fields_are_dropped_and_listed_in_the_loss_manifest():
    out = ab.export_stage_entries([{"stage": "x_stage", "status": "SUCCEEDED", "ledger": {"guarantee": "none", "secret_extra": 1}}])
    assert out.entries[0]["ledger"] == {"guarantee": "none"}
    assert out.loss_manifest == [{"field": "ledger.secret_extra", "reason": "not_carried"}]


def test_check_cascade_names_each_kind_of_violation():
    base = ab.export_stage_entries(STAGES).entries

    def tamper(stage, **changes):
        entries = [dict(e) for e in base]
        for e in entries:
            if e["stage"] == stage:
                e.update(changes)
        return ab.check_cascade(STAGES, entries)

    assert tamper("pathogenicity", status="SUCCEEDED", completeness="complete") == ["CASCADE_STATUS_UP pathogenicity"]
    assert "CASCADE_PAYLOAD_FROM_NON_ANSWER report" in tamper("report", result_ref="c" * 64)
    assert "CASCADE_COMPLETENESS_UP variant_prioritise" in tamper("variant_prioritise", completeness="complete")
    assert "CASCADE_LEDGER_CHANGED phenotype_rank" in tamper("phenotype_rank", ledger={"guarantee": "none"})
    assert tamper("reconcile", status="ABSTAINED") == ["CASCADE_STATUS_UP reconcile"]  # skipped is below abstained, so abstained is a step up
    assert tamper("pathogenicity", status="SKIPPED") == []  # a step down is allowed
    assert ab.check_cascade(STAGES, base[:-1]) == ["CASCADE_ENTRY_MISSING report"]
    assert ab.check_cascade(STAGES, base + [{"stage": "extra_stage", "status": "SUCCEEDED"}]) == ["CASCADE_ENTRY_ADDED extra_stage"]


def test_dropping_an_abstention_from_an_abstained_stage_is_flagged():
    entries = [dict(e) for e in ab.export_stage_entries(STAGES).entries]
    for e in entries:
        if e["stage"] == "pathogenicity":
            e.pop("abstention")
    assert ab.check_cascade(STAGES, entries) == ["CASCADE_ABSTENTION_DROPPED pathogenicity"]


def test_a_skipped_stage_exported_as_succeeded_is_flagged():
    entries = [dict(e) for e in ab.export_stage_entries(STAGES).entries]
    for e in entries:
        if e["stage"] == "reconcile":
            e.update(status="SUCCEEDED", completeness="complete")
    assert "CASCADE_STATUS_UP reconcile" in ab.check_cascade(STAGES, entries)


def test_entries_hash_is_stable_and_order_sensitive():
    entries = ab.export_stage_entries(STAGES).entries
    assert ab.entries_hash(entries) == ab.entries_hash([dict(e) for e in entries]) and len(ab.entries_hash(entries)) == 64
    assert ab.entries_hash(entries) != ab.entries_hash(list(reversed(entries)))


def test_every_stated_code_reason_names_the_file_that_states_it():
    for code, (reason, source) in ab.CODE_REASONS.items():
        assert source.startswith(("S04", "S05", "S13")) and ".md:" in source, code
        assert reason in {r.value for r in AbstentionReason} | {"licence_forbids", "insufficient_credits"}
    for code, (reason, why) in ab.INFERRED_CODE_REASONS.items():
        assert reason in {r.value for r in AbstentionReason} | {"licence_forbids"} and why
