"""VER21-026: an id of the crosswalk takes ASCII digits only. str.isdigit() also accepts superscripts and digits of other scripts, so an id such as one with a
superscript two after the number passed the check. SYNTHETIC ids only."""

import pytest
from genoarch_reconcile_ext import pins

SUPERSCRIPT_TWO = "\u00b2"
ARABIC_INDIC_THREE = "\u0663"
NOT_ASCII = [SUPERSCRIPT_TWO, ARABIC_INDIC_THREE, "\uff13"]  # superscript two, Arabic-Indic digit three, fullwidth digit three
IDS = ["superscript two", "Arabic-Indic three", "fullwidth three"]


def test_ascii_ids_still_map():
    xw = pins.build_crosswalk([{"mondo_id": "MONDO:9000001", "xrefs": ["OMIM:900001", "Orphanet:900002"]}])
    assert xw.mapping == {"OMIM:900001": "MONDO:9000001", "ORPHA:900002": "MONDO:9000001"}


@pytest.mark.parametrize("digit", NOT_ASCII, ids=IDS)
def test_a_cross_reference_with_a_non_ascii_digit_is_ignored(digit):
    xw = pins.build_crosswalk([{"mondo_id": "MONDO:9000001", "xrefs": [f"OMIM:90000{digit}", "OMIM:900004"]}])
    assert xw.mapping == {"OMIM:900004": "MONDO:9000001"}


@pytest.mark.parametrize("digit", NOT_ASCII, ids=IDS)
def test_a_mondo_id_with_a_non_ascii_digit_is_skipped_with_all_its_cross_references(digit):
    xw = pins.build_crosswalk([{"mondo_id": f"MONDO:900000{digit}", "xrefs": ["OMIM:900005"]}, {"mondo_id": "MONDO:9000002", "xrefs": ["OMIM:900006"]}])
    assert xw.mapping == {"OMIM:900006": "MONDO:9000002"} and xw.ambiguous == {}
