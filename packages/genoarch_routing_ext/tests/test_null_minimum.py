"""VER22-032: a null with too few profiles gives no percentile. The worksheet abstains, because against a one-profile null most replies sit at percentile 100."""

from __future__ import annotations

import pytest
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import WorksheetPolicy
from genoarch_routing_ext import match_worksheet as W
from genoarch_routing_ext.common_ext import RESOLVES_TOKEN, wording_findings

from ._helpers import eight_g
from .test_match_worksheet import build


def test_a_null_of_one_profile_abstains_instead_of_ranking_replies_at_the_top():
    out = build(null_size=1)
    assert out["status"] == "ABSTAINED" and out["cascade_status"] == "ABSTAINED" and verify_hash(out)
    assert out["abstention"]["reason"] == "null_too_small" and RESOLVES_TOKEN.match(out["abstention"]["resolves_with"])
    assert out["abstention"]["statistic"] == {"minimum": 100.0, "null_size": 1.0}
    assert out["records"] == [] and out["outbound_calls"] == 0 and out["default_assumed"][0]["task_id"] == "SB7-13"
    assert out["null"] == {"size": 1, "pinned_size": W.NULL_SIZE, "pinned": False}
    assert wording_findings(out) == []


def test_the_minimum_null_size_is_the_boundary_between_abstaining_and_answering():
    below, at = build(null_size=99), build(null_size=100)
    assert below["status"] == "ABSTAINED" and below["abstention"]["statistic"]["null_size"] == 99.0
    assert at["status"] == "ANSWERED" and at["null"]["size"] == 100 and at["null"]["pinned"] is False
    assert W.MIN_NULL_SIZE == 100 < W.NULL_SIZE


def test_the_two_models_setting_keeps_its_shape_when_the_worksheet_abstains():
    out = build(null_size=1, policy=WorksheetPolicy("two_models"))
    assert out["status"] == "ABSTAINED" and out["imports"] == [] and out["rows"] == [] and "records" not in out


def test_unreadable_replies_are_still_listed_when_the_worksheet_abstains():
    out = build(null_size=1, unreadable=[{"match_id": "m9", "node": "SYN-NODE-C"}])
    assert out["unreadable"] == [{"match_id": "m9", "node": "SYN-NODE-C", "triage_state": "unreadable"}]


def test_a_reply_with_contact_data_is_still_refused_before_the_null_is_looked_at():
    data = eight_g()
    data["matches"][0]["email"] = "x"
    with pytest.raises(RoutingError):
        build(null_size=1, matches=data["matches"])
