"""VER16: S11 section 5 says a lane error with rows from other lanes gives ranked_with_flags plus a NOT_ASSESSED_ERROR negative."""

from .helpers import GENE, run_one


def test_a_lane_error_with_other_rows_carries_a_not_assessed_error_negative():
    out = run_one(lambda d: d["lane_inputs"][GENE].update(lane_errors=["open"]))
    assert out.decision == "ranked_with_flags"
    status = {n.claim: n.status for n in out.negative_evidence}
    assert status["no_measured_actives"] == "PRESENT"
    assert status["no_measured_actives_open"] == "NOT_ASSESSED_ERROR"


def test_a_run_without_a_lane_error_carries_no_error_negative():
    out = run_one()
    assert [n.status for n in out.negative_evidence] == ["PRESENT"]
