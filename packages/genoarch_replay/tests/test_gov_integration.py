"""The per-case gate against the real ``genoarch_gov`` library (SX2 section 4, F6b step 1: ``gov.check`` per case) on a SYNTHETIC governance record."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from genoarch_replay import AdmissionContext, CohortLedger, CohortQueue, admit, drive, gov_case_gate
from genoarch_replay.catalogue import SYNTHETIC_CATALOGUE
from genoarch_replay.synthetic import PlantedExecutor, synthetic_manifest

from ._helpers import LABELS

EXAMPLE = Path(__file__).resolve().parents[2] / "genoarch_gov" / "examples" / "sf1_cgr" / "cgr_c1_deidentified.synthetic.json"
NOW = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
pytestmark = pytest.mark.skipif(not EXAMPLE.exists(), reason="the genoarch_gov SYNTHETIC example record is not in this checkout")


def records_for(manifest, bad=()):
    base = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    out = {ref: dict(base) for ref in manifest.case_refs}
    for ref in bad:
        out[ref] = dict(base, egress_ceiling="E3")  # an edited record no longer matches its hash: the gate refuses it
    return out


def test_a_record_that_allows_e2_passes_the_gate_and_one_that_is_edited_is_refused_with_the_gate_code():
    manifest = synthetic_manifest(3)
    records = records_for(manifest, bad=(manifest.case_refs[1],))
    gate = gov_case_gate(records, action="egress", context={"level": "E2", "processor": "gnomad"}, now=NOW)
    assert gate(manifest.case_refs[0]).allowed and gate(manifest.case_refs[2]).allowed
    refused = gate(manifest.case_refs[1])
    assert not refused.allowed and refused.code == "GOV_HASH_MISMATCH"
    missing = gate("case_000000000000")  # a case with no record is refused, never assumed
    assert not missing.allowed


def test_an_action_the_record_does_not_allow_refuses_the_whole_cohort_at_admission_and_nothing_is_created():
    manifest = synthetic_manifest(3)
    gate = gov_case_gate(records_for(manifest), action="egress", context={"level": "E3"}, now=NOW)  # E3 is above this record's ceiling
    result = admit(manifest.to_dict(), AdmissionContext("lab", LABELS, 20000, sg4_passed=True, case_gate=gate), SYNTHETIC_CATALOGUE)
    assert result.preview.code == "COHORT_CASE_NOT_ALLOWED" and result.preview.message.startswith("3 cases need data handling this deployment does not allow.")
    assert (result.cohort_created, result.holds_placed, result.ledger_rows_added) == (False, 0, 0)
    allowed = gov_case_gate(records_for(manifest), action="egress", context={"level": "E2", "processor": "gnomad"}, now=NOW)
    assert admit(manifest.to_dict(), AdmissionContext("lab", LABELS, 20000, sg4_passed=True, case_gate=allowed), SYNTHETIC_CATALOGUE).allowed


def test_the_gate_is_asked_again_at_every_claim_and_a_case_that_became_refused_ends_with_the_gate_code():
    manifest = synthetic_manifest(2)
    records = records_for(manifest)
    gate = gov_case_gate(records, action="egress", context={"level": "E2", "processor": "gnomad"}, now=NOW)
    queue = CohortQueue(manifest, SYNTHETIC_CATALOGUE, CohortLedger(20000), root_seed=1, case_gate=gate)
    executor = PlantedExecutor(SYNTHETIC_CATALOGUE)

    def edit_the_record_during_case_2(claim):
        outcome = executor(claim)
        if claim.case_index == 2 and claim.stage == "variant_frequency":
            records[manifest.case_refs[1]] = dict(records[manifest.case_refs[1]], egress_ceiling="E3")  # the record is edited while the cohort runs
        return outcome
    drive(queue, edit_the_record_during_case_2, workers=1)
    assert queue.case(1).status == "COMPLETE" and queue.case(2).status == "PARTIAL"
    assert queue.case(2).finished_stages == ["variant_consequence", "variant_frequency"]
    assert queue.case(2).denied_code == "GOV_HASH_MISMATCH" and queue.status() == "PARTIAL"
    assert queue.ledger.held_total == 0 and queue.ledger.settled_total == 59 + 6
