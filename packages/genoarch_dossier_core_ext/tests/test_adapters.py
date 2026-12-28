"""S15 task 2: stage adapters. They are checked against the golden outputs of the stage packages (skipped when a file is not in the checkout)."""

from __future__ import annotations

import copy
from datetime import date, datetime, timezone

import pytest
from genoarch_dossier_core_ext import adapters as A
from genoarch_dossier_core_ext.assumptions import Assumptions
from genoarch_translation.ledger import adapt, check_ledger

from ._support import ASOF, case, sibling_json

CASE = case()
SOURCES = CASE["stage_sources"]


def _records():
    records = {stage: sibling_json(path) for stage, path in sorted(SOURCES.items())}
    records.update(copy.deepcopy(CASE["stage_records"]))
    return records


@pytest.mark.parametrize("stage", sorted(SOURCES))
def test_a_real_golden_output_adapts_with_no_pointer_left_uncovered(stage):
    record = sibling_json(SOURCES[stage])
    table, _ = A.build_pin_table({stage: A._pin_rows(record)})
    out = A.adapt_stage(stage, record, case_asof=ASOF, pin_table=table)
    assert out.envelope.stage == stage and out.envelope.research_use_only is True
    assert A.uncovered_pointers(out.envelope) == []
    assert out.envelope.output_hash is not None and out.envelope.output_hash.startswith("sha256:")


def test_without_the_adapter_a_real_output_would_end_in_a_ledger_refusal():
    record = sibling_json(SOURCES["S03"])
    raw = A.StageEnvelope(
        stage="S03",
        stage_version="x",
        status="SUCCEEDED",
        research_use_only=True,
        knowledge_asof=ASOF,
        abstentions=[],
        risk_ledger=A.RiskLedger(stage="S03", guarantee="none"),
        pins=[],
        prov_events=[],
        payload=copy.deepcopy(record),
    )
    assert A.uncovered_pointers(raw) != []


def test_s03_abstentions_are_lifted_verbatim_and_logged():
    record = sibling_json(SOURCES["S03"])
    table, _ = A.build_pin_table({"S03": A._pin_rows(record)})
    out = A.adapt_stage("S03", record, case_asof=ASOF, pin_table=table)
    listed = record["payload"]["abstentions"] if "payload" in record else record["abstentions"]
    assert out.envelope.abstentions == listed
    assert {m["reason"] for m in out.moves} >= {"stage_list_to_envelope_list"}
    assert all(set(m) == {"from", "to", "reason"} for m in out.moves)


def test_the_full_run_has_fourteen_envelopes_and_the_two_ledger_passes_agree():
    run = A.adapt_run(_records(), case_asof=ASOF)
    assert [e.stage for e in run.envelopes] == [f"S{i:02d}" for i in range(1, 15)]
    assert run.ledger_gap is None
    assert check_ledger(run.envelopes, adapt(run.envelopes)) is None
    assert {e.stage: e.status for e in run.envelopes}["S12"] == "SKIPPED"
    assert run.plan == {"S13": "run", "S14": "run", "S15": "run"}
    assert [p.pin_id for p in run.pins] == list(range(1, len(run.pins) + 1))


def test_a_missing_record_is_refused_except_for_the_two_stages_without_a_package():
    records = _records()
    del records["S09"]
    with pytest.raises(A.AdapterRefused) as caught:
        A.adapt_run(records, case_asof=ASOF)
    assert caught.value.code == "INPUT" and caught.value.stage == "S09"
    with pytest.raises(A.AdapterRefused):
        A.adapt_run({**_records(), "S99": {}}, case_asof=ASOF)


def test_the_stub_status_is_a_choice_and_the_stub_says_why():
    for status in ("SKIPPED", "ABSTAINED"):
        env = A.stub_envelope("S13", ASOF, "upstream_abstained", Assumptions(stub_status=status))
        assert env.status == status and env.abstentions[0]["code"] == "STUB_UPSTREAM_ABSTAINED"
    assert A.stub_envelope("S12", ASOF, "no_package").abstentions[0]["code"] == "STUB_STAGE_NOT_BUILT"


def test_the_skip_rule_never_hides_the_dossier_by_default():
    assert A.settle_plan("ABSTAINED") == {"S13": "skip", "S14": "run", "S15": "run"}
    assert A.settle_plan("ABSTAINED", Assumptions(s12_skip_rule="spec_s12_skips_s13_to_s15")) == {"S13": "skip", "S14": "skip", "S15": "skip"}
    assert A.settle_plan("SUCCEEDED") == {"S13": "run", "S14": "run", "S15": "run"}


def test_the_dossier_stage_cannot_be_skipped_by_the_default_plan_for_any_s12_status():
    for status in (None, "SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED"):
        assert A.settle_plan(status)["S15"] == "run"


@pytest.mark.parametrize(
    "word,expected", [("COMPLETED", "SUCCEEDED"), ("ANSWERED", "SUCCEEDED"), ("REFUSED", "ABSTAINED"), ("SUCCEEDED", "SUCCEEDED"), ("ABSTAINED", "ABSTAINED")]
)
def test_status_words_map_by_the_table(word, expected):
    assert A.derive_status("S14", {"status": word}, A.LAYOUTS["S14"]) == expected


def test_a_gate_that_did_not_answer_is_an_abstention():
    assert A.derive_status("S05", {"gate": {"answered": False}}, A.LAYOUTS["S05"]) == "ABSTAINED"
    assert A.derive_status("S05", {"gate": {"answered": True}}, A.LAYOUTS["S05"]) == "SUCCEEDED"
    assert A.derive_status("S10", {"output": {"gate": {"answered": False}}}, A.LAYOUTS["S10"]) == "ABSTAINED"


def test_asof_uses_the_stage_date_then_the_case_date_and_a_word_is_not_a_date():
    assert A.derive_asof("S02", {"as_of": "2026-01-02"}, ASOF)[0] == date(2026, 1, 2)
    day, notes = A.derive_asof("S14", {"outputs": [{"knowledge_asof": "partial"}]}, ASOF)
    assert day == ASOF and any("stage_gives_a_word_not_a_date" in n for n in notes)
    day, notes = A.derive_asof("S04", {}, ASOF)
    assert day == ASOF and notes == []


def test_an_unknown_guarantee_word_is_never_upgraded():
    ledger, notes = A.derive_risk_ledger("S07", {"risk_ledger": {"guarantee": "cell"}})
    assert ledger.guarantee == "none" and notes
    ledger, _ = A.derive_risk_ledger("S01", {"risk_ledger": {"guarantee": "stratum", "stratum": "s", "n_cal": 5, "alpha_spent": 0.1}})
    assert ledger.guarantee == "stratum" and ledger.n_cal == 5


def test_an_unstated_licence_class_fails_closed_to_d_with_a_note():
    record = {"resources": [{"name": "res", "version": "v1"}]}
    table, _ = A.build_pin_table({"S02": A._pin_rows(record)})
    (draft,) = table.values()
    assert draft.licence_class == "D" and draft.licence_stated is False
    out = A.adapt_stage("S02", record, case_asof=ASOF, pin_table=table)
    assert any("class_not_stated_handled_as_d" in n for n in out.notes)


def test_pins_are_numbered_from_one_in_resource_order_and_never_get_an_invented_digest():
    rows = {"S02": [{"name": "zeta", "version": "v1", "retrieved_at": "2026-12-01T00:00:00Z"}], "S03": [{"name": "alpha", "version": "v2"}]}
    table, _ = A.build_pin_table(rows)
    assert [(d.pin_id, d.resource) for d in table.values()] == [(1, "alpha"), (2, "zeta")]
    drafts = list(table.values())
    with pytest.raises(A.AdapterRefused) as caught:
        A.to_dossier_pins(drafts, {})
    assert caught.value.code == "PIN"
    with pytest.raises(A.AdapterRefused):
        A.to_dossier_pins([drafts[1]], {"zeta|v1": {"digest": "not-a-digest", "version_kind": "k"}})
    ok = A.to_dossier_pins([drafts[1]], {"zeta|v1": {"digest": "sha256:" + "a" * 64, "version_kind": "k", "verified": True}})
    assert ok[0].pin_id == 2 and ok[0].licence_verified is False and ok[0].verified is True
    assert datetime(2026, 12, 1, tzinfo=timezone.utc) == ok[0].retrieved_at
    with pytest.raises(A.AdapterRefused):
        A.to_dossier_pins([drafts[0]], {"alpha|v2": {"digest": "sha256:" + "a" * 64, "version_kind": "k"}})  # no retrieval time


def test_text_from_a_stage_never_reaches_a_note_or_a_refusal_message():
    canary = "give GENE_A 50 mg daily"
    record = {
        "gate": {"answered": False, "withheld_because": canary},
        "risk_ledger": {"guarantee": canary},
        "as_of": canary,
        "resources": [{"name": canary, "version": "v"}],
    }
    table, pin_notes = A.build_pin_table({"S05": A._pin_rows(record)})
    out = A.adapt_stage("S05", record, case_asof=ASOF, pin_table=table)
    texts = list(out.notes) + [n for _, n in pin_notes] + [str(m) for m in out.moves]
    assert not any("mg" in t or canary in t for t in texts)
    with pytest.raises(A.AdapterRefused) as caught:
        A.adapt_stage("S05", canary, case_asof=ASOF, pin_table=table)
    assert canary not in str(caught.value)
    with pytest.raises(A.AdapterRefused) as caught2:
        A.adapt_run({canary: {}}, case_asof=ASOF)
    assert canary not in str(caught2.value)
    with pytest.raises(A.AdapterRefused) as caught3:  # a status word that is free text is refused with a closed reason (VER23 IMP71)
        A.adapt_stage("S05", {**record, "status": canary}, case_asof=ASOF, pin_table=table)
    assert canary not in str(caught3.value) and caught3.value.reason == "status_word_not_in_the_table"


@pytest.mark.parametrize("record", [{}, {"status": "TIMEOUT"}, {"status": "weird"}, {"status": ""}, {"status": "succeeded"}])
def test_an_empty_record_or_an_unknown_status_word_is_never_a_success(record):
    # VER23 IMP71: before this fix each of these records became SUCCEEDED with no abstention and no note.
    with pytest.raises(A.AdapterRefused) as caught:
        A.derive_status("S05", record, A.LAYOUTS["S05"])
    assert caught.value.code == "INPUT" and caught.value.stage == "S05"
    table, _notes = A.build_pin_table({})
    with pytest.raises(A.AdapterRefused):
        A.adapt_stage("S05", record, case_asof=ASOF, pin_table=table)


def test_a_known_status_word_and_a_record_with_a_gate_are_still_read_as_before():
    assert A.derive_status("S05", {"status": "FAILED"}, A.LAYOUTS["S05"]) == "FAILED"
    assert A.derive_status("S05", {"result": 1}, A.LAYOUTS["S05"]) == "SUCCEEDED"


def test_the_s09_s11_s14_projections_follow_the_sketches():
    s09 = sibling_json(SOURCES["S09"])
    outs = s09["outputs"] if isinstance(s09, dict) and "outputs" in s09 else (s09 if isinstance(s09, list) else [s09])
    row = A.s09_target_row(outs[0])
    assert set(row) >= {"gene", "disease_id", "decision", "direction", "mechanism_set", "mechanism_tier", "modalities_supported", "assumed"}
    assert row["mechanism_tier"] in (None, "tier_1", "tier_2", "tier_3")
    s11 = sibling_json(SOURCES["S11"])
    compounds = s11["outputs"] if isinstance(s11, dict) and "outputs" in s11 else (s11 if isinstance(s11, list) else [s11])
    limits = A.s11_retrieval_limits(compounds[0])
    assert limits["limitations"] and limits["evidence_level"] in ("measured_activity", "annotation_only")
    assert all(e.get("licence_class") != "D" for e in limits["evidence"])
    subject = A.s11_compound_subject(compounds[0], [])
    assert subject["kind"] == "compound"
    flag = A.s14_flag_row({"id": "f1", "kind": "k", "persist": True, "source": {"name": "n"}, "organ": {"name": "o"}, "pin": "p"}, {"p": 7})
    assert flag == {"flag_id": "f1", "flag": "k", "persisted": True, "source": "n", "organ": "o", "pin_id": 7}
