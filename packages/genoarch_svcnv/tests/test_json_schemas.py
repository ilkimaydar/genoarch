"""S20-01: the two JSON Schema files in `schemas/` write the S20 section 2 contract in machine-readable form.

* both files are valid draft 2020-12 schemas;
* the shipped example inputs pass the input schema and `S20Input.from_dict`; both golden outputs and a run that ends in an abstention pass the output schema;
* every list, pattern and name in the files equals the code constant it was written from (a change to the code without the file fails here);
* each input that `from_dict` refuses for a rule a schema can state is refused by the input schema too, and the inputs that `from_dict` accepts pass;
* the output schema has teeth: a missing field, a wrong verdict word, a non-null calibrated probability and a bad event id are refused.

Every record is SYNTHETIC (invented genes, coordinates and calls; no real person). The schema files carry no `$schema` URL (the package scan refuses
URL-shaped text), so the draft is named here in the validator class. No decision of the owner is involved: the files restate rules the package already enforces.
"""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_svcnv import analyse, constants
from genoarch_svcnv.example import run_example
from genoarch_svcnv.inputs import _CASE_ID, _DATE, _EVENT, _HPO, _SYMBOL, PARAM_KEYS, TOP_KEYS, InputError, S20Input

from ._helpers import PACKAGE_DIR, bundle, row, spec_example, vcf

jsonschema = pytest.importorskip("jsonschema")
SCHEMAS = PACKAGE_DIR / "schemas"
EVENT = "sv-3-1000000-1180000-DEL"
CASES = ["case.synthetic.json", "case_multicaller.synthetic.json"]
GOLDENS = ["golden_worked_example.json", "golden_multicaller.json"]
FREQ_STATES = {"COMMON", "RARE_OBSERVED", "ABSENT_NOT_CERTIFIED", "NOT_QUERIED"}  # freq.py: the three of S20 section 2 and the state of a run with no table
GENE_PARTS = {"whole", "5p", "3p", "intragenic", "breakpoint_intragenic"}  # genes.py `part`


def load(name: str) -> dict:
    return json.loads((SCHEMAS / name).read_text(encoding="utf-8"))


def validator(name: str):
    return jsonschema.Draft202012Validator(load(name))


def refused(name: str, record) -> bool:
    return not validator(name).is_valid(record)


def full_input() -> dict:
    """An input that uses every optional key, so that each rule below has a place to be broken."""
    raw = copy.deepcopy(bundle().raw_input)
    raw["user_evidence"] = [{"event": EVENT, "code": "4A-4C", "points": 10, "citation": "SYNTHETIC citation text"}]
    raw["params"] = {"pass_only": True, "overlap_min": 0.8, "ruleset": constants.RULESET}
    raw["caller_names"] = {"synthetic_sv.vcf": "caller_one"}
    raw["decisions"] = {"pick": "default"}
    return raw


def test_both_files_are_valid_draft_2020_12_schemas():
    for name in ("s20_input.schema.json", "s20_output.schema.json"):
        jsonschema.Draft202012Validator.check_schema(load(name))


@pytest.mark.parametrize("case", CASES)
def test_the_shipped_example_inputs_pass_the_schema_and_from_dict(case):
    raw = json.loads((PACKAGE_DIR / "examples" / case).read_text(encoding="utf-8"))["input"]
    assert validator("s20_input.schema.json").is_valid(raw)
    S20Input.from_dict(raw)


def test_the_spec_worked_example_input_is_refused_for_its_prose_pedigree_by_both_and_passes_with_a_roles_map():
    """The spec's example gives `pedigree` as prose; the package reads a roles map (README, spec conflicts). The schema and from_dict agree on both forms."""
    raw = spec_example()["input"]
    assert isinstance(raw["pedigree"], str)
    with pytest.raises(InputError):
        S20Input.from_dict(raw)
    assert refused("s20_input.schema.json", raw)
    raw["pedigree"] = {"proband": "PROBAND", "father": "FATHER", "mother": "MOTHER"}
    S20Input.from_dict(raw)
    assert not refused("s20_input.schema.json", raw)


def test_the_input_with_every_optional_key_passes_both_and_so_does_the_smallest_one():
    full = full_input()
    smallest = {"case_id": "SYN-0020", "build": "GRCh37", "files": [{"kind": "cnv_bed", "name": "a.bed"}]}
    nulls = {**smallest, **{key: None for key in TOP_KEYS - {"case_id", "build", "files"}}}
    for raw in (full, smallest, nulls):
        assert validator("s20_input.schema.json").is_valid(raw)
        S20Input.from_dict(raw)


@pytest.mark.parametrize("golden", GOLDENS)
def test_the_golden_outputs_pass_the_output_schema(golden):
    record = json.loads((PACKAGE_DIR / "examples" / golden).read_text(encoding="utf-8"))
    errors = [f"{list(e.path)}: {e.message[:80]}" for e in validator("s20_output.schema.json").iter_errors(record)]
    assert errors == []


@pytest.mark.parametrize("case", CASES)
def test_a_fresh_run_of_each_example_passes_the_output_schema(case):
    assert validator("s20_output.schema.json").is_valid(run_example(bundle(case)))


def test_a_run_that_abstains_with_no_call_passes_the_output_schema():
    b = bundle()
    out = analyse(b.inp, {next(iter(b.files)): vcf()}, genes=b.genes, dosage=b.dosage, frequency=b.frequency, recurrent=b.recurrent)
    assert out["verdict"] == "abstained" and out["events"] == []
    assert validator("s20_output.schema.json").is_valid(out)


def test_a_run_with_a_dropped_record_only_passes_the_output_schema():
    b = bundle()
    out = analyse(b.inp, {next(iter(b.files)): vcf(row(filt="LowQual"))}, genes=b.genes, dosage=b.dosage, frequency=b.frequency, recurrent=b.recurrent)
    assert validator("s20_output.schema.json").is_valid(out)


# --- the files equal the code -----------------------------------------------------------------------------------------------------------------------


def test_the_input_schema_names_the_same_fields_lists_and_patterns_as_the_code():
    schema = load("s20_input.schema.json")
    props = schema["properties"]
    assert set(props) == set(TOP_KEYS) and schema["additionalProperties"] is False
    assert set(schema["required"]) == {"case_id", "build", "files"}
    assert tuple(props["build"]["enum"]) == constants.BUILDS
    assert tuple(props["files"]["items"]["properties"]["kind"]["enum"]) == constants.FILE_KINDS
    assert tuple(props["user_evidence"]["items"]["properties"]["code"]["enum"]) == tuple(constants.USER_RANGE)
    assert set(props["params"]["properties"]) == set(PARAM_KEYS) and props["params"]["properties"]["ruleset"]["const"] == constants.RULESET
    assert props["case_id"]["pattern"] == _CASE_ID.pattern
    assert props["as_of"]["pattern"] == _DATE.pattern
    assert props["phenotype"]["items"]["pattern"] == _HPO.pattern
    assert props["gene_posteriors"]["propertyNames"]["pattern"] == _SYMBOL.pattern
    assert props["user_evidence"]["items"]["properties"]["event"]["pattern"] == _EVENT.pattern
    assert props["user_evidence"]["items"]["properties"]["citation"]["maxLength"] == 300
    assert set(props["pedigree"]["properties"]) == {"proband", "father", "mother"}


def test_the_output_schema_names_the_same_constants_as_the_code():
    schema = load("s20_output.schema.json")
    event = schema["$defs"]["event"]["properties"]
    assert schema["properties"]["stage"]["const"] == constants.STAGE and schema["properties"]["label"]["const"] == constants.LABEL
    assert schema["$defs"]["event_id"]["pattern"] == _EVENT.pattern
    assert tuple(event["type"]["enum"]) == constants.SV_TYPES
    assert set(event["freq"]["properties"]["state"]["enum"]) == FREQ_STATES
    assert set(event["genes"]["items"]["properties"]["part"]["enum"]) == GENE_PARTS
    cnv = event["cnv"]["oneOf"][1]["properties"]
    assert cnv["ruleset"]["const"] == constants.RULESET
    assert [t for t in cnv["tier_rubric"]["enum"] if t] == list(constants.TIER_ORDER)
    assert set(schema["properties"]["verdict"]["enum"]) == {"complete", "partial", "abstained"}


# --- the input schema refuses what from_dict refuses ------------------------------------------------------------------------------------------------

BAD_INPUTS = {
    "unknown top-level key": ("extra", "x"),
    "missing case_id": ("case_id", ...),
    "case_id with a space": ("case_id", "SYN 0020"),
    "case_id too short": ("case_id", "S"),
    "missing build": ("build", ...),
    "build CHM13": ("build", "CHM13"),
    "as_of in another order": ("as_of", "23-12-2026"),
    "missing files": ("files", ...),
    "empty files": ("files", []),
    "file of an unknown kind": ("files", [{"kind": "bam", "name": "a.bam"}]),
    "file with an extra key": ("files", [{"kind": "sv_vcf", "name": "a.vcf", "size": 1}]),
    "file without a name": ("files", [{"kind": "sv_vcf"}]),
    "file with an empty name": ("files", [{"kind": "sv_vcf", "name": ""}]),
    "sex with an extra key": ("sex", {"declared": "F", "karyotype": "XX"}),
    "pedigree with another role": ("pedigree", {"proband": "P", "sibling": "S"}),
    "pedigree with an empty column": ("pedigree", {"proband": ""}),
    "phenotype id of the wrong shape": ("phenotype", ["HP:123"]),
    "phenotype that is not a list": ("phenotype", "HP:0001250"),
    "posterior of one": ("gene_posteriors", {"GENE_A": 1.0}),
    "posterior of zero": ("gene_posteriors", {"GENE_A": 0}),
    "posterior below zero": ("gene_posteriors", {"GENE_A": -0.1}),
    "posterior that is a boolean": ("gene_posteriors", {"GENE_A": True}),
    "posterior key with a leading underscore": ("gene_posteriors", {"_A": 0.3}),
    "posterior key longer than 32": ("gene_posteriors", {"G" * 33: 0.3}),
    "models value that is not a list": ("small_variant_models", {"ar_hom": {}}),
    "evidence with an extra key": ("user_evidence", [{"event": EVENT, "code": "4D", "points": -10, "citation": "SYNTHETIC", "note": "x"}]),
    "evidence without a citation": ("user_evidence", [{"event": EVENT, "code": "4D", "points": -10}]),
    "evidence with a bad event id": ("user_evidence", [{"event": "chr3:1-2", "code": "4D", "points": -10, "citation": "SYNTHETIC"}]),
    "evidence with a code outside the table": ("user_evidence", [{"event": EVENT, "code": "9Z", "points": -10, "citation": "SYNTHETIC"}]),
    "evidence with fractional points": ("user_evidence", [{"event": EVENT, "code": "4D", "points": -0.1, "citation": "SYNTHETIC"}]),
    "evidence with boolean points": ("user_evidence", [{"event": EVENT, "code": "4D", "points": True, "citation": "SYNTHETIC"}]),
    "evidence with a blank citation": ("user_evidence", [{"event": EVENT, "code": "4D", "points": -10, "citation": "   "}]),
    "evidence with a citation over 300": ("user_evidence", [{"event": EVENT, "code": "4D", "points": -10, "citation": "c" * 301}]),
    "params with an unknown key": ("params", {"threads": 4}),
    "params overlap of zero": ("params", {"overlap_min": 0}),
    "params overlap above one": ("params", {"overlap_min": 1.5}),
    "params overlap that is a boolean": ("params", {"overlap_min": True}),
    "params with another ruleset": ("params", {"ruleset": "other"}),
    "params pass_only that is a word": ("params", {"pass_only": "yes"}),
    "caller name that is empty": ("caller_names", {"a.vcf": ""}),
    "caller name that is a number": ("caller_names", {"a.vcf": 1}),
    "decision that is empty": ("decisions", {"pick": ""}),
}


@pytest.mark.parametrize("label", sorted(BAD_INPUTS))
def test_an_input_that_from_dict_refuses_is_refused_by_the_schema(label):
    key, value = BAD_INPUTS[label]
    raw = full_input()
    if value is ...:
        raw.pop(key, None)
    else:
        raw[key] = value
    with pytest.raises(InputError):
        S20Input.from_dict(raw)
    assert refused("s20_input.schema.json", raw)


def test_the_base_input_used_above_is_itself_accepted_by_both():
    raw = full_input()
    S20Input.from_dict(raw)
    assert not refused("s20_input.schema.json", raw)


# --- the output schema has teeth --------------------------------------------------------------------------------------------------------------------


def golden() -> dict:
    return json.loads((PACKAGE_DIR / "examples" / GOLDENS[0]).read_text(encoding="utf-8"))


def _drop(record, key):
    record.pop(key)


def _verdict(record):
    record["verdict"] = "done"


def _probability(record):
    record["events"][0]["cnv"]["call"]["p_calibrated"] = 0.99


def _event_id(record):
    record["events"][0]["id"] = "event-1"


def _tier(record):
    record["events"][0]["cnv"]["tier_rubric"] = "X"


def _freq_state(record):
    record["events"][0]["freq"]["state"] = "RARE"


def _abstention_key(record):
    record["abstentions"][0]["note"] = "x"


def _stage(record):
    record["stage"] = "S21"


def _label(record):
    record["label"] = "diagnosis"


MUTATIONS = {
    "no verdict": lambda r: _drop(r, "verdict"),
    "no abstentions list": lambda r: _drop(r, "abstentions"),
    "no limits": lambda r: _drop(r, "limits"),
    "a verdict word outside the three": _verdict,
    "a calibrated probability shown": _probability,
    "an event id of the wrong shape": _event_id,
    "a class word outside the table": _tier,
    "a frequency state outside the four": _freq_state,
    "an abstention with an extra key": _abstention_key,
    "another stage": _stage,
    "another label": _label,
}


def test_the_golden_used_below_is_accepted_before_any_change():
    assert not refused("s20_output.schema.json", golden())


@pytest.mark.parametrize("label", sorted(MUTATIONS))
def test_the_output_schema_refuses_a_broken_record(label):
    record = golden()
    MUTATIONS[label](record)
    assert refused("s20_output.schema.json", record)
