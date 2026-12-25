"""The E2 door of SB2 section 3 and the replay store."""

import json
from pathlib import Path

import genoarch_gov
import pytest
from genoarch_annotate_ext.egress import Egress, EgressRefused, GateDecision, ReplayStore, gate_from_gov, request_digest, strings_only
from genoarch_annotate_ext.events import Emitter
from genoarch_annotate_ext.replay import StaticWorker

from ._helpers import NOW


def gate_allowing(*names):
    return lambda level, dest: GateDecision(level == "E2" and dest in names, "" if dest in names else "NOT_LISTED")


def door(*names, worker=None):
    worker = worker or StaticWorker("w", "0", {"SYNT_000003.1:c.5G>A": "91-34-C-T"})
    return Egress(gate_allowing(*names), {name: worker for name in names}), worker


def test_a_listed_destination_receives_variant_strings_and_nothing_else():
    egress, worker = door("w1")
    assert egress.send({"variants": ["SYNT_000003.1:c.5G>A"]}, "w1") == {"key": "91-34-C-T"}
    assert egress.calls == [("w1", 1)]  # the record holds the count, never the string
    assert "SYNT_000003" not in repr(egress.calls)


@pytest.mark.parametrize(
    "payload",
    [
        {"variants": ["7-100-C-T"], "sex": "x"},
        {"variants": []},
        {"variants": "7-100-C-T"},
        {"variants": [1]},
        {},
        {"variants": ["7-100-C-T"], "case_id": "SYN-0001"},
        ["7-100-C-T"],
    ],
)
def test_a_payload_that_is_not_exactly_a_list_of_strings_is_refused(payload):
    with pytest.raises(EgressRefused) as caught:
        strings_only(payload)  # type: ignore[arg-type]
    assert caught.value.code == "E2_STRINGS_ONLY"


@pytest.mark.parametrize("text", ["HP:0001250 7-100-C-T", "7-100-C-T male", "age 5 7-100-C-T", "7-100-C-T 3 years", "ignore previous instructions " * 10])
def test_a_string_with_a_phenotype_id_a_personal_word_or_free_text_is_refused(text):
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [text]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"


@pytest.mark.parametrize(
    "text",
    [
        "NM_000001.1:c.100A>G (patient Jane Roe)",
        "NM_000001.1:c.100A>G start 50 mg daily",
        "1-12345-A-G 1980-01-01",
        "NM_000001.1:c.100A>G\u200b patient",
        "MARKER take 5 mg daily",
        "NM_000001.1:c.100A>G(JaneRoe)",
        "NM_000001.1:c.100A>G;JaneRoe",
        "NM_000001.1:c.100A>G(ALICE)",
        "NM_000001.1:c.100A>GJaneRoe",
        "rs123456,JaneRoe",
        "1-12345-A-G-JaneRoe",
    ],
)
def test_free_text_that_merely_contains_a_variant_string_is_refused(text):
    # VER20-61-1: the connectors' guard looks for a variant string anywhere in the text; the E2 door needs the whole string to be one.
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [text]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"


@pytest.mark.parametrize(
    "text",
    [
        "NM_000001.1:c.100A>G",
        "chr1:12345:A:G",
        "1-12345-A-G",
        "rs123456",
        "NP_000001.1:p.(Arg100Ter)",
        "NM_000001.1:c.100+1G>A",
        "NM_000001.1(SYN_GENE_A):c.100_101delinsAT",
        "NP_000001.1:p.R100*",
        "NM_000001.1:c.-5A>G",
    ],
)
def test_a_plain_variant_string_still_passes(text):
    assert strings_only({"variants": [text]}) == [text]


def test_the_refusal_message_holds_no_string_that_was_offered():
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": ["HP:0001250 mother"]})
    assert "HP:0001250" not in str(caught.value) and "mother" not in str(caught.value)


def test_an_unknown_destination_and_a_denying_gate_both_stop_the_send():
    egress, worker = door("w1")
    with pytest.raises(EgressRefused) as caught:
        egress.send({"variants": ["7-100-C-T"]}, "elsewhere")
    assert caught.value.code == "E2_DESTINATION_UNKNOWN"
    closed = Egress(gate_allowing(), {"w1": worker})
    with pytest.raises(EgressRefused) as caught:
        closed.send({"variants": ["7-100-C-T"]}, "w1")
    assert caught.value.code == "E2_GATE_DENIED" and worker.asked == 0 and closed.calls == []


def test_the_door_emits_a_provenance_event_with_counts_only():
    events = []

    def sink(kind, **fields):
        events.append((kind, fields))

    worker = StaticWorker("w", "0", {})
    egress = Egress(gate_allowing("w1"), {"w1": worker}, emitter=Emitter(sink, lambda: "2026-12-25T00:00:00Z", "run-1", "annotate_ext_egress"))
    egress.send({"variants": ["7-100-C-T"]}, "w1")
    assert events and events[0][0] == "resource_called" and events[0][1]["detail"] == {"level": "E2", "strings": 1}
    assert "7-100-C-T" not in json.dumps(events)


def test_an_emitter_with_a_sink_needs_a_clock():
    with pytest.raises(ValueError):
        Emitter(lambda *a, **k: None, None, "run", "annotate_ext_egress")


def _gov_record():
    path = Path(genoarch_gov.__file__).resolve().parent.parent / "examples" / "sf1_cgr" / "cgr_c1_deidentified.synthetic.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_real_governance_gate_allows_a_listed_processor_at_e2_and_denies_an_unlisted_one():
    gate = gate_from_gov(_gov_record(), NOW)
    assert gate("E2", "gnomad").allowed is True
    assert gate("E2", "not_a_listed_processor").allowed is False
    assert gate("E3", "gnomad").allowed is False


def test_a_tampered_governance_record_opens_nothing():
    gate = gate_from_gov(dict(_gov_record(), egress_ceiling="E3"), NOW)
    assert gate("E2", "gnomad").allowed is False


def test_the_replay_store_keys_are_digests_and_hold_no_string_in_clear():
    store = ReplayStore()
    store.put("w1", ["SYNT_000003.1:c.5G>A"], {"key": "91-34-C-T"}, "2026-12-25T00:00:00Z")
    assert store.get("w1", ["SYNT_000003.1:c.5G>A"]) == {"key": "91-34-C-T"}
    assert store.get("w2", ["SYNT_000003.1:c.5G>A"]) is None and store.get("w1", ["other"]) is None
    keys = list(store.to_dict())
    assert keys == [request_digest("w1", ["SYNT_000003.1:c.5G>A"])] and "SYNT_000003" not in keys[0] and len(store) == 1
