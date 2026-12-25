"""VER22-024: the compound cap is 200: 200 compounds are admitted and 201 are refused (SB10 section 8.2 G06)."""

from genoarch_compounds_ext import admission, vocab

from .helpers import load

ADM = load("sb10_admission_cases.synthetic.json")


def state_with(n):
    doc = {**ADM["base_run_state"], "s11": {**ADM["base_run_state"]["s11"], "compounds": [f"SYN-CPD-{i:04d}" for i in range(1, n + 1)]}}
    return admission.RunState.model_validate(doc)


def test_200_compounds_are_admitted_and_201_are_refused_with_the_cap_code():
    assert vocab.MAX_COMPOUNDS == 200
    at = admission.admit({"stage": "compound_profile"}, state_with(200), purpose_ok=True)
    assert at.decision == "ALLOWED" and at.code is None and at.outbound_allowed is True and len(at.working_set) == 200
    over = admission.admit({"stage": "compound_profile"}, state_with(201), purpose_ok=True)
    assert over.decision == "HTTP_422" and over.code == "TOO_MANY_COMPOUNDS" and over.outbound_allowed is False and over.working_set == ()
    assert [e["detail"]["rule_id"] for e in over.events] == ["cap"]


def test_a_smaller_configured_cap_has_the_same_edge():
    cfg = admission.AdmissionConfig(cap=3)
    assert admission.admit({"stage": "compound_profile"}, state_with(3), cfg, purpose_ok=True).decision == "ALLOWED"
    assert admission.admit({"stage": "compound_profile"}, state_with(4), cfg, purpose_ok=True).code == "TOO_MANY_COMPOUNDS"
