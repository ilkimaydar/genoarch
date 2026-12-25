"""Composition with genoarch_prov and genoarch_schema: block and refusal events are hash-chained, and no text, claim or cell value reaches the log."""

import datetime as dt
import json

import genoarch_translation_ext as T
import pytest
from genoarch_prov import ProvenanceLog, verify_chain
from genoarch_schema import sha256_hex
from pydantic import ValidationError

from .helpers import EXAMPLES, build, example

AT = "2026-12-23T10:00:00.000Z"


def log_for(tmp_path):
    return ProvenanceLog(tmp_path / "prov.jsonl")


def test_each_block_status_maps_to_one_event_kind_and_the_output_hash_is_the_schema_package_hash(tmp_path):
    ex = example()
    log = log_for(tmp_path)
    for key, block in ex.blocks.items():
        event = T.append_block_event(log, block, run_id=ex.case.run_id, at=AT)
        assert event["kind"] == "stage_succeeded" and event["stage"] == key and event["output_hash"] == sha256_hex(block)
        assert event["detail"]["abstention_codes"] == sorted(a["code"] for a in block["abstentions"])
        assert event["detail"]["unverified_count"] == len(block["unverified"])
    off = T.build_15j(ex.case, ex.up, None, lookup_mode="off")
    skipped = T.build_15h(ex.case.model_copy(update={"knowledge_asof": dt.date(2020, 1, 1)}), ex.up, ex.register, ex.table, ex.blocks["s15i"])
    assert skipped["status"] == "SKIPPED"
    kinds = {T.append_block_event(log, block, run_id=ex.case.run_id, at=AT)["kind"] for block in (off, skipped)}
    assert kinds == {"stage_abstained", "stage_skipped"} and verify_chain(log.path).ok


def test_a_failed_block_is_a_stage_failed_event():
    class Spy:
        def __init__(self):
            self.calls = []

        def append(self, kind, **kw):
            self.calls.append((kind, kw))
            return {"kind": kind}

    spy = Spy()
    T.append_block_event(spy, dict(example().blocks["s15j"], status="FAILED"), run_id="r1", at=AT)
    assert [kind for kind, _ in spy.calls] == ["stage_failed"] and spy.calls[0][1]["stage"] == "s15j"


def test_a_refusal_is_a_stage_denied_event_with_the_code_rule_and_pointer_and_never_the_text(tmp_path):
    ex = example()
    log = log_for(tmp_path)
    events = []
    with pytest.raises(T.Refused) as unsigned:
        T.gate_unsigned(ex.blocks["s15h"], "partner_share")
    events.append(unsigned.value.event)
    with pytest.raises(T.Refused) as audit:
        T.gate_audit(ex.blocks["s15l"] | {"export_gate": "blocked"})
    events.append(audit.value.event)
    with pytest.raises(T.Refused) as attest:
        T.export(ex.case, ex.blocks, T.ExportRequest(run_id=ex.case.run_id, target="tsv", level=2), s09_decision="proceed")
    events.append(attest.value.event)
    for event in events:
        appended = T.append_refusal(log, event, run_id=ex.case.run_id, at=AT)
        assert appended["kind"] == "stage_denied" and appended["activity"] == "refusal:" + event["code"]
        assert set(appended["detail"]) == {"code", "rule_id", "pointer"}
    assert [e["detail"]["code"] for e in log.events()] == ["S15-REFUSE-UNSIGNED", "S15L-REFUSE-AUDIT", "S15M-REFUSE-ATTESTATION"]
    text = log.path.read_text(encoding="utf-8")
    for message in (str(unsigned.value), str(audit.value), str(attest.value)):
        assert message not in text
    assert verify_chain(log.path).ok


def test_the_log_holds_no_claim_text_cell_value_title_or_case_identifier(tmp_path):
    ex = example()
    log = log_for(tmp_path)
    for block in ex.blocks.values():
        T.append_block_event(log, block, run_id=ex.case.run_id, at=AT)
    bad = T.intake_extract(
        (EXAMPLES / "extract_bad.synthetic.csv").read_text(encoding="utf-8"), ex.schema, pin_id=131, run_date=ex.case.knowledge_asof, case=ex.case
    )
    T.append_block_event(log, bad, run_id=ex.case.run_id, at=AT)
    assert [e["kind"] for e in log.events()][-1] == "stage_abstained" and log.events()[-1]["detail"]["abstention_codes"] == ["S15N-REFUSED"]
    text = log.path.read_text(encoding="utf-8")
    for needle in ("SYNTH-PERSON-0007", "PLANTED", ex.case.case_id, "SYNTH-NCT", "GENE_A", "element_a"):
        assert needle not in text, needle


def test_a_tampered_log_fails_verification(tmp_path):
    ex = example()
    log = log_for(tmp_path)
    for block in list(ex.blocks.values())[:3]:
        T.append_block_event(log, block, run_id=ex.case.run_id, at=AT)
    lines = log.path.read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[1])
    event["output_hash"] = "0" * 64
    lines[1] = json.dumps(event, sort_keys=True, separators=(",", ":"))
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert not verify_chain(log.path).ok


def test_the_output_hash_changes_when_the_block_changes_and_not_when_it_is_rebuilt(tmp_path):
    ex = example()
    later = build(case=ex.case.model_copy(update={"knowledge_asof": dt.date(2026, 12, 24)}))
    assert sha256_hex(later["s15j"]) != sha256_hex(ex.blocks["s15j"]) and sha256_hex(build()["s15j"]) == sha256_hex(ex.blocks["s15j"])


# ------------------------------------------------------------------ the dossier slots shim
def test_the_dossier_slots_map_each_sub_block_to_the_named_slot_and_leave_the_rest_empty():
    ex = example()
    slots = T.dossier_slots({"s15h": ex.blocks["s15h"], "s15k": ex.blocks["s15k"]})
    assert slots.pathways == ex.blocks["s15h"] and slots.prior_attempts == ex.blocks["s15k"]
    assert slots.mechanism_gaps is None and slots.trials is None and slots.claim_audit is None
    full = T.dossier_slots({key: ex.blocks[key] for key in ("s15h", "s15i", "s15j", "s15k", "s15l")})
    assert full.mechanism_gaps == ex.blocks["s15i"] and full.trials == ex.blocks["s15j"] and full.claim_audit == ex.blocks["s15l"]


def test_an_unknown_sub_block_key_is_an_error_and_so_is_a_field_outside_the_five_slots():
    with pytest.raises(ValueError, match="unknown sub_blocks key"):
        T.dossier_slots({"s15x": {}})
    with pytest.raises(ValueError):
        T.dossier_slots({"s15n": example().blocks["s15n"]})  # the aggregate extract is not a dossier slot
    with pytest.raises(ValidationError):
        T.shims.S15DossierSlots(pathways={}, dose="x")
