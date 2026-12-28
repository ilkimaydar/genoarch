"""web/data/case_intake.schema.json: the schema is valid, the files the page writes validate against it, and it agrees with the S19 reference schema.

Needs jsonschema (tests only) and Node. The reference side is the pydantic-generated CaseIntake schema that S19 ships, copied into
tests/fixtures/intake/s19/. Keep the schema in step with packages/genoarch_schema by hand: that package is written by another work package.
"""
import copy
import json
import subprocess
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures" / "intake"
SCHEMA_PATH = ROOT / "web" / "data" / "case_intake.schema.json"
CHECK = ROOT / "tests" / "js" / "intake_rules_check.mjs"
HPO_VERSIONS = {"hpo_ontology_version": "2026-09-01", "hpo_annotation_version": "2026-09-02"}
# rules that JSON Schema cannot state; intake_rules.js enforces them as S19 does, so the schema alone accepts these cases
CROSS_FIELD_ONLY = {"bad_duplicate_test_id", "bad_duplicate_variant_id", "bad_variant_test_not_listed"}


@pytest.fixture(scope="module")
def schema():
    return json.loads(SCHEMA_PATH.read_text())


@pytest.fixture(scope="module")
def validator(schema):
    return jsonschema.Draft202012Validator(schema)


@pytest.fixture(scope="module")
def reference():
    return json.loads((FIX / "s19" / "caseintake.schema.json").read_text())


def run_node(node, tmp_path, task):
    spec = tmp_path / "task.json"
    spec.write_text(json.dumps(task))
    proc = subprocess.run([node, str(CHECK), str(spec)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.fixture(scope="module")
def files_run(node, tmp_path_factory):
    task = {"kind": "files", "corpus": str(FIX / "s19_reference_cases.synthetic.json"), "s19": str(FIX / "s19"), "opts": HPO_VERSIONS}
    return run_node(node, tmp_path_factory.mktemp("files"), task)


def test_the_schema_is_a_valid_draft_2020_12_schema(schema):
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["$schema"].endswith("/2020-12/schema") and schema["additionalProperties"] is False
    assert set(schema["required"]) == {"file_type", "file_version", "research_use_only", "provenance", "case_spec", "case_intake"}
    assert "packages/genoarch_schema" in schema["$comment"]  # the by-hand link to the canonical package is written down


@pytest.mark.parametrize("name", ["complete", "incomplete", "hold"])
def test_golden_files_validate(validator, name):
    data = json.loads((FIX / f"golden_{name}.synthetic.json").read_text())
    assert list(validator.iter_errors(data)) == []


def test_the_s19_example_inputs_are_loadable_but_are_not_page_files(validator):
    """A bare S19 pair is read by the loader; the schema describes only what the page writes."""
    bare = json.loads((FIX / "s19" / "example_complete.input.json").read_text())
    errors = {e.validator for e in validator.iter_errors(bare)}
    assert "required" in errors  # no file_type, file_version, research_use_only or provenance


def test_every_valid_case_the_page_would_write_validates(validator, files_run):
    written = [row for row in files_run if row["loader_ok"]]
    assert len(written) >= 100
    for row in written:
        assert list(validator.iter_errors(row["rebuilt"])) == [], row["name"]


def test_the_reference_the_schema_and_the_loader_agree_on_every_case(validator, files_run):
    """Three-way: the S19 pydantic reference, this JSON Schema and the JS loader refuse the same cases.

    The exceptions are the three cross-field cases that only the reference and the loader can see."""
    corpus = json.loads((FIX / "s19_reference_cases.synthetic.json").read_text())
    refused = {c["name"]: (c["expected"]["abstention"] or {}).get("code") == "HOLD_SCHEMA" for c in corpus["cases"]}
    assert [row["name"] for row in files_run] == [c["name"] for c in corpus["cases"]]
    by_schema = 0
    for row in files_run:
        schema_ok = not list(validator.iter_errors(row["envelope"]))
        by_schema += not schema_ok
        assert (row["problems"] != []) == refused[row["name"]], row["name"]  # loader against the S19 reference
        if row["name"] in CROSS_FIELD_ONLY:
            assert schema_ok and refused[row["name"]], row["name"]
        else:
            assert schema_ok == (not refused[row["name"]]), row["name"]  # schema against the S19 reference
    assert by_schema + len(CROSS_FIELD_ONLY) == sum(refused.values()) >= 60


@pytest.mark.parametrize("mutate", [
    lambda d: d["case_intake"]["prior_tests"][0].update(method="free text"),
    lambda d: d["case_intake"].update(patient_name="x"),
    lambda d: d.update(note="x"),
    lambda d: d["case_intake"].update(f1_case_ref="has space 1234"),
    lambda d: d["case_intake"].update(intake_year="2026-12-23"),
    lambda d: d["case_intake"].update(prior_tests_status="NONE_DONE"),
    lambda d: d["case_intake"].update(prior_variants_status="LISTED"),
    lambda d: d["case_intake"]["prior_tests"][0].update(data_available=["VCF", "VCF"]),
    lambda d: d["case_spec"].update(present_phenotypes=["seizure"]),
    lambda d: d["case_spec"].update(variants=["chr1:100000001:A:G"]),
    lambda d: d.update(file_type="other"),
    lambda d: d.update(_label="Jane Roe"),
    lambda d: d["provenance"].update(operator="x"),
    lambda d: d.pop("case_intake"),
], ids=["free_text_method", "extra_key_intake", "extra_key_file", "reference_with_space", "date_in_year", "status_without_list", "list_without_rows",
        "repeated_data_kind", "term_not_an_id", "variant_not_hgvs", "other_file_type", "label_not_synthetic", "extra_provenance", "missing_intake"])
def test_the_schema_rejects_free_text_and_contradictions(validator, mutate):
    data = json.loads((FIX / "golden_complete.synthetic.json").read_text())
    mutate(data)
    assert list(validator.iter_errors(data))


def test_a_variant_needs_one_identifier(validator):
    data = json.loads((FIX / "golden_incomplete.synthetic.json").read_text())
    data["case_intake"]["prior_variants"][0].update(gene=None, hgvs_c=None)
    assert list(validator.iter_errors(data))


def test_the_schema_agrees_with_the_s19_reference_schema(schema, reference):
    """Same properties, enumerations, patterns, limits and required keys as the pydantic-generated S19 schema; only the documented additions differ."""
    defs = schema["$defs"]
    for name in ("FamilySummary", "PhenotypingInfo", "PriorTest", "PriorVariant", "SampleAvailability"):
        mine, theirs = copy.deepcopy(defs[name]), copy.deepcopy(reference["$defs"][name])
        mine.pop("anyOf", None)  # an addition: a prior variant needs a gene, a genomic change or a coding change
        mine.get("properties", {}).get("data_available", {}).pop("uniqueItems", None)  # an addition: a kind of data is listed once
        assert strip_titles(mine) == strip_titles(theirs), name
    intake = copy.deepcopy(defs["CaseIntake"])
    for key in ("allOf", "description"):  # additions: a status is LISTED exactly when its list has rows
        intake.pop(key)
    assert strip_titles(intake) == strip_titles({k: v for k, v in reference.items() if k != "$defs"})


def test_enumerations_patterns_and_limits_match_the_js_module(node, tmp_path, schema):
    out = run_node(node, tmp_path, {"kind": "call", "calls": [{"get": "VALUES"}, {"get": "PATTERNS"}, {"get": "LIMITS"}]})
    values, patterns, limits = out
    d = schema["$defs"]
    pt, pv, fam, sam = (d[k]["properties"] for k in ("PriorTest", "PriorVariant", "FamilySummary", "SampleAvailability"))
    ci, ph = d["CaseIntake"]["properties"], d["PhenotypingInfo"]["properties"]
    spec = d["CaseSpecLite"]["properties"]
    for name in ("method", "analysis_scope", "gene_count", "setting", "result", "genome_build", "design", "reanalysis", "coverage"):
        assert set(values[name]) == set(pt[name]["enum"]), name
    assert set(values["data_available"]) == set(pt["data_available"]["items"]["enum"])
    pairs = (("reported_class", "reported_class"), ("zygosity", "zygosity"), ("origin", "origin"), ("pv_assembly", "assembly"),
             ("moi", "reported_gene_moi"), ("lab_fit", "lab_phenotype_fit"))
    for name, key in pairs:
        assert set(values[name]) == set(pv[key]["enum"]), name
    for name in ("parents_available", "affected_relatives", "pedigree"):
        assert set(values[name]) == set(fam[name]["enum"]), name
    assert set(values["tri"]) == set(fam["parental_consanguinity"]["enum"])
    assert all(set(sam[key]["enum"]) == set(values["tri"]) for key in sam)
    for name in ("f1_gate", "prior_tests_status", "prior_variants_status", "ancestry_status"):
        assert set(values[name]) == set(ci[name]["enum"]), name
    assert set(values["pheno_source"]) == set(ph["source"]["enum"])
    assert set(values["inheritance"]) == set(spec["inheritance"]["enum"]) and set(values["sex"]) == set(spec["sex"]["enum"])
    assert {v for v in values["assembly"] if v} == set(spec["assembly"]["anyOf"][0]["enum"])
    hpo_patterns = {spec["present_phenotypes"]["items"]["pattern"], spec["absent_phenotypes"]["items"]["pattern"], spec["onset_hpo"]["anyOf"][0]["pattern"]}
    assert hpo_patterns == {patterns["hpo"]}
    assert patterns["hgvs_g"] == spec["variants"]["items"]["pattern"] == pv["hgvs_g"]["anyOf"][0]["pattern"]
    assert patterns["hgvs_c"] == pv["hgvs_c"]["anyOf"][0]["pattern"] and patterns["gene"] == pv["gene"]["anyOf"][0]["pattern"]
    assert patterns["case_ref"] == ci["f1_case_ref"]["pattern"] and patterns["test_id"] == pt["test_id"]["pattern"] == pv["test_id"]["pattern"]
    assert patterns["variant_id"] == pv["variant_id"]["pattern"]
    assert limits["present"] == spec["present_phenotypes"]["maxItems"] and limits["absent"] == spec["absent_phenotypes"]["maxItems"]
    assert limits["variants"] == spec["variants"]["maxItems"] and limits["tests"] == ci["prior_tests"]["maxItems"]
    assert limits["prior_variants"] == ci["prior_variants"]["maxItems"] and limits["data_kinds"] == pt["data_available"]["maxItems"]
    assert (limits["file_chars"] > 0) and ci["intake_year"]["minimum"] == 2000 and pt["report_year"]["anyOf"][0]["minimum"] == 1990


def strip_titles(node):
    """Drop pydantic's generated titles so that only the constraints are compared."""
    if isinstance(node, dict):
        return {k: strip_titles(v) for k, v in node.items() if k != "title"}
    if isinstance(node, list):
        return [strip_titles(v) for v in node]
    return node
