"""F01: `status` ("answered" or "abstained") is a top-level field of the engine result, in both engines (the JS side is covered by the parity test)."""
from __future__ import annotations

import json

ABSTAINING = ["HP:0001083", "HP:0000545"]  # mini fixture, mini calibration: p = 1.0 at 100 random patients
ANSWERED = ["HP:0001166"]  # p = 0.0099


def test_status_is_a_top_level_field_that_follows_the_open_world_test(mini_engine):
    answered = mini_engine.analyze(ANSWERED, null_samples=100)
    abstained = mini_engine.analyze(ABSTAINING, null_samples=100)
    assert answered["status"] == "answered" and abstained["status"] == "abstained"
    for result in (answered, abstained):
        assert result["status"] == ("abstained" if result["uncertainty"]["open_world"]["abstain"] else "answered")
        assert "status" not in result["uncertainty"]  # a top-level field, not a nested one
        json.dumps(result)  # plain strings: the export and the API can carry it


def test_status_is_answered_when_the_test_is_off(mini_engine):
    result = mini_engine.analyze(ABSTAINING, null_samples=0)
    assert result["uncertainty"]["open_world"]["p_value"] is None and result["uncertainty"]["open_world"]["abstain"] is False
    assert result["status"] == "answered"


def test_status_needs_the_rank_part(mini_engine):
    # without the rank part there is no open-world test, so there is nothing to report
    assert "status" not in mini_engine.analyze(ANSWERED, parts=("next",))
    assert mini_engine.analyze(ANSWERED, parts=("rank",))["status"] == "answered"
