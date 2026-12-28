"""Owner and licence decisions built under the spec's recommended default: each is labelled DEFAULT_ASSUMED, and another value changes the output."""

from dataclasses import replace

import pytest
from genoarch_compounds_ext import admission, audits, defaults, exposure, profile, registry, sidecar

from .helpers import FULL, ON, PINS, exposure_case, load, profile_input


def test_every_decision_has_a_default_a_source_and_a_flag():
    rows = defaults.describe()
    assert {r["decision_id"] for r in rows} == set(defaults.DECISION_IDS)
    assert all(r["default"] and r["source"] and r["flag"] in ("OWNER", "LICENCE", "OWNER+LICENCE") and r["label"] == "DEFAULT_ASSUMED" for r in rows)
    # SB10-D9 (counsel and patient-advocate wording review before R2) is a process decision: no setting reads it, so no output carries its label.
    assert {i for ids in defaults.SETTING_DECISIONS.values() for i in ids} == set(defaults.DECISION_IDS) - {"SB10-D9"}


def test_default_settings_equal_the_spec_defaults():
    assert defaults.DEFAULTS.changed() == []
    assert replace(defaults.DEFAULTS, share_alike_panel=True).changed() == ["share_alike_panel"]


def test_outputs_carry_the_label_with_the_decision_ids():
    inp = profile_input()
    out = profile.build_profile(inp, sorted(inp.activities), retrieved=PINS["retrieved"])
    ids = {r["decision_id"] for r in out["default_assumed"]}
    assert {"S11-D1", "OD-017", "SB10-D6", "SB10-D7", "OD-056"} <= ids
    assert all(r["label"] == "DEFAULT_ASSUMED" for r in out["default_assumed"])
    einp, compounds, _a, _l = exposure_case()
    out14 = exposure.build_14a(einp, compounds, pins=PINS)
    assert {"S11-D1", "SB10-D5", "SB10-D4", "SB10-D1"} <= {r["decision_id"] for r in out14["default_assumed"]}


def test_a_changed_setting_drops_its_label():
    assert "S11-D1" not in defaults.assumed_ids(ON, ("share_alike_panel",))
    assert defaults.assumed_ids(defaults.DEFAULTS, ("share_alike_panel",)) == ["OD-017", "S11-D1"]


def test_share_alike_panel_changes_12b():
    inp = profile_input()
    off = profile.build_profile(inp, sorted(inp.activities), retrieved=PINS["retrieved"])
    on = profile.build_profile(inp, sorted(inp.activities), settings=ON, retrieved=PINS["retrieved"])
    assert off["verdict"] == "abstained" and on["verdict"] == "profiled" and off != on


def test_prediction_lane_changes_exposure():
    inp, compounds, _a, _l = exposure_case()
    off = exposure.build_12a(inp, compounds, pins=PINS, settings=ON)
    on = exposure.build_12a(inp, compounds, pins=PINS, settings=FULL)
    assert off != on and any(c["predicted"] for c in on["compounds"]) and not any(c["predicted"] for c in off["compounds"])


def test_safety_panel_and_signoff_change_12b():
    from genoarch_compounds_ext import panel

    inp = profile_input()
    base = profile.build_profile(inp, sorted(inp.activities), settings=ON, retrieved=PINS["retrieved"])
    curated = profile.build_profile(
        inp, sorted(inp.activities), settings=replace(ON, safety_panel="curated"), retrieved=PINS["retrieved"], panel=panel.synthetic_panel()
    )
    assert base != curated
    rows = [t for c in curated["compounds"] for t in c["targets"] if t["status"] == "NOT_MEASURED_IN_SOURCES"]
    assert rows and all(not r["by_type"] and not r["evidence"] and not r["paired_gaps"] for r in rows)
    signed = profile.build_profile(
        inp,
        sorted(inp.activities),
        settings=replace(ON, safety_panel="curated", panel_signoff="owner-signed"),
        retrieved=PINS["retrieved"],
        panel=panel.synthetic_panel(),
    )
    assert "OD-056" in {r["decision_id"] for r in curated["default_assumed"]} and "OD-056" not in {r["decision_id"] for r in signed["default_assumed"]}


def test_second_labeller_and_signoff_change_the_audit_label():
    gold = audits.synthetic_label_gold(100)
    base = audits.audit_label_lexicon(gold)
    named = audits.audit_label_lexicon(gold, replace(defaults.DEFAULTS, second_labeller="reviewer-1", panel_signoff="owner-signed"))
    assert base["review"] == "UNREVIEWED" and named["review"] == "REVIEWED" and base != named


def test_export_form_changes_the_export():
    out = load("sb10_outputs.synthetic.json")["outputs"]["11e_asof"]
    assert sidecar.sidecar_table(out)["rows"]
    with pytest.raises(sidecar.ExportRefused):
        sidecar.sidecar_table(out, replace(defaults.DEFAULTS, export_form="phenopacket"))


@pytest.mark.parametrize(
    "setting,value",
    [
        ("platform_access", True),
        ("engine_shape", "separate_engines"),
        ("language_model_lane", True),
        ("toxicity_in_12a", "flags"),
        ("parent_release", "r2_full_parent"),
        ("stage_pricing", "per_stage"),
    ],
)
def test_alternatives_that_are_not_built_are_refused(setting, value):
    other = replace(defaults.DEFAULTS, **{setting: value})
    inp, compounds, _a, _l = exposure_case()
    pin = profile_input()
    with pytest.raises(defaults.DecisionNotBuilt):
        exposure.build_14a(inp, compounds, pins=PINS, settings=other)
    with pytest.raises(defaults.DecisionNotBuilt):
        profile.build_profile(pin, sorted(pin.activities), settings=other, retrieved=PINS["retrieved"])
    with pytest.raises(defaults.DecisionNotBuilt):
        admission.admit({"stage": "compound_profile"}, None, purpose_ok=True, settings=other)
    with pytest.raises(defaults.DecisionNotBuilt):
        registry.a10_stage_entries(settings=other)
    with pytest.raises(defaults.DecisionNotBuilt):
        audits.audit_label_lexicon(audits.synthetic_label_gold(10), other)


def test_hazard_rule_label_is_on_admission_results():
    state = admission.RunState.model_validate(load("sb10_admission_cases.synthetic.json")["base_run_state"])
    assert admission.admit({"stage": "compound_profile"}, state, purpose_ok=True).default_assumed == ("OD-023", "SB10-D11")


def test_an_empty_working_set_is_refused_with_a_closed_code_instead_of_an_empty_profile():
    """VER22-018: with the panel on, no compound used to give verdict profiled and an empty list; with the panel off the licence abstention is first."""
    inp = profile_input()
    with pytest.raises(profile.ProfileError) as caught:
        profile.build_profile(inp, [], settings=ON, retrieved=PINS["retrieved"])
    assert caught.value.code == "WORKING_SET_EMPTY"
    off = profile.build_profile(inp, [], retrieved=PINS["retrieved"])
    assert off["verdict"] == "abstained" and [a["code"] for a in off["abstentions"]] == ["NOT_ASSESSED_LICENCE"]
