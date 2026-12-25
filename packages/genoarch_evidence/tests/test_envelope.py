"""Composition with genoarch_schema, genoarch_interop and genoarch_prov."""

from __future__ import annotations

import json

from genoarch_evidence import assess, provenance_events, to_abstention_objects, to_stage_result
from genoarch_evidence.envelope import S04_CODE_REASONS
from genoarch_prov import ProvenanceLog, verify_chain
from genoarch_schema import Abstention, AbstentionReason, StageResult
from genoarch_schema.runs import Denial

from ._helpers import EXAMPLES, load_example, make_input, person_item, variant


def case(name):
    data = json.loads((EXAMPLES / "cases" / f"{name}.synthetic.json").read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def test_a_complete_run_is_a_payload_stage_result_with_verified_hashes():
    data = load_example()
    result = to_stage_result(data, assess(data))
    assert isinstance(result, StageResult) and result.stage == "classify" and result.payload["stage"] == "S04" and result.abstention is None
    assert result.verify_output_hash() and len(result.input_hash) == 64
    keyed = to_stage_result(data, assess(data), key=b"k" * 16)
    assert keyed.input_hash != result.input_hash and keyed.verify_output_hash(key=b"k" * 16)


def test_an_abstained_run_is_an_abstention_stage_result():
    data = case("02_no_evidence")
    result = to_stage_result(data, assess(data))
    assert result.payload is None and isinstance(result.abstention, Abstention) and result.abstention.reason in (AbstentionReason.NO_EVIDENCE_FOUND,)
    assert result.verify_output_hash()


def test_every_abstention_code_converts_to_the_shared_shape():
    runs = [assess(case(n)) for n in ("02_no_evidence", "03_licence_denied", "05_criteria_conflict", "06_firm_tier_withheld", "07_asof_before_table")]
    runs.append(
        assess(
            make_input(
                [
                    variant(scores={"alphamissense": 0.93, "esm1b": 0.0}),
                    variant("12-100000200-G-A", consequence="inframe_deletion"),
                    variant("12-100000300-G-A", scores={}),
                ]
            )
        )
    )
    seen = {}
    for out in runs:
        for record, converted in zip(out["abstentions"], to_abstention_objects(out)):
            seen[record["code"]] = converted
    assert set(seen) == {
        "NO_EVIDENCE",
        "PREDICTOR_NOT_SUPPLIED",
        "LICENCE_DENIED",
        "CRITERIA_CONFLICT",
        "CALIBRATION_GATE",
        "ASOF_BEFORE_TABLE",
        "PREDICTOR_DISCORDANT",
        "NO_PREDICTOR_IN_DOMAIN",
    }
    assert isinstance(seen["LICENCE_DENIED"], Denial) and all(isinstance(v, Abstention) for k, v in seen.items() if k != "LICENCE_DENIED")
    assert seen["CALIBRATION_GATE"].reason is AbstentionReason.BELOW_THRESHOLD and seen["CRITERIA_CONFLICT"].reason is AbstentionReason.EVIDENCE_CONFLICT
    assert (
        seen["NO_PREDICTOR_IN_DOMAIN"].reason is AbstentionReason.INPUT_OUT_OF_DOMAIN
        and seen["PREDICTOR_DISCORDANT"].reason is AbstentionReason.EVIDENCE_CONFLICT
    )
    assert set(S04_CODE_REASONS) == {"PREDICTOR_DISCORDANT", "ASOF_BEFORE_TABLE", "ASOF_NO_VERSION", "PREDICTOR_NOT_SUPPLIED"}


def test_a_run_whose_only_abstention_is_a_denial_has_no_abstention_envelope():
    data = case("03_licence_denied")
    data["variants"][0]["freq"] = None
    out = assess(data)
    assert out["verdict"] == "abstained" and to_stage_result(data, out) is not None  # NO_EVIDENCE is also present here
    only_denial = {"verdict": "abstained", "abstentions": [{"code": "LICENCE_DENIED", "message": "x was not used.", "resolves_with": []}], "variants": []}
    assert to_stage_result({}, only_denial) is None


def test_provenance_events_chain_and_carry_no_case_content(tmp_path):
    data = case("04_person_entered")
    out = assess(data)
    events = provenance_events(data, out, run_id="run_demo", at="2026-12-25T10:00:00Z")
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    for event in events:
        log.append(**event)
    assert verify_chain(log.path, anchor=log.anchor()).ok and [e["kind"] for e in log.events()] == ["stage_started", "stage_succeeded"]
    text = json.dumps(events)
    assert data["case_id"] not in text and "12-100000100-G-A" not in text and "pmid" not in text
    abstained = provenance_events(case("02_no_evidence"), assess(case("02_no_evidence")), run_id="run_demo", at="2026-12-25T10:00:00Z")
    assert abstained[1]["kind"] == "stage_abstained" and abstained[1]["detail"]["abstention_codes"] == ["NO_EVIDENCE", "PREDICTOR_NOT_SUPPLIED"]


def test_a_second_assessment_gives_the_same_hash():
    data = case("04_person_entered")
    assert to_stage_result(data, assess(data)).output_hash == to_stage_result(data, assess(data)).output_hash
    assert to_stage_result(data, assess(data)).output_hash != to_stage_result(data, assess({**data, "user_evidence": [person_item("PS3")]})).output_hash
