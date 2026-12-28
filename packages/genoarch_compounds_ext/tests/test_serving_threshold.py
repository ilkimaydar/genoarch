"""VER22-022: the serving threshold for the MCC lower bound changes the answer, not only a name; the default is 0.40 and a lower one flips a band."""

from genoarch_compounds_ext import exposure, vocab

from .helpers import load

AUDIT = exposure.AuditIn.model_validate(load("sb10_14a_12a_exposure.synthetic.json")["audit"])


def test_the_default_rule_does_not_serve_a_band_with_a_lower_bound_of_0_31_and_a_lower_threshold_does():
    middle = AUDIT.bands[1]
    assert (middle.mcc_lo, middle.gain_lo) == (0.31, 0.01)
    assert vocab.SERVING_MCC_LOWER_MIN == 0.40 and exposure.ServingRule().mcc_lo_min == 0.40
    assert exposure.served(middle, exposure.ServingRule()) is False
    assert exposure.served(middle, exposure.ServingRule(mcc_lo_min=0.30)) is True


def test_the_default_threshold_is_inclusive_at_0_40_and_the_audit_status_follows_it():
    just_below = exposure.Band(band="x", lo=0.0, hi=1.0, n=10, mcc_lo=0.399, gain_lo=0.01)
    at = exposure.Band(band="x", lo=0.0, hi=1.0, n=10, mcc_lo=0.40, gain_lo=0.01)
    assert exposure.served(just_below, exposure.ServingRule()) is False and exposure.served(at, exposure.ServingRule()) is True
    only_middle = exposure.AuditIn(pin="SYN-AUDIT-2", bands=[AUDIT.bands[1]])
    assert exposure.endpoint_status(only_middle, exposure.ServingRule()) == "audit_failed"
    assert exposure.endpoint_status(only_middle, exposure.ServingRule(mcc_lo_min=0.30)) == "audited_served"
