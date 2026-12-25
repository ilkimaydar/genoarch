"""SB9-01 (label S09-contract): the schema extension and the fixed-text catalogue, checked with a JSON Schema validator and with real IMP39 outputs."""

from __future__ import annotations

import copy
import json
import re

import pytest
from genoarch_target.assess import assess_bundle
from genoarch_target.models import CaseBundle
from genoarch_target_sub_ext import contract
from genoarch_target_sub_ext.settings import DEFAULT_SETTINGS
from jsonschema import Draft202012Validator

from ._helpers import FIXTURES, SIBLINGS_DIR, load, report, sb9

BASE_IN = load(FIXTURES / "s09" / "s09_input.schema.json")
BASE_OUT = load(FIXTURES / "s09" / "s09_output.schema.json")
KEEP = DEFAULT_SETTINGS.with_values(s09_contract="keep")
TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")  # interface theme TH12


@pytest.fixture(scope="module")
def imp39_outputs():
    bundle = CaseBundle.model_validate(load(SIBLINGS_DIR / "genoarch_target" / "examples" / "worked_example.synthetic.json"))
    return [a.output for a in assess_bundle(bundle)]


def errors(schema, instance):
    return sorted(e.message for e in Draft202012Validator(schema).iter_errors(instance))


def test_the_extended_schemas_are_valid_json_schemas_and_the_base_schemas_are_untouched():
    before = copy.deepcopy((BASE_IN, BASE_OUT))
    for schema in (contract.extend_input_schema(BASE_IN), contract.extend_output_schema(BASE_OUT)):
        Draft202012Validator.check_schema(schema)
    assert (BASE_IN, BASE_OUT) == before


def test_keep_returns_equal_copies_and_adopt_changes_both_schemas():
    assert contract.extend_input_schema(BASE_IN, KEEP) == BASE_IN and contract.extend_output_schema(BASE_OUT, KEEP) == BASE_OUT
    assert contract.extend_input_schema(BASE_IN, KEEP) is not BASE_IN
    assert contract.extend_input_schema(BASE_IN) != BASE_IN and contract.extend_output_schema(BASE_OUT) != BASE_OUT


def test_the_spec_example_input_uses_three_keys_the_base_schema_refuses_and_the_extension_accepts():
    case = sb9("input_case_c.synthetic.json")
    case.pop("_label")  # the label is a file header, not an input key
    base_errors = errors(BASE_IN, case)
    assert any("oligo_mode" in m for m in base_errors) and any("cds_length_nt" in m for m in base_errors)
    assert errors(contract.extend_input_schema(BASE_IN), case) == []
    assert errors(contract.extend_input_schema(BASE_IN, KEEP), case) == base_errors


def test_the_oligo_mode_value_is_closed():
    case = sb9("input_case_c.synthetic.json")
    case.pop("_label")
    case["params"]["oligo_mode"] = "anything_else"
    assert any("anything_else" in m for m in errors(contract.extend_input_schema(BASE_IN), case))


def test_every_imp39_output_validates_against_the_extended_output_schema(imp39_outputs):
    extended = contract.extend_output_schema(BASE_OUT)
    assert len(imp39_outputs) == 4
    for out in imp39_outputs:
        assert errors(extended, out) == []


def test_the_validity_abstention_code_needs_the_extension(imp39_outputs):
    held = [o for o in imp39_outputs if any(a["code"] == "VALIDITY_CONFLICT" for a in o["abstentions"])]
    assert held, "the IMP39 example holds one case abstained with a 9d code"
    assert errors(BASE_OUT, held[0]) and errors(contract.extend_output_schema(BASE_OUT), held[0]) == []
    assert errors(contract.extend_output_schema(BASE_OUT, KEEP), held[0]) == errors(BASE_OUT, held[0])


@pytest.mark.parametrize("block", ["reach_map", "oligo_criteria"])
def test_an_abstained_output_may_not_carry_a_reach_map_or_an_oligo_criteria_block(imp39_outputs, block):
    extended = contract.extend_output_schema(BASE_OUT)
    out = copy.deepcopy(next(o for o in imp39_outputs if o["decision"] == "abstain"))
    out.pop("reach_map", None)
    out.pop("oligo_criteria", None)
    assert errors(extended, out) == []
    out[block] = {"flags": []}
    assert errors(extended, out), "an abstention must not carry the block"


def test_the_four_block_schemas_accept_the_blocks_imp39_and_this_package_build(imp39_outputs):
    schemas = contract.block_schemas()
    assert sorted(schemas) == ["mechanism_map", "oligo_criteria", "reach_map", "validity_gate"]
    for out in imp39_outputs:
        for name, schema in schemas.items():
            if out.get(name) is not None:
                assert errors(schema, out[name]) == [], (name, out["case_id"])
    mine = report()["reach"]["reach"]["reach_map"]
    assert errors(schemas["reach_map"], mine) == []


def test_the_closed_action_list_has_nine_tokens_that_fit_the_token_pattern():
    actions = contract.closed_actions()
    assert len(actions) == 9 and len(set(actions)) == 9 and all(TOKEN.match(a) for a in actions)
    schema = contract.extend_output_schema(BASE_OUT)
    assert schema["properties"]["abstentions"]["items"]["properties"]["resolves_with"]["items"]["properties"]["action"]["enum"] == actions


def test_the_text_catalogue_has_24_rows_with_digests_and_no_problems():
    rows = contract.text_catalogue()
    assert len(rows) == 24 and contract.check_catalogue() == []
    assert all(re.fullmatch(r"[0-9a-f]{64}", r["text_digest"]) for r in rows)
    assert len({r["text_id"] for r in rows}) == 24


def test_a_missing_text_or_an_action_outside_the_closed_list_is_reported(monkeypatch):
    from genoarch_target import vocab

    fewer = dict(vocab.TEMPLATES)
    first = next(iter(fewer))
    odd = {**fewer[first], "resolves_with": ["not_a_closed_action"]}
    monkeypatch.setattr(vocab, "TEMPLATES", {**fewer, first: odd})
    assert any("closed list" in p for p in contract.check_catalogue())
    del fewer[first]
    monkeypatch.setattr(vocab, "TEMPLATES", fewer)
    assert any("23 texts" in p for p in contract.check_catalogue())


def test_the_contract_report_is_valid_json_and_names_the_decision():
    rep = contract.contract_report(BASE_IN, BASE_OUT)
    json.dumps(rep)
    assert rep["assumptions"][0]["decision"] == "S09-contract" and rep["assumptions"][0]["label"] == "DEFAULT_ASSUMED"
