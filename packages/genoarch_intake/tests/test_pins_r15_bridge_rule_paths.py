"""R15 pin (IMP104, tranche A) for the table that places a rule error of the browser file on its source fields.

PIN15-intake-011 (RULE_SOURCE_PATHS), second member.

The comment in `bridge.py` says the table shows "where each IMP01 rule shows in the source file, for the refusal paths (a rule error has no field
location of its own)". The first flip of this row (dropping CS-08) was caught by an old test; a second flip (dropping IN-02) left the old suite green, so
this file pins the IN-02 entry through the public `convert` and pins the whole table as it stands. The paths are the package's own choice: a change is an
owner decision about what a refusal tells the reader, not a bug fix. The file is SYNTHETIC (tests/_fixtures.py).
"""
from genoarch_intake import bridge
from genoarch_intake.bridge import convert

from ._fixtures import pair


def test_an_intake_rule_error_without_a_location_is_placed_on_the_status_and_the_list_it_concerns():
    """IN-02: a status of LISTED needs a non-empty list; the refusal names both source fields, sorted."""
    doc = pair()
    doc["case_intake"]["prior_variants_status"] = "LISTED"
    doc["case_intake"]["prior_variants"] = []
    refusal = convert(doc).refusal
    assert refusal.code == "INTAKE_SHAPE_INVALID" and refusal.rules == ["IN-02"]
    assert refusal.paths == ["case_intake.prior_variants", "case_intake.prior_variants_status"]


def test_the_rule_to_source_path_table_is_the_current_one():
    """RULE_SOURCE_PATHS (PIN15-intake-011): the source fields that show each of seven rule errors; the paths are the package's own, no source lists them."""
    assert bridge.RULE_SOURCE_PATHS == {
        "CS-01": ("case_spec.present_phenotypes", "case_spec.absent_phenotypes"),
        "CS-06": ("case_spec.variants",),
        "CS-07": ("case_intake.prior_tests_status", "case_intake.prior_tests"),
        "CS-08": ("case_intake.prior_tests",),
        "CS-11": ("case_intake.f1_case_ref",),
        "IN-02": ("case_intake.prior_variants_status", "case_intake.prior_variants"),
        "IN-03": ("case_intake.prior_variants",),
    }
