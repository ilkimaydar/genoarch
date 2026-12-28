"""VER29B-002: the S05 id patterns take ASCII digits only.

The pydantic pattern class for a digit also takes digits of other scripts (the same class as VER21-026, closed for the crosswalk by
test_crosswalk_ascii_digits.py of the extension), so `HP:` followed by seven Arabic-Indic digits validated as an HPO id and `OMIM:` followed by Arabic-Indic
digits as a disease id. HpoId and DiseaseId now use the range 0-9. VariantId has the same class and stays as it is until the owner answers OWN05-269.
SYNTHETIC ids only.
"""
import pytest
from genoarch_reconcile._base import DiseaseId, HpoId
from pydantic import TypeAdapter, ValidationError

ARABIC_INDIC_SEVEN = "".join(chr(0x0660 + n) for n in range(1, 8))  # seven Arabic-Indic digits, one to seven


def test_an_hpo_id_takes_seven_ascii_digits_and_refuses_seven_arabic_indic_digits():
    adapter = TypeAdapter(HpoId)
    assert adapter.validate_python("HP:0001250") == "HP:0001250"
    with pytest.raises(ValidationError):
        adapter.validate_python("HP:" + ARABIC_INDIC_SEVEN)


def test_a_disease_id_takes_ascii_digits_and_refuses_arabic_indic_digits():
    adapter = TypeAdapter(DiseaseId)
    assert adapter.validate_python("OMIM:900001") == "OMIM:900001"
    with pytest.raises(ValidationError):
        adapter.validate_python("OMIM:" + ARABIC_INDIC_SEVEN)
