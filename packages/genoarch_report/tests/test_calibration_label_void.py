"""A gate withheld for `calibration_void` leaves the top posterior uncalibrated (VER14-F08; S05 sections 5 and 7: a void certificate means no calibration)."""

from __future__ import annotations

from genoarch_report import verify_report

from ._helpers import built, dump, envelope, load_input


def _withhold(reason: str, confidence: float = 0.6):
    def mutate(raw):
        envelope(raw, "S05")["payload"]["gate"].update({"answered": False, "withheld_because": reason, "confidence": confidence})
        envelope(raw, "S05")["status"] = "ABSTAINED"
        envelope(raw, "S08")["payload"]["cascade_status"] = "ABSTAINED"
        envelope(raw, "S08")["payload"]["status"] = "ABSTAINED"

    return mutate


def _labels(report):
    return [h["posterior"]["label"] for h in dump(report)["hypotheses"]]


def test_the_example_ledger_says_marginal_so_the_old_label_would_have_been_calibrated():
    assert envelope(load_input(), "S05")["risk_ledger"]["guarantee"] == "marginal"


def test_a_void_certificate_labels_the_top_posterior_uncalibrated_although_the_risk_ledger_still_says_marginal():
    report = built(_withhold("calibration_void"))
    assert report.verdict.status == "candidate"
    assert _labels(report)[0] == "uncalibrated"
    assert set(_labels(report)[1:]) == {"reported_by_source"}


def test_a_gate_withheld_below_threshold_keeps_the_calibrated_label_because_its_certificate_holds():
    assert _labels(built(_withhold("below_threshold")))[0] == "calibrated_marginal"


def test_an_answered_gate_keeps_the_calibrated_label():
    assert _labels(built())[0] == "calibrated_marginal"


def test_the_report_with_a_void_certificate_verifies_against_its_own_input():
    raw = load_input()
    _withhold("calibration_void")(raw)
    report = built(_withhold("calibration_void"))
    assert verify_report(dump(report), raw) == []
