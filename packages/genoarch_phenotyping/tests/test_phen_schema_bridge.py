"""JSON Schema export, model validation of the output blocks, and the bridge to the shared schema package (IMP01)."""
import json
import shutil

import jsonschema
import pytest
from genoarch_phenotyping import Abstain, S1aResult, S1bResult, S1dResult, abstentions, digest, to_abstention
from genoarch_phenotyping import constants as C
from genoarch_phenotyping.bridge import REASON_OF_CODE, abstention_of
from genoarch_phenotyping.models import ConformalSet, SelectionRecord
from genoarch_phenotyping.schema_export import DEFAULT_DIR, SCHEMA_MODELS, check_json_schemas, export_json_schemas, json_schema, main, schema_text
from genoarch_schema import Abstention, AbstentionReason, sha256_hex
from phen_golden import CASES, GOLDEN_DIR
from pydantic import ValidationError

VALIDATORS = {name: jsonschema.Draft202012Validator(json_schema(name)) for name in SCHEMA_MODELS}


def golden(name):
    return json.loads((GOLDEN_DIR / f"{name}.json").read_text(encoding="utf-8"))["output"]


# --------------------------------------------------------------------------------------------------------------------------------- schemas
def test_the_committed_schemas_are_what_the_models_generate_now():
    assert check_json_schemas(DEFAULT_DIR) == []


def test_each_schema_is_a_valid_draft_2020_12_schema_with_closed_objects():
    for name in SCHEMA_MODELS:
        schema = json_schema(name)
        jsonschema.Draft202012Validator.check_schema(schema)
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema" and schema.get("additionalProperties") is False


def test_cross_field_rules_are_listed_beside_the_shape():
    assert set(json_schema("s1a")["x-genoarch-rules"]) == {"S1-01"} and set(json_schema("s1d")["x-genoarch-rules"]) == {"S1-02", "S1-03"}
    assert "x-genoarch-rules" not in json_schema("s1b")


def test_the_schema_text_is_byte_stable_and_sorted():
    assert schema_text("s1a") == schema_text("s1a") and schema_text("s1d").endswith("}\n")
    assert list(json.loads(schema_text("s1b"))) == sorted(json.loads(schema_text("s1b")))


def test_a_stale_file_is_found_and_the_command_line_says_so(tmp_path):
    export_json_schemas(tmp_path)
    assert check_json_schemas(tmp_path) == [] and main(["--check", str(tmp_path)]) == 0
    (tmp_path / "s1b.schema.json").write_text("{}", encoding="utf-8")
    (tmp_path / "s1d.schema.json").unlink()
    assert check_json_schemas(tmp_path) == ["s1b.schema.json", "s1d.schema.json"] and main(["--check", str(tmp_path)]) == 1


def test_the_command_line_writes_the_files_and_refuses_extra_arguments(tmp_path, capsys):
    assert main([str(tmp_path / "out")]) == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["s1a.schema.json", "s1b.schema.json", "s1d.schema.json"]
    assert main(["a", "b"]) == 2 and "usage" in capsys.readouterr().err
    shutil.rmtree(tmp_path / "out")


@pytest.mark.parametrize("case", sorted(CASES))
def test_every_golden_output_validates_against_its_schema(case):
    for block, doc in golden(case).items():
        VALIDATORS[block].validate(doc)


@pytest.mark.parametrize("name,doc", [
    ("s1a", {"terms": [{"id": "HP:0001250", "label": "Seizure", "assertion": "present", "conf": 1.5, "spans": [[0, 7]], "extractors": ["lexical"],
                        "needs_review": False, "review_reasons": []}]}),
    ("s1a", {"terms": [{"id": "HP:0001250", "label": "Seizure", "assertion": "maybe", "conf": 0.5, "spans": [[0, 7]], "extractors": ["lexical"],
                        "needs_review": False, "review_reasons": []}]}),
    ("s1a", {"terms": [], "extra": 1}),
    ("s1b", {"present": ["HP:12"], "absent": [], "passthrough": {"inheritance": [], "onset": [], "modifier": []}, "folded": [], "flags": [], "unresolved": []}),
    ("s1b", {"present": [], "absent": [], "passthrough": {"inheritance": [], "onset": []}, "folded": [], "flags": [], "unresolved": []}),
    ("s1b", {"present": [], "absent": [], "passthrough": {"inheritance": [], "onset": [], "modifier": []}, "folded": [],
             "flags": [{"id": "HP:0001250", "code": "bogus"}], "unresolved": []}),
    ("s1d", {"verdict": "maybe", "score": None, "threshold": None, "reason_code": "SET_TOO_LARGE", "message": "", "next_evidence": []}),
    ("s1d", {"verdict": "abstain", "score": None, "threshold": None, "reason_code": "NOT_A_CODE", "message": "x", "next_evidence": []}),
    ("s1d", {"verdict": "abstain", "threshold": None, "reason_code": "SET_TOO_LARGE", "message": "x", "next_evidence": []}),
])
def test_the_schemas_reject_documents_that_break_the_contract(name, doc):
    with pytest.raises(jsonschema.ValidationError):
        VALIDATORS[name].validate(doc)


# ----------------------------------------------------------------------------------------------------------------------------- the models
def test_models_enforce_the_cross_field_rules():
    with pytest.raises(ValidationError, match="proceed"):
        S1dResult(verdict="proceed", score=None, threshold=None, reason_code="SET_TOO_LARGE", message="", next_evidence=[])
    with pytest.raises(ValidationError, match="abstain"):
        S1dResult(verdict="abstain", score=None, threshold=None, reason_code="SET_WITHIN_KMAX", message="x", next_evidence=[])
    with pytest.raises(ValidationError, match="message"):
        S1dResult(verdict="abstain", score=None, threshold=None, reason_code="SET_TOO_LARGE", message="", next_evidence=[])


def test_models_refuse_unknown_fields_and_bad_ranges():
    with pytest.raises(ValidationError):
        ConformalSet(size=3, alpha=1.0, stratum="a|b|c")
    with pytest.raises(ValidationError):
        ConformalSet(size=3, alpha=0.1, stratum="has space")
    with pytest.raises(ValidationError):
        SelectionRecord(stratum="a|b|c", n_cal=-1, q_hat=0.5, alpha_spent=0.1)
    with pytest.raises(ValidationError):
        S1bResult.model_validate({"present": ["HP:0001250"], "absent": [], "passthrough": {}, "folded": [], "flags": [], "unresolved": [], "x": 1})


def test_a_validation_error_does_not_echo_the_input():
    with pytest.raises(ValidationError) as error:
        S1bResult.model_validate({"present": ["SECRET-VALUE"], "absent": [], "passthrough": {}, "folded": [], "flags": [], "unresolved": []})
    assert "SECRET-VALUE" not in str(error.value)


def test_optional_keys_are_left_out_of_the_json_when_empty():
    assert "abstain" not in S1aResult(terms=[]).to_dict()
    assert "abstain" in S1aResult(terms=[], abstain=Abstain(code="TOO_LITTLE_TEXT", message="m")).to_dict()
    out = S1dResult(verdict="abstain", score=None, threshold=None, reason_code="GATE_NOT_CALIBRATED", message="m", next_evidence=[]).to_dict()
    assert "conformal_set" not in out and "selection_record" not in out and out["score"] is None


# -------------------------------------------------------------------------------------------------------------------------------- the bridge
@pytest.mark.parametrize("code", sorted(REASON_OF_CODE))
def test_every_code_of_the_package_becomes_a_valid_shared_abstention(code):
    result = abstention_of(code, "A plain message about HP:0001250 and 3 findings.", {"score": 0.5})
    assert isinstance(result, Abstention) and result.code == code and result.reason == REASON_OF_CODE[code] and result.statistic == {"score": 0.5}


def test_reasons_follow_the_a10_mapping_read_for_this_task():
    assert REASON_OF_CODE[C.ABSTAIN_1A] is AbstentionReason.INPUT_OUT_OF_DOMAIN and REASON_OF_CODE[C.ABSTAIN_1B] is AbstentionReason.INPUT_OUT_OF_DOMAIN
    assert REASON_OF_CODE[C.REASON_ABSTAIN_A] is AbstentionReason.BELOW_THRESHOLD and REASON_OF_CODE[C.REASON_UPSTREAM] is AbstentionReason.UPSTREAM_ABSTAINED
    assert set(REASON_OF_CODE) == {C.ABSTAIN_1A, C.ABSTAIN_1B, C.REASON_ABSTAIN_A, C.REASON_ABSTAIN_B, C.REASON_ABSTAIN_EMPTY, C.REASON_UPSTREAM,
                                   C.REASON_NOT_CALIBRATED}


def test_the_spec_messages_pass_the_shared_identifier_screen():
    assert to_abstention(Abstain(code=C.ABSTAIN_1A, message=C.MSG_1A)).detail == C.MSG_1A
    assert to_abstention(Abstain(code=C.ABSTAIN_1B, message=C.MSG_1B.format(term="Seizure (HP:0001250)"))).resolves_with[0].action == "ask_reviewer"


def test_abstentions_of_a_run_are_listed_in_stage_order():
    one = golden("g03_contradiction")
    found = abstentions(S1aResult.model_validate(one["s1a"]), S1bResult.model_validate(one["s1b"]), S1dResult.model_validate(one["s1d"]))
    assert [a.code for a in found] == ["CONTRADICTORY_FINDINGS", "UPSTREAM_ABSTAINED"]
    two = golden("g02_variant_b_abstain")
    only = abstentions(None, S1bResult.model_validate(two["s1b"]), S1dResult.model_validate(two["s1d"]))
    assert [a.code for a in only] == ["SET_TOO_LARGE"] and only[0].statistic == {"set_size": 37.0, "alpha": 0.1}
    assert abstentions(None, S1bResult.model_validate(golden("g01_worked_example")["s1b"]), S1dResult.model_validate(golden("g01_worked_example")["s1d"])) == []


def test_the_digest_is_the_shared_canonical_hash_of_the_block():
    block = S1dResult.model_validate(golden("g02_variant_b_abstain")["s1d"])
    assert digest(block) == sha256_hex(block.to_dict()) and len(digest(block)) == 64
