"""INT09-008: the seal hook of the import re-check returns a bool, and anything else is a failed check.

`recheck_import(export, verify_seal=...)` calls the hook as `verify_seal(run_record)` and the contract is "returns True or False". The record verifier of
`genoarch_replay` (`verify_record`) returns a report object instead. A report object is truthy, so a wiring mistake that passed the verifier in directly
would have read as a passed seal for every record, tampered or not. The hook is read strictly now: only `True` is a pass. The wiring itself (an adapter
from the report to a bool) belongs to the orchestrator and is not built here (the owner's decision on INT09 CF-15); the composition with the real verifier
is in the tests of `genoarch_replay`.
"""
from dataclasses import dataclass

import pytest
from genoarch_runpolicy import recheck_import

from .helpers import load_example

FIX = load_example("f6d_local_profile.synthetic.json")


@dataclass(frozen=True)
class _ReportLike:
    """A stand-in for a verification report: an object with a verdict field. It is truthy, as any dataclass instance is."""

    verdict: str = "inconsistent"


def _seal_only(verify_seal):
    return recheck_import(FIX["export_level1"], assess=lambda export: [], verify_seal=verify_seal)


def test_a_failed_seal_alone_blocks_acceptance():
    report = _seal_only(lambda record: False)
    assert (report.profile_status, report.assess_status, report.seal_status) == ("passed", "passed", "failed")
    assert report.accepted is False


def test_a_passed_seal_with_the_other_two_checks_passing_is_accepted():
    report = _seal_only(lambda record: True)
    assert report.seal_status == "passed" and report.accepted is True


@pytest.mark.parametrize("returned", [_ReportLike(), _ReportLike("consistent_issued"), 1, "ok", ["x"], (True,), object()])
def test_a_hook_that_returns_something_other_than_a_bool_is_a_failed_check(returned):
    report = _seal_only(lambda record: returned)
    assert report.seal_status == "failed" and report.accepted is False


@pytest.mark.parametrize("returned", [None, 0, "", False])
def test_a_hook_that_returns_nothing_or_false_is_a_failed_check(returned):
    report = _seal_only(lambda record: returned)
    assert report.seal_status == "failed" and report.accepted is False


def test_the_hook_is_called_once_with_the_run_record_of_the_export():
    seen = []
    _seal_only(lambda record: seen.append(record) or True)
    assert seen == [FIX["export_level1"]["run_record"]]
