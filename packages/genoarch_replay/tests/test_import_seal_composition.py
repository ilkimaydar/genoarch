"""INT09-008 (INT09 conflict CF-15): the seal hook of the import re-check in `genoarch_runpolicy` meets the verifier of this package.

The hook is called as `verify_seal(run_record)` and must return a bool. `verify_record` returns a report. No package wires one to the other (the owner decided
on CF-15 that the wiring belongs to the orchestrator), so the adapter below lives in this test file only and adds no package edge. What these tests pin:

* an adapter that reads the report's verdict makes a sealed record pass and an altered or unsealed one fail;
* the verifier passed in directly, without an adapter, fails closed (a report object is never read as a pass);
* the hash summary that a level-1 export carries is not a sealed record: the verifier calls it inconsistent, so an import cannot pass its seal check from the
  summary alone. How an import is to check such a summary is not decided here (UNVERIFIED, owner or integration choice);
* a pass means only that the record matches its own hashes (DEFAULT_ASSUMED reading of "checks the seal" in SX2 F6d item 5: every consistent verdict counts,
  because the origin of an import reads "local, not platform-issued" and the register cannot have issued a local record). It does not mean valid or issued.

The module is skipped when the sibling package is not next to this one.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest
from genoarch_replay import verify_record

from ._helpers import resealed, sealed_run, stage_of

PACKAGES = Path(__file__).resolve().parents[2]
for _name in ("genoarch_interop", "genoarch_runpolicy"):
    _directory = PACKAGES / _name
    if _directory.is_dir() and str(_directory) not in sys.path:
        sys.path.insert(0, str(_directory))

genoarch_runpolicy = pytest.importorskip("genoarch_runpolicy")
EXAMPLE = PACKAGES / "genoarch_runpolicy" / "examples" / "f6d_local_profile.synthetic.json"
EXPORT = json.loads(EXAMPLE.read_text(encoding="utf-8"))["export_level1"]


def seal_adapter(record):
    """What an orchestrator would write (DEFAULT_ASSUMED): the seal passes unless the verifier calls the record inconsistent."""
    return verify_record(record).verdict != "inconsistent"


def recheck(record, hook):
    export = copy.deepcopy(EXPORT)
    export["run_record"] = record
    return genoarch_runpolicy.recheck_import(export, assess=lambda e: [], verify_seal=hook)


def test_a_sealed_record_passes_through_the_adapter_and_an_altered_one_fails():
    _, sealed, _ = sealed_run()
    assert recheck(sealed, seal_adapter).seal_status == "passed"
    altered = copy.deepcopy(sealed)
    stage_of(altered, "toy_float_sum")["output_hash"] = "0" * 64
    report = recheck(altered, seal_adapter)
    assert report.seal_status == "failed" and report.accepted is False


def test_an_unsealed_record_fails_through_the_adapter():
    _, sealed, _ = sealed_run()
    unsealed = copy.deepcopy(sealed)
    unsealed.pop("seal")
    assert verify_record(unsealed).verdict == "inconsistent"
    assert recheck(unsealed, seal_adapter).seal_status == "failed"


def test_the_verifier_passed_in_without_an_adapter_never_reads_as_a_passed_seal():
    _, sealed, _ = sealed_run()
    altered = copy.deepcopy(sealed)
    stage_of(altered, "toy_float_sum")["output_hash"] = "0" * 64
    for record in (sealed, altered):
        report = recheck(record, verify_record)
        assert report.seal_status == "failed" and report.accepted is False


def test_the_hash_summary_of_an_export_is_not_a_record_the_verifier_can_check():
    summary = EXPORT["run_record"]
    assert sorted(summary) == ["record_hash", "run_id", "stages", "status"]
    report = verify_record(summary)
    assert report.verdict == "inconsistent" and "not_sealed" in report.flags
    assert genoarch_runpolicy.recheck_import(EXPORT, assess=lambda e: [], verify_seal=seal_adapter).seal_status == "failed"


def test_a_record_sealed_again_by_a_forger_passes_the_seal_check_and_the_report_says_the_issuer_was_not_checked():
    _, sealed, register = sealed_run()
    forged = resealed(sealed, lambda r: stage_of(r, "toy_float_sum").update(output_hash="0" * 64))
    report = verify_record(forged)
    assert report.verdict == "consistent_issuer_not_checked" and report.issued_by_platform is None
    assert recheck(forged, seal_adapter).seal_status == "passed"  # matches its own hashes; says nothing about issue, validity or currency
    assert verify_record(forged, register=register, account="acct-syn-1", now_s=1000).verdict == "consistent_not_issued"
