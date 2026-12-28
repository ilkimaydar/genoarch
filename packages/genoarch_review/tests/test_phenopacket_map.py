"""The decision to Phenopacket status mapping (task 12 in part).

Retain is CANDIDATE, reject REJECTED, unresolved UNKNOWN_STATUS; never SOLVED, CONTRIBUTORY or CAUSATIVE.
"""

import pytest
from genoarch_review import Decision, Subject, assert_no_causal_status, genomic_interpretations, interpretation_status
from genoarch_review.phenopacket_map import CAUSAL_STATUSES, STATUS_MAP

from ._helpers import ANALYST


def test_the_three_statuses_and_nothing_else():
    assert STATUS_MAP == {"retain": "CANDIDATE", "reject": "REJECTED", "unresolved": "UNKNOWN_STATUS"}
    assert {interpretation_status(d) for d in STATUS_MAP} == {"CANDIDATE", "REJECTED", "UNKNOWN_STATUS"}
    assert not set(STATUS_MAP.values()) & set(CAUSAL_STATUSES)
    for bad in ("causative", "solved", "contributory", "confirmed"):
        with pytest.raises(KeyError):
            interpretation_status(bad)


def decisions():
    return [
        Decision(version_id="v1", subject=Subject(gene="SYNTHG2"), decision="reject", reason_code="phenotype_mismatch", decided_by=ANALYST),
        Decision(version_id="v1", subject=Subject(gene="SYNTHG1", variant="7-100000100-C-T"), decision="retain", decided_by=ANALYST),
        Decision(version_id="v1", subject=Subject(gene="SYNTHG3"), decision="unresolved", decided_by=ANALYST),
    ]


def test_rows_are_sorted_carry_the_status_and_hold_no_reason_text():
    rows = genomic_interpretations(decisions(), subject_id="SYN-SUBJ-0001")
    assert [r["gene"]["symbol"] for r in rows] == ["SYNTHG1", "SYNTHG2", "SYNTHG3"]
    assert [r["interpretationStatus"] for r in rows] == ["CANDIDATE", "REJECTED", "UNKNOWN_STATUS"]
    assert rows[0]["variantInterpretation"]["variationDescriptor"]["label"] == "7-100000100-C-T" and "variantInterpretation" not in rows[1]
    assert all(r["subjectOrBiosampleId"] == "SYN-SUBJ-0001" for r in rows)
    assert "phenotype_mismatch" not in repr(rows) and "diagnosis" not in repr(rows).lower()


def test_the_guard_finds_a_causal_status_anywhere_in_a_nested_value():
    assert_no_causal_status({"a": [{"b": "CANDIDATE"}]})
    for nested in ({"a": ["CAUSATIVE"]}, [{"b": {"c": "solved"}}], {"SOLVED": 1}, ("x", " Contributory ")):
        with pytest.raises(ValueError):
            assert_no_causal_status(nested)
