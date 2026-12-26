"""R15 pins (IMP104, tranche A) for three checks of the rule table loader: the code lists, the named sets and the extra case properties.

PIN15-intake-026 (EXTRA_PROPERTIES), -027 (MODEL_LITERALS) and -028 (SCHEMA_SETS).

The loader refuses a table whose code lists differ from the shipped models' literals (MODEL_LITERALS), whose named sets differ from the schema package's
constants (SCHEMA_SETS), and it types two properties of the case that the engine adds to the case view (EXTRA_PROPERTIES). The module text of `table.py`
states the aim (a table cannot drift from the shipped models); the entries are the package's own list of what is compared, so each test pins one entry at
the seam `compile_table`, and a change of the list is a spec or owner decision. Found by flips: dropping the `basis` code list, dropping the
RAW_DATA_KINDS set and dropping `absent_phenotypes` left the old suite green (the existing tests touch one code list and one set).
"""
import copy

import pytest
from genoarch_intake.table import MODEL_LITERALS, SCHEMA_SETS, TableError, compile_table, default_table

CODE_KEYS = ["status", "severity", "verdict", "priority", "abstention", "flag", "rerun_reason", "restart_stage", "elapsed_class", "basis"]
SET_NAMES = ["SEQ_METHODS", "EXOME_GENOME_METHODS", "NEEDS_BUILD_METHODS", "RAW_DATA_KINDS"]


@pytest.fixture()
def raw():
    """A deep copy of the shipped table as parsed YAML, free to mutate."""
    return copy.deepcopy(dict(default_table().raw))


def problems(raw):
    with pytest.raises(TableError) as caught:
        compile_table(raw)
    return " | ".join(caught.value.problems)


def test_the_code_lists_that_are_compared_with_the_models_are_the_ten_current_ones():
    """MODEL_LITERALS (PIN15-intake-027): the ten code lists compared with the shipped models; the module text states the aim, not the names."""
    assert list(MODEL_LITERALS) == CODE_KEYS


@pytest.mark.parametrize("key", CODE_KEYS)
def test_a_code_list_with_an_extra_code_is_refused_whichever_list_it_is(raw, key):
    """MODEL_LITERALS (PIN15-intake-027): an extra code in any of the ten lists is refused (it differs from the models); the list is the package's own."""
    raw["codes"][key].append("ZZ_NOT_A_CODE")
    assert f"codes.{key}: differs from the shipped models" in problems(raw)


def test_the_named_sets_that_are_compared_with_the_schema_package_are_the_four_current_ones():
    """SCHEMA_SETS (PIN15-intake-028): the four named sets compared with the schema package's constants; the module text states the aim, not the names."""
    assert list(SCHEMA_SETS) == SET_NAMES


@pytest.mark.parametrize("name", SET_NAMES)
def test_a_named_set_that_lost_a_member_is_refused_whichever_set_it_is(raw, name):
    """SCHEMA_SETS (PIN15-intake-028): a lost member in any of the four sets differs from the schema package and is refused; the list is the package's own."""
    raw["sets"][name].pop()
    assert f"sets.{name}: differs from the schema package" in problems(raw)


@pytest.mark.parametrize("field", ["present_phenotypes", "absent_phenotypes"])
def test_a_rule_may_read_each_of_the_two_extra_case_properties_as_a_list(raw, field):
    """The two lists are not model fields of the case; the loader types them as lists of text so that a rule can take their length."""
    next(r for r in raw["rules"] if r["id"] == "R05")["outcomes"][0]["when"] = f"len(case.{field}) > 100"
    assert compile_table(raw).rule("R05") is not None
