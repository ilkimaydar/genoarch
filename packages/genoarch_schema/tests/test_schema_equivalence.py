"""The exported JSON Schema and the pydantic models agree on shape; the cross-field rules are the documented, tested exception."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest
from genoarch_schema import export
from genoarch_schema.case import CaseSpec
from genoarch_schema.export import (
    DEFAULT_DIR,
    DRAFT,
    RULE_CATALOGUE,
    RULE_IDS,
    SCHEMA_MODELS,
    check_json_schemas,
    export_json_schemas,
    json_schema,
    main,
    schema_text,
)
from genoarch_schema.stage import DeterminismClass, make_stage_result

from ._contracts import (
    ABSTENTION,
    DELETE,
    EXAMPLES,
    FAILED_RUN,
    GOV,
    HEX,
    PEDIGREE,
    PIN,
    STAGE_RESULT,
    STAGE_RUN,
    model_accepts,
    put,
    rule_ids_raised,
    schema_accepts,
)
from ._fixtures import FIXTURES, mutate
from ._triage_cases import BASE_CASE, V01

# ---- the files -------------------------------------------------------------------------------------------------------------


def test_there_is_one_schema_per_contract_model_and_each_is_valid_draft_2020_12():
    assert sorted(SCHEMA_MODELS) == [
        "Abstention", "CaseIntake", "CaseSpec", "GovernanceRecord", "ImportResult", "RunRecord", "RunRequest", "StageResult", "StageRun", "TriageResult",
    ]
    for name in SCHEMA_MODELS:
        schema = json_schema(name)
        assert schema["$schema"] == DRAFT and schema["title"] == name
        jsonschema.Draft202012Validator.check_schema(schema)


def test_the_committed_schema_files_equal_what_the_models_generate_now():
    assert check_json_schemas(DEFAULT_DIR) == []
    assert sorted(p.name for p in DEFAULT_DIR.glob("*.json")) == [f"{name}.schema.json" for name in sorted(SCHEMA_MODELS)]


def test_export_writes_byte_identical_files_twice(tmp_path):
    first = export_json_schemas(tmp_path)
    contents = {p.name: p.read_bytes() for p in first}
    second = export_json_schemas(tmp_path)
    assert [p.name for p in first] == [p.name for p in second] and {p.name: p.read_bytes() for p in second} == contents
    assert all(c.endswith(b"\n") and b"\r" not in c for c in contents.values())
    assert contents["CaseSpec.schema.json"] == (DEFAULT_DIR / "CaseSpec.schema.json").read_bytes()


def test_export_creates_the_folder_and_leaves_other_files_alone(tmp_path):
    target = tmp_path / "deep" / "schemas"
    (target).mkdir(parents=True)
    (target / "notes.txt").write_text("keep me", encoding="utf-8")
    export_json_schemas(target)
    assert (target / "notes.txt").read_text(encoding="utf-8") == "keep me" and len(list(target.glob("*.schema.json"))) == 10


def test_check_reports_a_missing_or_edited_file(tmp_path):
    export_json_schemas(tmp_path)
    (tmp_path / "Abstention.schema.json").unlink()
    (tmp_path / "RunRequest.schema.json").write_text("{}\n", encoding="utf-8")
    assert check_json_schemas(tmp_path) == ["Abstention.schema.json", "RunRequest.schema.json"]


def test_the_command_line_writes_checks_and_rejects_extra_arguments(tmp_path, capsys):
    assert main([str(tmp_path)]) == 0 and "wrote CaseSpec.schema.json" in capsys.readouterr().out
    assert main(["--check", str(tmp_path)]) == 0
    (tmp_path / "StageRun.schema.json").write_text("{}\n", encoding="utf-8")
    assert main(["--check", str(tmp_path)]) == 1 and "stale or missing: StageRun.schema.json" in capsys.readouterr().out
    assert main(["one", "two"]) == 2


def test_the_command_line_without_a_directory_uses_the_source_checkout_folder_and_refuses_outside_one(tmp_path, monkeypatch, capsys):
    assert main(["--check"]) == 0
    monkeypatch.setattr(export, "DEFAULT_DIR", tmp_path / "schemas")
    assert main([]) == 2 and not (tmp_path / "schemas").exists() and "not a source checkout" in capsys.readouterr().err


def test_schema_text_is_sorted_two_space_json_with_one_trailing_newline():
    text = schema_text("RunRequest")
    assert text.endswith("}\n") and not text.endswith("\n\n") and '\n  "' in text
    assert json.loads(text) == json_schema("RunRequest") and text == json.dumps(json.loads(text), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def test_each_schema_lists_exactly_the_cross_field_rules_its_model_can_break():
    for name in SCHEMA_MODELS:
        listed = json_schema(name).get("x-genoarch-rules", {})
        assert listed == {rule_id: RULE_CATALOGUE[rule_id] for rule_id in RULE_IDS[name]}, name
    assert set(json_schema("CaseSpec")["x-genoarch-rules"]) == {f"CS-{n:02d}" for n in range(1, 13)}
    assert set(json_schema("CaseIntake")["x-genoarch-rules"]) == {"IN-01", "IN-02", "IN-03"}
    assert "INV-17" in json_schema("GovernanceRecord")["x-genoarch-rules"] and "RN-11" in json_schema("RunRecord")["x-genoarch-rules"]
    assert "ST-03" in json_schema("StageResult")["x-genoarch-rules"] and "PH-01" in json_schema("ImportResult")["x-genoarch-rules"]
    assert "x-genoarch-rules" not in json_schema("TriageResult") and "x-genoarch-rules" not in json_schema("RunRequest")


def test_every_rule_in_the_catalogue_is_listed_by_some_model_and_every_listed_rule_exists():
    listed = {rule_id for ids in RULE_IDS.values() for rule_id in ids}
    assert listed == set(RULE_CATALOGUE) and set(RULE_IDS) == set(SCHEMA_MODELS)


def test_no_schema_names_a_network_location_or_a_credential():
    text = "".join(schema_text(name) for name in SCHEMA_MODELS)
    assert "http://" not in text and "https://" not in text.replace(DRAFT, "")


def test_the_package_and_the_exporter_import_and_run_without_jsonschema():
    """jsonschema is a test and tooling dependency only: the exporter must run with the import blocked."""
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); sys.modules['jsonschema'] = None; "
        "from genoarch_schema.export import schema_text; assert schema_text('Abstention').startswith('{')"
    )
    package_root = str(Path(__file__).resolve().parent.parent)
    done = subprocess.run([sys.executable, "-I", "-c", code, package_root], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-400:]


# ---- valid examples --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(SCHEMA_MODELS))
def test_a_valid_example_is_accepted_by_the_model_and_the_schema(name):
    assert model_accepts(name, EXAMPLES[name]) and schema_accepts(name, EXAMPLES[name])


@pytest.mark.parametrize("name", sorted(SCHEMA_MODELS))
def test_what_a_model_dumps_satisfies_its_own_schema_including_defaults_and_aliases(name):
    dumped = SCHEMA_MODELS[name].model_validate(EXAMPLES[name]).model_dump(mode="json", by_alias=True)
    assert schema_accepts(name, dumped)
    assert SCHEMA_MODELS[name].model_validate(dumped) == SCHEMA_MODELS[name].model_validate(EXAMPLES[name])


def test_a_stage_result_built_by_the_helper_satisfies_its_schema():
    result = make_stage_result("phenotype_rank", "1.0.0", {"n": 1}, DeterminismClass.EXACT, payload={"a": [1, 2.5, None, "x"]})
    assert schema_accepts("StageResult", result.model_dump(mode="json", by_alias=True))


def test_the_five_synthetic_cgr_records_and_a_minimal_case_satisfy_the_schemas():
    for path in sorted((FIXTURES / "sf1_cgr").glob("*.json")):
        assert schema_accepts("GovernanceRecord", json.loads(path.read_text(encoding="utf-8")))
    assert schema_accepts("CaseSpec", {"case_id": "case_synth00001", "created_year": 2026, "requested_stages": ["phenotype_rank"]})


# ---- shape-level changes: the model and the schema both reject --------------------------------------------------------------

SHAPE_CASES = [
    ("CaseSpec", "case_id", "Case_synth00001"), ("CaseSpec", "case_id", 5), ("CaseSpec", "case_id", DELETE), ("CaseSpec", "created_year", "2026"),
    ("CaseSpec", "created_year", 1999), ("CaseSpec", "created_year", 2101), ("CaseSpec", "created_year", True), ("CaseSpec", "schema_version", "1.0"),
    ("CaseSpec", "extra", 1), ("CaseSpec", "patient_name", "x"), ("CaseSpec", "phenotype_terms.0.hpo_id", "HP:12"),
    ("CaseSpec", "phenotype_terms.0.status", "absent"), ("CaseSpec", "phenotype_terms.0.extra", 1), ("CaseSpec", "phenotype_terms", {}),
    ("CaseSpec", "onset_hpo", "HP:00032"), ("CaseSpec", "modifier_hpo", ["nope"]), ("CaseSpec", "sex", "X"), ("CaseSpec", "assembly", "hg38"),
    ("CaseSpec", "inheritance_models", ["dominant"]), ("CaseSpec", "variants.0.key", "chr1-5-A-G"), ("CaseSpec", "variants.0.calls", {"P": "het", "X9": "het"}),
    ("CaseSpec", "variants.0.calls", {"P": "maybe"}), ("CaseSpec", "variants", [{"key": "1-5-A-G"}] * 26), ("CaseSpec", "pedigree.0.id", "Alice"),
    ("CaseSpec", "pedigree.0.sex", "female"), ("CaseSpec", "prior_tests.0.method", "WES"), ("CaseSpec", "prior_tests.0.test_id", "T1"),
    ("CaseSpec", "prior_tests.0.report_year", "2024"), ("CaseSpec", "prior_tests.0.report_year", 1989), ("CaseSpec", "prior_tests.0.report_year", DELETE),
    ("CaseSpec", "prior_tests.0.data_available", ["VCF", "VCF"]), ("CaseSpec", "prior_tests.0.data_available", ["BAM"]),
    ("CaseSpec", "prior_tests_status", "SOME"), ("CaseSpec", "requested_stages", []), ("CaseSpec", "requested_stages", ["Phenotype Rank"]),
    ("CaseSpec", "engine_mode", "fast"), ("CaseSpec", "universe", ["HPO"]), ("CaseSpec", "knowledge_asof", "2026/12/23"), ("CaseSpec", "f1_case_ref", "short"),
    ("CaseIntake", "f1_gate", "MAYBE"), ("CaseIntake", "intake_year", 1999), ("CaseIntake", "intake_year", "2026"), ("CaseIntake", "extra", 1),
    ("CaseIntake", "phenotyping.source", "GUESS"), ("CaseIntake", "prior_variants.0.variant_id", "V1"), ("CaseIntake", "prior_variants.0.gene", "bad gene"),
    ("CaseIntake", "prior_variants.0.hgvs_g", "free text"), ("CaseIntake", "family.pedigree", "DRAWN"), ("CaseIntake", "samples.proband_dna", "Y"),
    ("CaseIntake", "ancestry_status", "SELF"), ("CaseIntake", "family", DELETE),
    ("GovernanceRecord", "schema_version", "cgr/2.0"), ("GovernanceRecord", "governance_id", "gov_X"), ("GovernanceRecord", "case_id", "case_UPPER0001"),
    ("GovernanceRecord", "record_version", 0), ("GovernanceRecord", "record_version", "1"), ("GovernanceRecord", "created_at", "2026-12-23"),
    ("GovernanceRecord", "status", "paused"), ("GovernanceRecord", "data_class", "C9"), ("GovernanceRecord", "controlled_access", "false"),
    ("GovernanceRecord", "retention.purge_after_days", 5000), ("GovernanceRecord", "extra", 1), ("GovernanceRecord", "audit", DELETE),
    ("TriageResult", "verdict", "MAYBE"), ("TriageResult", "extra", 1), ("TriageResult", "ruleset_version", 3),
    ("Abstention", "reason", "licence_forbids"), ("Abstention", "reason", "insufficient_credits"), ("Abstention", "detail", ""),
    ("Abstention", "detail", "x" * 301), ("Abstention", "detail", "two\nlines"), ("Abstention", "next_action", "try"),
    ("Abstention", "statistic", {"P": 1}), ("Abstention", "statistic", {"p": "high"}),
    ("Abstention", "resolves_with.0.action", "Buy"), ("Abstention", "resolves_with.0.quantity", -1), ("Abstention", "resolves_with.0.quantity", "3"),
    ("Abstention", "resolves_with.1.provider", "sk-abc"), ("Abstention", "resolves_with.0.id", "x"),
    ("StageResult", "version", "1.0"), ("StageResult", "input_hash", "sha256:" + HEX), ("StageResult", "output_hash", HEX.upper()),
    ("StageResult", "determinism_class", "random"), ("StageResult", "stage", DELETE), ("StageResult", "provenance.0.pin_id", 0),
    ("StageResult", "provenance.0.date_quality", "approx"), ("StageResult", "provenance.0.published_at", "2026-9-1"), ("StageResult", "extra", 1),
    ("RunRequest", "governance_id", "GOV_1"), ("RunRequest", "stages", []), ("RunRequest", "ceiling_credits", -1), ("RunRequest", "ceiling_credits", "120"),
    ("RunRequest", "byok", ["AlphaGenome"]), ("RunRequest", "byok_key", "YOUR_TOKEN_HERE"), ("RunRequest", "profile_hash", "sha256:" + HEX),
    ("StageRun", "status", "DONE"), ("StageRun", "attempt", -1), ("StageRun", "attempt", 100), ("StageRun", "attempt_group", "a b"),
    ("StageRun", "seed", 2**64), ("StageRun", "seed", -1), ("StageRun", "tolerance.rel", 0), ("StageRun", "tolerance.rel", 2),
    ("StageRun", "container", HEX), ("StageRun", "placement", "t4"), ("StageRun", "credits.settled", -0.5), ("StageRun", "credits", DELETE),
    ("StageRun", "engine_state_raw", "RUNNING"),
    ("RunRecord", "run_id", "df3125029a50"), ("RunRecord", "status", "PARTIALLY"), ("RunRecord", "environment", {"Python": "3"}),
    ("RunRecord", "environment", {"platform": "a/b"}), ("RunRecord", "stage_runs.0.failure.class", "oom"), ("RunRecord", "request.governance_id", "bad"),
    ("RunRecord", "resource_pins.0.sha256", "xyz"), ("RunRecord", "extra", 1),
    ("ImportResult", "report.profile", "other/1"), ("ImportResult", "report.hpo_terms_checked_against_release", True), ("ImportResult", "extra", 1),
    ("ImportResult", "case.case_id", "x"),
]


@pytest.mark.parametrize(("name", "path", "value"), SHAPE_CASES, ids=[f"{n}-{p}" for n, p, _ in SHAPE_CASES])
def test_a_shape_error_is_rejected_by_both_the_model_and_the_schema(name, path, value):
    data = put(EXAMPLES[name], path, value)
    assert not model_accepts(name, data), "the model accepted a shape error"
    assert not schema_accepts(name, data), "the schema accepted a shape error"


# ---- rule-level changes: the model rejects, the schema cannot ---------------------------------------------------------------

TERMS = BASE_CASE["phenotype_terms"]
RULE_CASES = [
    ("CaseSpec", "CS-01", {"phenotype_terms": TERMS + [{"hpo_id": TERMS[0]["hpo_id"], "status": "excluded"}]}),
    ("CaseSpec", "CS-02", {"pedigree": PEDIGREE[1:]}),
    ("CaseSpec", "CS-03", {"pedigree": [{**PEDIGREE[0], "father": "S1"}] + PEDIGREE[1:]}),
    ("CaseSpec", "CS-04", {"variants": [{"key": "1-100000001-A-G", "calls": {"F": "ref"}}]}),
    ("CaseSpec", "CS-05", {"variants": [{"key": "1-100000001-A-G", "calls": {"P": "het", "S1": "ref"}}]}),
    ("CaseSpec", "CS-06", {"variants": [{"key": "1-100000001-A-G"}, {"key": "1-100000001-A-G"}]}),
    ("CaseSpec", "CS-07", {"prior_tests_status": "NONE_DONE"}),
    ("CaseSpec", "CS-08", {"prior_tests": [BASE_CASE["prior_tests"][0], BASE_CASE["prior_tests"][0]]}),
    ("CaseSpec", "CS-09", {"phenotype_terms": [{"hpo_id": f"HP:{n:07d}", "status": "present"} for n in range(1, 62)]}),
    ("CaseSpec", "CS-10", {"pedigree": PEDIGREE + [PEDIGREE[1]]}),
    ("CaseSpec", "CS-11", {"case_id": "case_5551234567"}),
    ("CaseSpec", "CS-11", {"f1_case_ref": "NHS-0000000000"}),
    ("GovernanceRecord", "INV-01", {"data_class": "C0"}),
    ("GovernanceRecord", "INV-02", {"deid_method": "none"}),
    ("StageResult", "ST-03", {"payload": None}),
    ("StageResult", "ST-03", {"abstention": ABSTENTION}),
    ("StageResult", "ST-04", {"provenance": [PIN, PIN]}),
    ("Abstention", "ST-01", {"detail": "write to someone" + chr(64) + "example.invalid"}),
    ("StageResult", "ST-02", {"provenance": [{**PIN, "published_at": None}]}),
    ("StageRun", "RN-01", {"status": "ABSTAINED"}),
    ("StageRun", "RN-02", {"status": "DENIED"}),
    ("StageRun", "RN-03", {"failure": {"class": "timeout", "retryable": False}}),
    ("StageRun", "RN-04", {"output_hash": None}),
    ("StageRun", "RN-05", {"status": "FAILED", "failure": {"class": "timeout", "retryable": False}, "output_hash": None}),
    ("StageRun", "RN-06", {"tolerance": None}),
    ("StageRun", "RN-07", {"input_hash": None}),
    ("StageRun", "RN-08", {"attempt": 0}),
    ("RunRecord", "RN-09", {"stage_runs": [STAGE_RUN, STAGE_RUN]}),
    ("RunRecord", "RN-10", {"stage_runs": [{**FAILED_RUN, "status": "RUNNING", "failure": None, "attempt": 1, "credits": {"reserved": 1, "settled": 0}}]}),
    ("RunRecord", "RN-11", {"resource_pins": [PIN, PIN]}),
    ("ImportResult", "PH-01", {"refusal": None, "case": None}),
    ("ImportResult", "PH-01", {"report": None}),
    ("CaseIntake", "IN-01", {"prior_variants": [{**V01, "gene": None, "hgvs_g": None, "hgvs_c": None}]}),
    ("CaseIntake", "IN-02", {"prior_variants_status": "NONE_REPORTED"}),
    ("CaseIntake", "IN-02", {"prior_variants": []}),
    ("CaseIntake", "IN-03", {"prior_variants": [V01, dict(V01)]}),
]


@pytest.mark.parametrize(("name", "rule", "changes"), RULE_CASES, ids=[f"{n}-{r}-{i}" for i, (n, r, _) in enumerate(RULE_CASES)])
def test_a_rule_error_is_rejected_by_the_model_but_accepted_by_the_schema_which_lists_the_rule(name, rule, changes):
    data = {**copy.deepcopy(EXAMPLES[name]), **copy.deepcopy(changes)}
    assert rule in rule_ids_raised(name, data)
    assert schema_accepts(name, data), "a shape check unexpectedly caught a rule-level error"
    assert rule in json_schema(name)["x-genoarch-rules"]


def test_a_payload_with_a_nan_breaks_st_05_which_the_schema_lists_but_json_text_cannot_carry():
    data = {**STAGE_RESULT, "payload": {"x": float("nan")}}
    assert "ST-05" in rule_ids_raised("StageResult", data) and "ST-05" in json_schema("StageResult")["x-genoarch-rules"]
    with pytest.raises(ValueError):
        json.dumps(data, allow_nan=False)


def test_an_identifier_shaped_field_name_breaks_cs_12_and_the_schema_rejects_it_too_as_an_unknown_field():
    data = {**EXAMPLES["CaseSpec"], "patient_name": "x"}
    assert "CS-12" in rule_ids_raised("CaseSpec", data) and not schema_accepts("CaseSpec", data)
    assert "CS-12" in json_schema("CaseSpec")["x-genoarch-rules"]


def test_every_rule_outside_the_governance_invariants_has_a_case_in_this_file():
    covered = {rule for _, rule, _ in RULE_CASES if not rule.startswith("INV-")} | {"ST-05", "CS-12"}
    assert {rule for rule in RULE_CATALOGUE if not rule.startswith("INV-")} == covered


# ---- known differences -----------------------------------------------------------------------------------------------------


def test_known_difference_python_dollar_accepts_a_trailing_newline_but_the_model_does_not():
    data = put(EXAMPLES["CaseSpec"], "onset_hpo", "HP:0003593\n")
    assert not model_accepts("CaseSpec", data) and schema_accepts("CaseSpec", data)


def test_known_difference_json_schema_counts_an_integral_float_as_an_integer_but_the_model_does_not():
    data = put(EXAMPLES["CaseSpec"], "created_year", 2026.0)
    assert not model_accepts("CaseSpec", data) and schema_accepts("CaseSpec", data)


def test_known_difference_a_calendar_date_that_does_not_exist_passes_the_pattern_but_not_the_model():
    data = put(EXAMPLES["RunRequest"], "knowledge_asof", "2026-02-30")
    assert not model_accepts("RunRequest", data) and schema_accepts("RunRequest", data)


def test_known_difference_the_model_sorts_and_merges_lists_that_a_schema_leaves_as_given():
    data = put(EXAMPLES["CaseSpec"], "modifier_hpo", ["HP:0000002", "HP:0000001", "HP:0000001"])
    assert model_accepts("CaseSpec", data) and schema_accepts("CaseSpec", data)
    assert CaseSpec.model_validate(data).modifier_hpo == ["HP:0000001", "HP:0000002"]


def test_the_only_disagreements_in_a_scan_of_one_wrong_value_per_field_are_rules_the_schema_lists():
    """Every top-level field of every example, set to a value of another JSON type.

    The schema may never be stricter than the model; where it is looser, the model's error must be a rule id that the schema lists.
    """
    wrong_types = ("text", 7, 1.5, True, None, [], {})
    unexplained, explained = [], 0
    for name, example in EXAMPLES.items():
        listed = set(json_schema(name).get("x-genoarch-rules", {}))
        for field in example:
            for value in wrong_types:
                if example[field] == value and type(example[field]) is type(value):
                    continue
                data = {**copy.deepcopy(example), field: value}
                by_model, by_schema = model_accepts(name, data), schema_accepts(name, data)
                if by_model == by_schema:
                    continue
                raised = (rule_ids_raised(name, data) - {"cgr_invariant"}) if not by_model else set()
                if by_schema and raised and raised <= listed:
                    explained += 1
                else:
                    unexplained.append((name, field, repr(value)[:12]))
    assert unexplained == [], unexplained
    assert explained >= 10, "the scan no longer reaches the rule-level differences"


def test_mutate_helper_and_put_agree_on_nested_changes():
    assert put(GOV, "retention.class", "R0") == mutate(GOV, **{"retention.class": "R0"})
