"""VER19-018: `operator_status` (D-SF1-1) and `who_attests` (D-SF1-5) are checked at construction like the other four decision fields.

Before, `GovernanceSettings(operator_status="banana")`, `GovernanceSettings(operator_status=None)` and `GovernanceSettings(who_attests=12345)` were accepted.
The check is by type and by the vocabulary that `genoarch_gov` already holds, so no owner choice is made here: which operator status is in force stays the
owner's decision (D-SF1-1). `operator_status` is a label only in this package: `decision_rows` is the one output that shows it.
"""

from __future__ import annotations

import pytest
from genoarch_gov.decisions import D_SF1_1, D_SF1_5, OperatorStatus
from genoarch_governance_ext import DEFAULT_SETTINGS, GovernanceSettings, SettingsError, decision_rows

NOT_AN_OPERATOR_STATUS = [
    "banana",
    None,
    12345,
    ("non_commercial_org", False),
    {"operator_profile": "non_commercial_org", "charged": False},
    OperatorStatus("banana", False),
    OperatorStatus(None, False),
    OperatorStatus("commercial", "yes"),
    OperatorStatus("commercial", 1),
]
NOT_AN_ATTESTER_LABEL = [12345, None, "", b"researcher", ["researcher_interactive_session"], True]


@pytest.mark.parametrize("value", NOT_AN_OPERATOR_STATUS, ids=[repr(v) for v in NOT_AN_OPERATOR_STATUS])
def test_a_value_that_is_not_an_operator_status_is_refused(value):
    with pytest.raises(SettingsError, match="operator_status"):
        GovernanceSettings(operator_status=value)
    with pytest.raises(SettingsError, match="operator_status"):
        DEFAULT_SETTINGS.with_changes(operator_status=value)


@pytest.mark.parametrize("value", NOT_AN_ATTESTER_LABEL, ids=[repr(v) for v in NOT_AN_ATTESTER_LABEL])
def test_a_value_that_is_not_a_label_is_refused_for_who_attests(value):
    with pytest.raises(SettingsError, match="who_attests"):
        GovernanceSettings(who_attests=value)


def test_the_refusal_texts_never_repeat_the_value():
    for field, value in (("operator_status", "banana-sentinel"), ("who_attests", 987654321)):
        with pytest.raises(SettingsError) as caught:
            GovernanceSettings(**{field: value})
        assert "banana-sentinel" not in str(caught.value) and "987654321" not in str(caught.value)


@pytest.mark.parametrize("profile", ["non_commercial_org", "commercial"])
@pytest.mark.parametrize("charged", [False, True])
def test_every_operator_status_the_signed_profile_can_hold_is_accepted(profile, charged):
    settings = DEFAULT_SETTINGS.with_changes(operator_status=OperatorStatus(profile, charged))
    assert settings.operator_status == OperatorStatus(profile, charged)


def test_the_default_values_are_accepted_and_unchanged():
    assert DEFAULT_SETTINGS.operator_status is D_SF1_1.value
    assert DEFAULT_SETTINGS.who_attests == D_SF1_5.value == "researcher_interactive_session"
    assert GovernanceSettings(operator_status=D_SF1_1.value, who_attests=D_SF1_5.value) == DEFAULT_SETTINGS


def test_another_operator_status_changes_the_decision_rows_and_nothing_else_here():
    """D-SF1-1 is a label in this package: the one output it reaches is the row of `decision_rows`."""
    changed = decision_rows(DEFAULT_SETTINGS.with_changes(operator_status=OperatorStatus("commercial", True)))
    base = decision_rows()
    assert changed[0]["decision_id"] == "D-SF1-1" and changed[0]["value"] != base[0]["value"] and "commercial" in changed[0]["value"]
    assert changed[1:] == base[1:]
    assert changed[0]["label"] == base[0]["label"] == "DEFAULT_ASSUMED"
