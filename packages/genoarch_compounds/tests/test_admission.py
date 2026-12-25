"""Admission for 11e (SB10 gates G02 and G04; backlog SB10-02, offline part): names from the same run, no structure fields, the governance purpose gate."""

import datetime as dt
import json
from pathlib import Path

import pytest
from genoarch_compounds.treatment_reports import AdmissionRefused, admit_names, admit_payload, purpose_allowed, purpose_gate

GOV_EXAMPLES = Path(__file__).resolve().parents[2] / "genoarch_gov" / "examples" / "sf1_cgr"
NOW = dt.datetime(2026, 12, 25, 12, 0, 0, tzinfo=dt.timezone.utc)


def test_names_must_come_from_the_same_run_s11_result():
    admit_names({"synthamide": "SYN-CPD-0001"}, ["SYN-CPD-0001"])
    with pytest.raises(AdmissionRefused) as caught:
        admit_names({"other": "SYN-CPD-0009"}, ["SYN-CPD-0001"])
    assert caught.value.code == "ADMIT_NOT_FROM_S11_RUN" and "SYN-CPD-0009" not in str(caught.value)


def test_a_synthetic_id_is_refused_in_production_and_a_bad_id_is_refused_always():
    with pytest.raises(AdmissionRefused) as caught:
        admit_names({"synthamide": "SYN-CPD-0001"}, ["SYN-CPD-0001"], production=True)
    assert caught.value.code == "ADMIT_SYNTHETIC_ID_IN_PRODUCTION"
    admit_names({"real": "CHEMBL25"}, ["CHEMBL25"], production=True)
    with pytest.raises(AdmissionRefused) as caught:
        admit_names({"odd": "compound-1"}, ["compound-1"])
    assert caught.value.code == "ADMIT_BAD_COMPOUND_ID"


def test_a_payload_with_a_structure_dose_or_sequence_key_is_refused_at_any_depth():
    admit_payload({"names": {"synthamide": "SYN-CPD-0001"}, "records": [{"id": "x"}]})
    for payload in ({"smiles": "x"}, {"a": {"b": [{"molfile": "x"}]}}, {"dose": 1}, {"sequence": "x"}):
        with pytest.raises(AdmissionRefused) as caught:
            admit_payload(payload)
        assert caught.value.code == "ADMIT_FORBIDDEN_FIELD"


@pytest.mark.skipif(not GOV_EXAMPLES.is_dir(), reason="the genoarch_gov example records are not in this checkout")
def test_the_purpose_gate_composes_the_governance_package_and_reads_its_answer():
    allowed = json.loads((GOV_EXAMPLES / "cgr_c1_deidentified.synthetic.json").read_text(encoding="utf-8"))
    limited = json.loads((GOV_EXAMPLES / "cgr_c2_limited_dataset.synthetic.json").read_text(encoding="utf-8"))
    assert purpose_allowed(purpose_gate(allowed, now=NOW)) is True
    assert purpose_allowed(purpose_gate(limited, now=NOW)) is False


def test_only_allow_and_allow_with_conditions_pass():
    class Decision:
        def __init__(self, verdict):
            self.verdict = verdict

    assert purpose_allowed(Decision("allow")) and purpose_allowed(Decision("allow_with_conditions"))
    assert not purpose_allowed(Decision("deny")) and not purpose_allowed(Decision("needs_human"))
