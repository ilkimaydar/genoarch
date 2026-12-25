"""Every setting is a decision under its recommended default (DEFAULT_ASSUMED); another value is labelled as such and some values are refused."""

import dataclasses

import pytest
from genoarch_annotate_ext import decisions as d

SETTINGS = [
    (d.AncestryPolicy, "OD-009"),
    (d.GnomadTermsPolicy, "OD-018"),
    (d.ServicePolicy, "SB2-D1"),
    (d.RegistryPolicy, "SB2-D3"),
    (d.PanelSourcePolicy, "SB2-D5"),
    (d.PanelSelectionPolicy, "SB2-D6"),
    (d.TierRulePolicy, "SB2-D7"),
    (d.AssetTermsPolicy, d.NO_ID),
    (d.ConsumerEditPolicy, d.NO_ID),
]


@pytest.mark.parametrize("cls, decision_id", SETTINGS)
def test_a_default_setting_carries_the_label_and_its_decision_id(cls, decision_id):
    stamp = cls().stamp()
    assert stamp["label"] == "DEFAULT_ASSUMED"
    assert stamp["decision_id"] == decision_id
    assert stamp["recommended_default"] and stamp["question"] and stamp["source"]
    assert stamp["value"] == dataclasses.asdict(cls())


def test_a_value_that_is_not_the_default_is_not_labelled_as_the_default():
    stamp = d.TierRulePolicy(min_entry_class="low").stamp()
    assert stamp["label"] == d.NOT_DEFAULT_LABEL != "DEFAULT_ASSUMED"
    assert stamp["value"] == {"min_entry_class": "low"}


def test_no_decision_id_in_the_spec_is_said_so_not_invented():
    # SB2-03 (LICENCE) and SB2-17 (OWNER) name no decision id in the SB2 spec text that was read.
    assert d.AssetTermsPolicy().stamp()["decision_id"] == "NO_DECISION_ID_IN_SPEC"
    assert d.ConsumerEditPolicy().stamp()["decision_id"] == "NO_DECISION_ID_IN_SPEC"
    ids = {ref.decision_id for ref in d.ALL_DECISIONS}
    assert {"OD-009", "OD-018", "SB2-D1", "SB2-D3", "SB2-D5", "SB2-D6", "SB2-D7"} <= ids


@pytest.mark.parametrize(
    "build",
    [
        lambda: d.AncestryPolicy(mode="infer_and_store"),
        lambda: d.AncestryPolicy(mode="anything else"),
        lambda: d.AncestryPolicy(min_site_fraction=0.0),
        lambda: d.AncestryPolicy(min_top_probability=1.5),
        lambda: d.GnomadTermsPolicy(redistribute_derived=True),
        lambda: d.ServicePolicy(service="maybe"),
        lambda: d.ServicePolicy(destination="somewhere"),
        lambda: d.RegistryPolicy(registry_read="write"),
        lambda: d.PanelSelectionPolicy(mode="restrict_without_asking"),
        lambda: d.PanelSelectionPolicy(suggestions_need_confirmation=False),
        lambda: d.TierRulePolicy(min_entry_class="none"),
        lambda: d.ConsumerEditPolicy(applied_by_this_package=True),
    ],
)
def test_a_value_that_the_default_forbids_or_that_is_not_built_is_refused(build):
    with pytest.raises(d.DecisionError):
        build()


def test_stamps_come_sorted_by_decision_id():
    stamps = d.stamps(d.TierRulePolicy(), d.AncestryPolicy(), d.RegistryPolicy())
    assert [s["decision_id"] for s in stamps] == sorted(s["decision_id"] for s in stamps)


def test_every_setting_is_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        d.TierRulePolicy().min_entry_class = "low"  # type: ignore[misc]
