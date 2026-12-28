"""R15-01 pins for `genoarch_schema.case` (task IMP101, row PIN15-schema-003, and the excluded-term boundary beside row PIN15-schema-002).
SYNTHETIC, not a real person.

The only data are made-up field names such as `zz_street_zz` and made-up HPO ids on the smallest synthetic case; no value is a person's data.
"""
import pytest
from genoarch_schema.case import IDENTIFIER_KEY_STEMS, CaseSpec, find_identifier_keys
from pydantic import ValidationError

from ._fixtures import error_types, minimal_case

# The 17 stems of the table in case.py. `CASE_SPEC_RULES["CS-12"]` names the kinds of field (name, email, phone, address, date of birth, national
# or record number); the exact stems are the code's own choice, so this list pins the current table and nothing more.
STEMS = (
    "name", "email", "phone", "mobile", "address", "street", "postcode", "zipcode", "dob", "birth", "ssn", "mrn", "nhs", "passport", "nationalid",
    "patientid", "contact",
)


def test_this_file_has_a_case_for_every_stem_of_the_table():
    """Direct pin, no seam: the test only copies the value, so it can fail for no other reason. The table is the code's own choice (the rule text
    names kinds of field, not stems): a stem added to or removed from `IDENTIFIER_KEY_STEMS` must be added here or removed here on purpose, as an
    owner decision and not as a bug fix."""
    assert set(IDENTIFIER_KEY_STEMS) == set(STEMS) and len(IDENTIFIER_KEY_STEMS) == len(STEMS)


@pytest.mark.parametrize("stem", STEMS)
def test_a_field_name_that_carries_the_stem_is_an_identifier_name_and_breaks_cs_12(stem):
    """Each stem decides one thing: a field name that contains it (ignoring case and separators) is read as a name that asks for personal data, so
    `CaseSpec` refuses it as CS-12 (`CASE_SPEC_RULES`; the README conventions say the same in words). The field name built here holds that one stem
    only, so dropping or changing the stem lets the name through the screen and the model reports `extra_forbidden` instead. No source lists the
    stems: the test pins the current table, and a change is an owner or spec decision, not a bug."""
    field = f"zz_{stem}_zz"
    assert find_identifier_keys({field: "x"}) == [stem]
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(**{field: "x"}))
    assert error_types(caught.value) == ["CS-12"]


def test_120_excluded_terms_are_accepted_and_121_are_refused_as_cs_09():
    """The cap on excluded terms decides where CS-09 stops a case: 120 excluded terms pass and 121 do not (README, Rules table: term caps of 60 present
    and 120 excluded; its UNVERIFIED list calls any raise of the cap the owner's decision). The old suite meets the value only through the CS-09
    wording and the committed schema file, never at the boundary, so this pins the boundary itself. A change is an owner decision, not a bug."""
    excluded = [{"hpo_id": f"HP:{n:07d}", "status": "excluded"} for n in range(1, 122)]
    assert len(CaseSpec.model_validate(minimal_case(phenotype_terms=excluded[:120])).absent_phenotypes) == 120
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(phenotype_terms=excluded))
    assert error_types(caught.value) == ["CS-09"]
