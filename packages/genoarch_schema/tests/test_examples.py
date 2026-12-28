"""The synthetic example files: the five case examples behave as their `expect` block says, and each invalid example breaks exactly the rule it names."""
import json
from pathlib import Path

import jsonschema
import pytest
from genoarch_schema import CaseIntake, CaseSpec, completeness_triage, triage_raw
from genoarch_schema.export import RULE_CATALOGUE, SCHEMA_MODELS, json_schema
from pydantic import ValidationError

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
CASE_FILES = sorted(EXAMPLES.glob("*.synthetic.json"))
INVALID_FILES = sorted((EXAMPLES / "invalid").glob("*.synthetic.json"))
CASE_IDS = ["01_complete", "02_sparse", "03_conflicting_terms", "04_missing_governance_reference", "05_prior_negative_exome"]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def rule_ids(model_name: str, document) -> set:
    with pytest.raises(ValidationError) as caught:
        SCHEMA_MODELS[model_name].model_validate(document)
    return {error["type"] for error in caught.value.errors(include_input=False)}


def test_there_are_five_case_examples_each_marked_synthetic_with_the_same_header():
    assert [path.name.removesuffix(".synthetic.json") for path in CASE_FILES] == CASE_IDS
    for path in CASE_FILES:
        document = load(path)
        assert document["synthetic"] is True and document["example_id"] == path.name.removesuffix(".synthetic.json")
        assert set(document) == {"synthetic", "example_id", "title", "description", "expect", "case_spec", "intake"}


@pytest.mark.parametrize("path", CASE_FILES, ids=CASE_IDS)
def test_a_case_example_behaves_as_its_expect_block_says(path):
    document = load(path)
    expect = document["expect"]
    if not expect["case_spec_valid"]:
        assert rule_ids("CaseSpec", document["case_spec"]) == set(expect["breaks"])
        result = triage_raw(document["case_spec"], document["intake"])
        assert (result.verdict, result.abstention.code) == (expect["verdict"], expect["abstention_code"])
        return
    spec = CaseSpec.model_validate(document["case_spec"])
    assert spec.spec_hash() == expect["spec_hash"]
    result = completeness_triage(spec, CaseIntake.model_validate(document["intake"]))
    assert result.verdict == expect["verdict"]
    assert sorted(item.rule for item in result.checklist if item.status not in ("PRESENT", "NOT_APPLICABLE")) == expect["unmet_rules"]
    assert (result.abstention.code if result.abstention else None) == expect.get("abstention_code")
    assert [row.test_id for row in result.ledger if row.strong_negative] == expect.get("strong_negative_tests", [])
    assert {row.test_id: [r.reason for r in row.rerun] for row in result.ledger if row.rerun} == expect.get("rerun_reasons", {})


@pytest.mark.parametrize("path", CASE_FILES, ids=CASE_IDS)
def test_the_json_schemas_accept_every_case_example_because_the_rule_that_the_invalid_one_breaks_is_cross_field(path):
    document = load(path)
    jsonschema.Draft202012Validator(json_schema("CaseSpec")).validate(document["case_spec"])
    jsonschema.Draft202012Validator(json_schema("CaseIntake")).validate(document["intake"])


def test_the_complete_example_and_the_missing_reference_example_ask_the_same_question():
    complete, missing = load(CASE_FILES[0]), load(CASE_FILES[3])
    assert complete["case_spec"]["case_id"] != missing["case_spec"]["case_id"] and missing["case_spec"]["f1_case_ref"] is None
    assert complete["expect"]["spec_hash"] == missing["expect"]["spec_hash"]
    assert (complete["expect"]["verdict"], missing["expect"]["verdict"]) == ("READY", "HOLD")


def test_the_sparse_example_holds_only_what_the_task_names_and_lists_what_to_ask_for():
    sparse = load(CASE_FILES[1])
    assert len(sparse["case_spec"]["phenotype_terms"]) == 2 and "variants" not in sparse["case_spec"] and "prior_tests" not in sparse["case_spec"]
    assert sparse["expect"]["verdict"] == "READY_WITH_LIMITS" and "R04" in sparse["expect"]["unmet_rules"]


def test_the_prior_testing_example_has_a_negative_exome_kept_as_a_report_only():
    ledger = load(CASE_FILES[4])["case_spec"]["prior_tests"]
    assert len(ledger) == 1 and (ledger[0]["method"], ledger[0]["result"]) == ("EXOME", "NEGATIVE") and ledger[0]["data_available"] == ["REPORT_ON_FILE"]


# ---- invalid examples ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", INVALID_FILES, ids=[p.name.split("_")[0] for p in INVALID_FILES])
def test_an_invalid_example_breaks_exactly_the_rule_it_names(path):
    document = load(path)
    assert document["synthetic"] is True and set(document) == {"synthetic", "model", "breaks", "rule", "what_is_wrong", "document"}
    assert path.name.startswith(document["breaks"].lower().replace("-", "") + "_")
    assert document["rule"] == RULE_CATALOGUE[document["breaks"]]
    assert rule_ids(document["model"], document["document"]) == {document["breaks"]}
    assert document["breaks"] in json_schema(document["model"])["x-genoarch-rules"]


def test_every_rule_outside_the_governance_invariants_has_one_invalid_example():
    named = sorted(load(path)["breaks"] for path in INVALID_FILES)
    assert named == sorted(rule for rule in RULE_CATALOGUE if not rule.startswith("INV-"))


@pytest.mark.parametrize("path", CASE_FILES + INVALID_FILES, ids=[p.name.split(".")[0] for p in CASE_FILES + INVALID_FILES])
def test_example_files_are_written_in_the_one_stable_form(path):
    text = path.read_text(encoding="utf-8")
    assert text == json.dumps(json.loads(text), indent=2, sort_keys=True, ensure_ascii=False).replace("Infinity", "1e999") + "\n"
