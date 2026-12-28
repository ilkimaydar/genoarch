"""Refusals: a forged, foreign or unrecorded S09 object, and an output that fails the lint (S18 sections 5 and 8; backlog S18-03 and S18-10)."""

from __future__ import annotations

import copy
import json

from genoarch_feasibility import PrecedentFixture, RegulatoryTable, ReplayPrecedentSource, digest_of_raw, dump, parse_request, run
from genoarch_feasibility.vocab import TEXTS

from . import builders as B
from .helpers import example_target, one_target_request, run_target

AUDIT_KEYS = {"action", "stage", "rule_id", "target_id"}


def refused(bundle, change, target_id="T1"):
    raw = example_target(bundle, target_id)
    change(raw, bundle["request"])
    request = parse_request(bundle["request"] | {"targets": [raw]})
    spy = ReplayPrecedentSource({target_id: PrecedentFixture.model_validate(bundle["precedent_fixtures"][target_id])})
    result = run(request, precedent_source=spy, regulatory_table=RegulatoryTable.model_validate(bundle["regulatory_table"]))
    return result, spy


def check_denied(result, spy, target_id="T1", rule="s09_unbound"):
    note = dump(result.notes[0])
    assert note["screen_state"] == "REFUSED" and note["status"] == "ABSTAINED" and note["refusal"]["code"] == "S18-REFUSE-ADMISSION"
    assert note["refusal"]["rule_id"] == rule and note["refusal"]["text"] == TEXTS["refuse_admission"]
    assert note["gene_symbol"] is None and note["disease_id"] is None and "rows" not in note and note["outbound_queries"] == []
    assert [event.model_dump() for event in result.audit_events] == [{"action": "scope_guard.deny", "stage": "S18", "rule_id": rule, "target_id": target_id}]
    assert set(result.audit_events[0].model_dump()) == AUDIT_KEYS and spy.calls == []


def test_an_s09_object_changed_after_the_run_recorded_it_is_refused():
    bundle = B.make_example()
    result, spy = refused(bundle, lambda raw, request: raw["s09"]["modalities"]["supported"].append("total_reduction"))
    check_denied(result, spy)


def test_an_s09_object_from_another_run_is_refused_even_with_a_matching_digest():
    bundle = B.make_example()

    def change(raw, request):
        raw["s09"]["run_id"] = "RUN-OTHER-002"
        raw["s09"]["sha256"] = digest_of_raw(raw["s09"])
        request["run_record"]["s09_sha256"][raw["target_id"]] = raw["s09"]["sha256"]

    check_denied(*refused(bundle, change))


def test_an_s09_object_the_run_never_recorded_is_refused():
    bundle = B.make_example()
    check_denied(*refused(bundle, lambda raw, request: request["run_record"]["s09_sha256"].pop(raw["target_id"])))


def test_a_carried_digest_that_differs_from_the_recorded_one_is_refused():
    bundle = B.make_example()
    check_denied(*refused(bundle, lambda raw, request: raw["s09"].update(sha256="0" * 64)))


def test_a_malformed_s09_object_with_a_matching_digest_is_refused_as_malformed():
    bundle = B.make_example()

    def change(raw, request):
        raw["s09"]["modalities"]["blocked"].remove("total_reduction")
        raw["s09"]["sha256"] = digest_of_raw(raw["s09"])
        request["run_record"]["s09_sha256"][raw["target_id"]] = raw["s09"]["sha256"]

    check_denied(*refused(bundle, change), rule="s09_malformed")


def test_one_refusal_does_not_stop_the_other_targets(bundle):
    raw = bundle["request"]
    raw["targets"][0]["s09"]["modalities"]["supported"].append("total_reduction")
    source = ReplayPrecedentSource({key: PrecedentFixture.model_validate(value) for key, value in bundle["precedent_fixtures"].items()})
    result = run(parse_request(raw), precedent_source=source, regulatory_table=RegulatoryTable.model_validate(bundle["regulatory_table"]))
    assert [note.screen_state for note in result.notes][:2] == ["REFUSED", "NOTE_ISSUED"]
    assert [event.target_id for event in result.audit_events] == ["T1", "T7"], "T7 is the example's own forged object"
    assert "T1" not in {call[0] for call in source.calls}


def test_an_output_that_fails_the_lint_is_refused_as_forbidden_and_the_wording_is_never_echoed(bundle):
    canary = "We " + "recommend" + " the first option for this unique-canary-4471"
    raw = example_target(bundle, "T1")
    raw["s21"]["therapy_triage"]["status"] = canary
    raw["s09"]["sha256"] = digest_of_raw(raw["s09"])
    note, result, _ = run_target(bundle, raw, bundle["precedent_fixtures"]["T1"])
    assert note["screen_state"] == "REFUSED" and note["refusal"]["code"] == "S18-REFUSE-FORBIDDEN" and note["refusal"]["text"] == TEXTS["refuse_forbidden"]
    assert note["refusal"]["rule_id"] == "SG1-DIRECTIVE" and "rows" not in note and "therapy_on_record" not in note
    assert [event.model_dump() for event in result.audit_events] == [{"action": "lint.refuse", "stage": "S18", "rule_id": "SG1-DIRECTIVE", "target_id": "T1"}]
    text = json.dumps(note) + json.dumps([event.model_dump() for event in result.audit_events])
    assert "canary" not in text and "recommend" not in text.replace(TEXTS["refuse_forbidden"], "")


def test_the_same_s21_content_without_the_wording_is_not_refused(bundle):
    raw = example_target(bundle, "T1")
    note, result, _ = run_target(bundle, raw, bundle["precedent_fixtures"]["T1"])
    assert note["screen_state"] == "NOTE_ISSUED" and result.audit_events == []


def test_a_request_with_an_unknown_field_a_wrong_purpose_or_a_sequence_is_rejected_before_any_note(bundle):
    from genoarch_feasibility import RequestRejected

    for change in (lambda r: r.update(surprise=1), lambda r: r.update(purpose="clinical"), lambda r: r["targets"][0]["gene"].update(symbol="ACGTACGTACGTAC")):
        raw = copy.deepcopy(bundle["request"])
        change(raw)
        try:
            parse_request(raw)
        except RequestRejected as error:
            assert "ACGTACGTACGTAC" not in str(error) and "clinical" not in str(error)
        else:
            raise AssertionError("not rejected")
    assert one_target_request is not None
