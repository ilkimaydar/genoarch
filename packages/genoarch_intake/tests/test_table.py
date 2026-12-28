"""The rule table loader: the shipped table is valid, and each kind of mistake in a table is refused with a message that says where."""
import copy

import pytest
from genoarch_intake.table import DEFAULT_TABLE_PATH, TableError, compile_table, default_table, load_table, load_yaml_text
from genoarch_schema.case import EXOME_GENOME_METHODS, NEEDS_BUILD_METHODS, RAW_DATA_KINDS, SEQ_METHODS
from genoarch_schema.intake import INTAKE_RULES, RULES, RULESET_VERSION


@pytest.fixture()
def raw():
    """A deep copy of the shipped table as parsed YAML, free to mutate."""
    return copy.deepcopy(dict(default_table().raw))


def rule(raw, rule_id):
    return next(r for r in raw["rules"] if r["id"] == rule_id)


def refused(raw, *fragments):
    with pytest.raises(TableError) as caught:
        compile_table(raw)
    text = " | ".join(caught.value.problems)
    for fragment in fragments:
        assert fragment in text, f"{fragment!r} not in {text}"
    return caught.value


# ---- the shipped table ----------------------------------------------------------------------------------------------------------
def test_the_shipped_table_loads_and_has_every_rule():
    table = default_table()
    assert set(table.rules) == set(RULES)
    assert table.ruleset_version == RULESET_VERSION
    assert table.profile == "s19-reference"
    assert load_table().digest == table.digest == load_table(DEFAULT_TABLE_PATH).digest


def test_plan_order_is_the_reference_evaluation_order():
    assert default_table().rule_ids() == [
        "R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11", "R20", "R12", "R13", "R14", "R15", "R16", "R17", "R18", "R19",
    ]


def test_every_rule_row_equals_the_shipped_models_rules():
    for rule_id, (code, severity, consumers, ask, effect) in RULES.items():
        row = default_table().rule(rule_id)
        assert (row.code, row.severity, list(row.consumers), row.ask, row.effect) == (code, severity, consumers, ask, effect)


def test_named_sets_equal_the_schema_package_constants():
    sets = default_table().sets
    assert sets["SEQ_METHODS"] == SEQ_METHODS
    assert sets["EXOME_GENOME_METHODS"] == EXOME_GENOME_METHODS
    assert sets["NEEDS_BUILD_METHODS"] == NEEDS_BUILD_METHODS
    assert sets["RAW_DATA_KINDS"] == RAW_DATA_KINDS


def test_schema_rule_ids_are_the_shipped_ones():
    assert set(default_table().schema_rules["intake"]) == set(INTAKE_RULES)
    assert len(default_table().schema_rules["case_spec"]) == 12


def test_the_table_names_42_checks_worth_of_rows():
    """20 rules, 3 intake validation rules, 12 case validation rules, 1 refusal, 3 flags, 4 rerun reasons and 3 priorities: the S19 check families."""
    table = default_table()
    assert len(table.rules) == 20
    assert len(table.schema_rules["intake"]) + len(table.schema_rules["case_spec"]) == 15
    assert len(table.refusals) == 1
    assert len(table.prior_variants.flags) == 3 and len(table.ledger.rerun) == 4 and len(table.prior_variants.priority) == 3


def test_every_rule_has_resolves_with_text_and_declared_config():
    for row in default_table().rules.values():
        assert 10 <= len(row.resolves_with) <= 300
        assert "@" not in row.resolves_with
    assert default_table().rule("R04").config == ("min_present_terms",)
    assert default_table().rule("R06").config == ("review_stale_after_years",)
    assert default_table().rule("R01").config == ()


def test_resolves_with_uses_the_outcome_specific_text_when_there_is_one():
    table = default_table()
    assert "genome assembly" in table.resolves_with("R13", "PRIOR_VARIANT_ASSEMBLY_UNKNOWN")
    assert "origin and zygosity" in table.resolves_with("R13", "PRIOR_VARIANT_DETAIL_GAP")
    assert table.resolves_with("R13") == table.rule("R13").resolves_with
    assert table.resolves_with("R05", "ANY_CODE") == table.rule("R05").resolves_with


def test_digest_changes_with_the_content(raw):
    changed = copy.deepcopy(raw)
    rule(changed, "R05")["effect"] = "onset-based filters and priors are skipped!"
    refused(changed, "differs from genoarch_schema.intake.RULES")
    reworded = copy.deepcopy(raw)
    rule(reworded, "R05")["resolves_with"] = "Give the onset class."
    assert compile_table(reworded).digest != default_table().digest


# ---- YAML ---------------------------------------------------------------------------------------------------------------------
def test_yaml_with_a_duplicate_key_is_refused():
    with pytest.raises(TableError, match="duplicate key"):
        load_yaml_text("a: 1\nb: 2\na: 3\n")


def test_yaml_syntax_error_is_a_table_error():
    with pytest.raises(TableError, match="yaml"):
        load_yaml_text("a: [1, 2\n")


def test_yaml_does_not_construct_python_objects():
    with pytest.raises(TableError):
        load_yaml_text("a: !!python/object/apply:os.getcwd []\n")


def test_a_table_that_is_not_a_mapping_is_refused():
    with pytest.raises(TableError, match="mapping"):
        compile_table([1, 2])


def test_an_unknown_key_is_refused(raw):
    rule(raw, "R05")["colour"] = "red"
    refused(raw, "colour")


def test_a_missing_key_is_refused(raw):
    del rule(raw, "R05")["effect"]
    refused(raw, "effect")


# ---- rules ----------------------------------------------------------------------------------------------------------------------
def test_repeated_rule_id_is_refused(raw):
    raw["rules"].append(copy.deepcopy(rule(raw, "R05")))
    refused(raw, "rules.R05: repeated rule id")


def test_a_rule_missing_from_the_table_is_refused(raw):
    raw["rules"] = [r for r in raw["rules"] if r["id"] != "R20"]
    raw["plan"][1]["rules"].remove("R20")
    refused(raw, "rules of the shipped models missing from the table: ['R20']")


def test_a_rule_that_the_shipped_models_do_not_have_is_refused(raw):
    extra = copy.deepcopy(rule(raw, "R05"))
    extra["id"] = "R21"
    raw["rules"].append(extra)
    raw["plan"][0]["rules"].append("R21")
    refused(raw, "rules.R21: no such rule in the shipped models")


@pytest.mark.parametrize(
    ("field", "value"),
    [("code", "SOMETHING_ELSE"), ("severity", "BLOCKING"), ("ask", "ASK_OTHER"), ("effect", "different effect"), ("consumers", ["S01"])],
)
def test_a_rule_row_that_differs_from_the_shipped_models_is_refused(raw, field, value):
    rule(raw, "R05")[field] = value
    refused(raw, "rules.R05")


def test_a_code_outside_the_code_list_is_refused(raw):
    rule(raw, "R05")["outcomes"][0]["code"] = "NOT_A_LISTED_CODE"
    refused(raw, "code 'NOT_A_LISTED_CODE' is not in the code list")


def test_a_status_outside_the_code_list_is_refused(raw):
    rule(raw, "R05")["outcomes"][0]["status"] = "PARTLY"
    refused(raw, "status 'PARTLY' is not in the code list")


def test_a_severity_override_outside_the_code_list_is_refused(raw):
    rule(raw, "R13")["outcomes"][0]["severity"] = "SEVERE"
    refused(raw, "severity 'SEVERE' is not in the code list")


def test_a_blocking_rule_needs_an_abstention_code(raw):
    del rule(raw, "R02")["abstention_code"]
    refused(raw, "a BLOCKING rule needs an abstention_code")


def test_only_a_blocking_rule_has_an_abstention_code(raw):
    rule(raw, "R05")["abstention_code"] = "HOLD_SCHEMA"
    refused(raw, "only a BLOCKING rule has an abstention_code")


def test_an_abstention_code_outside_the_list_is_refused(raw):
    rule(raw, "R02")["abstention_code"] = "HOLD_EVERYTHING"
    refused(raw, "abstention_code 'HOLD_EVERYTHING' is not in the code list")


def test_the_last_outcome_must_be_the_default(raw):
    rule(raw, "R05")["outcomes"].pop()
    refused(raw, "the last outcome, and only the last, has no 'when'")


def test_only_the_last_outcome_may_be_the_default(raw):
    del rule(raw, "R06")["outcomes"][0]["when"]
    refused(raw, "rules.R06.outcomes[0]")


def test_resolves_with_must_be_present_and_short(raw):
    rule(raw, "R05")["resolves_with"] = " "
    refused(raw, "resolves_with is 1 to 300 characters")


def test_texts_must_not_carry_an_address_or_a_link(raw):
    rule(raw, "R05")["resolves_with"] = "Write to someone" + chr(64) + "example.org about the onset."
    refused(raw, "must not contain an address or a link")
    other = copy.deepcopy(raw)
    rule(other, "R05")["resolves_with"] = "See https://example.org for the onset classes."
    refused(other, "must not contain an address or a link")


# ---- expressions ------------------------------------------------------------------------------------------------------------------
def test_an_expression_that_does_not_parse_is_refused(raw):
    rule(raw, "R05")["outcomes"][0]["when"] = "case.onset_hpo =="
    refused(raw, "rules.R05.outcomes[0].when: expression does not parse")


def test_a_field_that_does_not_exist_on_the_case_is_refused(raw):
    rule(raw, "R05")["outcomes"][0]["when"] = "case.onset_class == null"
    refused(raw, "no field 'onset_class' on CaseSpec")


def test_a_field_that_does_not_exist_on_the_intake_is_refused(raw):
    rule(raw, "R14")["outcomes"][0]["when"] = 'intake.family.parent_available == "UNKNOWN"'
    refused(raw, "no field 'parent_available' on FamilySummary")


def test_a_field_that_does_not_exist_on_a_test_is_refused(raw):
    rule(raw, "R08")["outcomes"][0]["when"] = "test.year == null"
    refused(raw, "no field 'year' on PriorTest")


def test_a_field_that_does_not_exist_on_a_prior_variant_is_refused(raw):
    rule(raw, "R13")["outcomes"][1]["when"] = 'pv.origins == "UNKNOWN"'
    refused(raw, "no field 'origins' on PriorVariant")


def test_a_configuration_constant_that_does_not_exist_is_refused(raw):
    rule(raw, "R04")["outcomes"][0]["when"] = "n_present > 0 and n_present < config.min_terms"
    refused(raw, "no configuration constant 'min_terms'")


def test_a_name_that_is_not_defined_is_refused(raw):
    rule(raw, "R05")["outcomes"][0]["when"] = "onset_known == false"
    refused(raw, "unknown name 'onset_known'")


def test_a_name_defined_only_in_another_scope_is_refused(raw):
    rule(raw, "R05")["outcomes"][0]["when"] = "has_raw"
    refused(raw, "unknown name 'has_raw'")


def test_an_enumerated_field_compared_with_a_value_it_cannot_have_is_refused(raw):
    rule(raw, "R14")["outcomes"][0]["when"] = 'intake.family.parents_available == "UNSURE"'
    refused(raw, "'UNSURE' is not an allowed value of the field")


def test_a_membership_list_with_a_value_the_field_cannot_have_is_refused(raw):
    rule(raw, "R09")["outcomes"][0]["when"] = 'test.method not in ["EXOME", "WGS"]'
    refused(raw, "'WGS' is not an allowed value")


def test_a_named_set_with_a_value_the_field_cannot_have_is_refused(raw):
    raw["sets"]["PARENTS_PRESENT"].append("BOTHH")
    refused(raw, "the set holds values that the field does not allow: ['BOTHH']")


def test_a_literal_checked_against_a_list_field_is_refused(raw):
    rule(raw, "R20")["outcomes"][0]["when"] = '"REPORT_ON_FIL" in test.data_available'
    refused(raw, "'REPORT_ON_FIL' is not an allowed value")


def test_a_set_that_differs_from_the_schema_package_is_refused(raw):
    raw["sets"]["SEQ_METHODS"].remove("EXOME")
    refused(raw, "sets.SEQ_METHODS: differs from the schema package")


def test_a_macro_variable_that_hides_a_name_is_refused(raw):
    rule(raw, "R12")["vars"]["listed_tests"] = "map(intake.prior_variants, case, case.test_id)"
    refused(raw, "macro variable 'case' hides another name")


def test_arithmetic_on_a_text_field_is_refused(raw):
    rule(raw, "R05")["outcomes"][0]["when"] = "case.onset_hpo + 1 == 2"
    refused(raw, "'+' needs integers")


def test_each_is_only_for_case_rules(raw):
    rule(raw, "R08")["outcomes"][0]["each"] = "case.present_phenotypes"
    refused(raw, "'each' is for case-scope rules")


def test_each_must_be_a_list(raw):
    rule(raw, "R12")["outcomes"][1]["each"] = "n_present"
    refused(raw, "'each' must be a list")


def test_a_variable_name_must_be_new(raw):
    raw["vars"]["case"] = "1"
    refused(raw, "a variable name must be new")


# ---- configuration constants ----------------------------------------------------------------------------------------------------
def test_a_config_list_that_misses_a_constant_is_refused(raw):
    rule(raw, "R04")["config"] = []
    refused(raw, "config list [] differs from the constants the expressions use ['min_present_terms']")


def test_a_config_list_with_a_constant_that_is_not_used_is_refused(raw):
    rule(raw, "R05")["config"] = ["pre_acmg_year"]
    refused(raw, "rules.R05: config list ['pre_acmg_year'] differs")


def test_a_constant_used_through_a_variable_counts(raw):
    raw["vars"]["limit"] = "config.min_present_terms"
    rule(raw, "R05")["outcomes"][0]["when"] = "limit > 1 and case.onset_hpo == null"
    refused(raw, "rules.R05: config list [] differs from the constants the expressions use ['min_present_terms']")


# ---- plan, scopes, code lists, sections ------------------------------------------------------------------------------------------
def test_a_rule_that_is_not_in_the_plan_is_refused(raw):
    raw["plan"][-1]["rules"].remove("R19")
    refused(raw, "rules not in the plan: ['R19']")


def test_a_rule_planned_twice_is_refused(raw):
    raw["plan"][-1]["rules"].append("R05")
    refused(raw, "rules planned more than once: ['R05']")


def test_a_rule_in_a_group_of_another_scope_is_refused(raw):
    raw["plan"][0]["rules"].append("R08")
    raw["plan"][1]["rules"].remove("R08")
    refused(raw, "rule R08 has scope 'test' but sits in a 'case' group")


def test_an_unknown_scope_is_refused(raw):
    rule(raw, "R08")["scope"] = "family"
    refused(raw, "unknown scope 'family'")


def test_a_case_scope_with_an_over_is_refused(raw):
    raw["scopes"]["case"] = {"over": "case.prior_tests"}
    refused(raw, "the case scope runs once")


def test_a_code_list_that_differs_from_the_models_is_refused(raw):
    raw["codes"]["abstention"].remove("HOLD_SCHEMA")
    refused(raw, "codes.abstention: differs from the shipped models")


def test_a_missing_item_code_is_refused(raw):
    raw["codes"]["item"].remove("ONSET_UNKNOWN")
    refused(raw, "missing rule codes of the shipped models: ['ONSET_UNKNOWN']")


def test_a_repeated_code_is_refused(raw):
    raw["codes"]["flag"].append("LAB_PHENOTYPE_MISFIT")
    refused(raw, "codes.flag: repeated code")


def test_the_ruleset_version_must_match_the_schema_package(raw):
    raw["ruleset_version"] = "S19-rules-9.9"
    refused(raw, f"the schema package says {RULESET_VERSION}")


def test_the_format_and_profile_are_checked(raw):
    raw["format"] = "something-else"
    raw["profile"] = "other"
    refused(raw, "expected genoarch-intake-rule-table/1", "only the s19-reference profile is defined")


def test_schema_rule_ids_must_match_the_models(raw):
    raw["schema_rules"]["intake"].remove("IN-03")
    refused(raw, "schema_rules.intake: differs from INTAKE_RULES")
    other = copy.deepcopy(dict(default_table().raw))
    other["schema_rules"]["case_spec"].append("CS-99")
    refused(other, "schema_rules.case_spec: differs from CASE_SPEC_RULES")


def test_the_verdict_list_needs_a_default_and_every_verdict(raw):
    raw["verdict"][-1]["when_missing_severity"] = "ADVISORY"
    refused(raw, "the last entry, and only the last, has no when_missing_severity")


def test_the_verdict_list_must_use_each_verdict_once(raw):
    raw["verdict"][1]["verdict"] = "HOLD"
    refused(raw, "every verdict must appear exactly once")


def test_requests_need_a_priority_per_severity(raw):
    del raw["requests"]["priority_by_severity"]["ADVISORY"]
    refused(raw, "needs one priority per severity")


def test_ledger_values_must_be_listed(raw):
    raw["ledger"]["elapsed_class"][0]["value"] = "LONG_AGO"
    refused(raw, "value 'LONG_AGO' is not in the code list")


def test_a_ledger_rerun_reason_must_be_listed_once(raw):
    raw["ledger"]["rerun"][1]["reason"] = "ELAPSED_OVER_1Y"
    refused(raw, "a reason is listed twice")


def test_every_flag_needs_a_condition(raw):
    raw["prior_variants"]["flags"].pop()
    refused(raw, "every flag of the code list needs a condition")


def test_a_refusal_path_must_contain_its_index(raw):
    raw["refusals"][0]["path"] = "prior_variants.test_id"
    refused(raw, "the path must contain {i}")


def test_a_refusal_code_must_be_an_abstention_code(raw):
    raw["refusals"][0]["code"] = "HOLD_NOTHING"
    refused(raw, "code 'HOLD_NOTHING' is not in the code list")


def test_several_problems_are_reported_together(raw):
    rule(raw, "R05")["outcomes"][0]["when"] = "case.nothing == null"
    rule(raw, "R14")["outcomes"][0]["when"] = "intake.nothing == null"
    error = refused(raw, "no field 'nothing' on CaseSpec", "no field 'nothing' on CaseIntake")
    assert len(error.problems) >= 2
    assert "problem(s) in the rule table" in str(error)
