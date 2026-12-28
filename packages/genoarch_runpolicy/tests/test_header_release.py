"""VER15-25: the worked example prints its run header through the guarded `release_header`, so a policy name that reads as advice is withheld, not echoed.

The raw `header_lines` builder prints the policy name as given and stays public (it is the building block of `release_header`); anything that leaves the
process goes through the guard. The name below is a SYNTHETIC stand-in with a placeholder compound; it is a probe for the guard and not a statement of use.
"""
import copy

from genoarch_runpolicy import header_lines
from genoarch_runpolicy.worked_example import build_report, load_input

BAD_NAME = "DRUG_X 5 mg twice daily"


def probe_input() -> dict:
    data = copy.deepcopy(load_input())
    data["f6a"]["policies"]["baseline"]["policy_name"] = BAD_NAME
    return data


def test_the_worked_example_withholds_a_header_whose_policy_name_reads_as_advice():
    report = build_report(probe_input())
    assert "DRUG_X" not in report and "5 mg" not in report
    assert "run header:\n  Output withheld: it failed the shared output check (rule R-DOSE-UNIT)" in report


def test_the_raw_builder_still_prints_the_name_as_given_and_is_not_the_released_form():
    from genoarch_runpolicy import RunPolicy

    policy = RunPolicy.model_validate(probe_input()["f6a"]["policies"]["baseline"])
    assert BAD_NAME in header_lines(policy, 1, {})[0]  # why the example must not use it for output


def test_the_packaged_input_prints_the_same_header_as_before():
    report = build_report(load_input())
    assert "run header:\n  Run policy: " in report
