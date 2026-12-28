"""R15 pin for the PII guard's list of refused field names (pii.py, PII_KEYS).

The README names five of the names as examples (email, dob, ssn, mrn, patient_name); the rest of the list is this package's own, so the test pins the
list as it is now: adding or dropping a name is an owner decision, not a bug. Inputs are invented (SYNTHETIC, not a real person).
"""

import pytest
from genoarch_dossier import pii
from genoarch_dossier.errors import PiiRefusal

# PIN15-dossier-019: the 29 names, copied from the source on purpose (no seam lists them any other way).
REFUSED_NAMES = [
    "email", "e_mail", "email_address", "phone", "telephone", "mobile", "phone_number", "ssn", "social_security_number", "dob", "date_of_birth",
    "birth_date", "birthdate", "birthday", "passport", "passport_number", "national_id", "nhs_number", "mrn", "medical_record_number", "patient_name",
    "first_name", "last_name", "surname", "full_name", "address", "street_address", "postcode", "zip_code",
]  # fmt: skip


@pytest.mark.parametrize("name", REFUSED_NAMES)
def test_each_listed_field_name_is_refused_with_its_place_and_class(name):
    """PIN15-dossier-019: a field with one of the listed names is refused (exit code 4) whatever its value; the message names the place, never the value."""
    with pytest.raises(PiiRefusal) as caught:
        pii.check_input({"run": {name: "synthetic value"}})
    error = caught.value
    assert (error.rule, error.pointer, error.exit_code) == ("PII-PERSONAL_DATA_FIELD_NAME", f"/run/{name}", 4)
    assert "synthetic value" not in str(error)


def test_the_list_holds_exactly_these_names():
    """PIN15-dossier-019: the set of refused names, pinned directly because an added name is not visible through any refusal above."""
    assert len(REFUSED_NAMES) == len(set(REFUSED_NAMES)) == 29
    assert set(pii.PII_KEYS) == set(REFUSED_NAMES)


@pytest.mark.parametrize("spelling", ["Date-Of-Birth", "  EMAIL ", "Patient Name", "ZIP-CODE"])
def test_case_hyphens_and_spaces_do_not_hide_a_listed_name(spelling):
    """PIN15-dossier-019: a name is matched after trimming, lower-casing and folding hyphens and spaces to underscores."""
    assert pii.is_pii_key(spelling)


@pytest.mark.parametrize("name", ["case_id", "gene", "variant_id", "phenotype", "emailing", "address_book"])
def test_ordinary_field_names_are_not_refused(name):
    """PIN15-dossier-019: names the dossier itself uses, and near misses, are not on the list."""
    assert not pii.is_pii_key(name)
