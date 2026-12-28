"""Byte-level parity with the reference outputs of the SB10 examples (SYNTHETIC), the lay-view digest, defaults and the sidecar export."""

from dataclasses import replace

import pytest
from genoarch_compounds_ext import defaults, exposure, guard, profile, sidecar, vocab

from .helpers import FULL, ON, PINS, exposure_case, load, same, without_assumed

REF = load("sb10_outputs.synthetic.json")


@pytest.mark.parametrize(
    "name,kwargs,settings", [("12b_base", {}, ON), ("12b_asof_2016", {"as_of": "2016-12-31"}, ON), ("12b_lane_off", {}, defaults.DEFAULTS)]
)
def test_12b_reference_outputs(name, kwargs, settings):
    from .helpers import profile_input

    inp = profile_input()
    out = profile.build_profile(inp, sorted(inp.activities), settings=settings, retrieved=PINS["retrieved"], **kwargs)
    assert same(without_assumed(out), REF["outputs"][name])


def test_12b_mad_threshold_is_the_one_documented_conflict():
    """SB10 section 4 says MAD is null below two documents; the reference outputs print null below three. The constant carries the less assertive reading."""
    from .helpers import profile_input

    assert vocab.MAD_MIN_DOCUMENTS_SPEC_TEXT == 2 and vocab.MAD_MIN_DOCUMENTS == 3
    inp = profile_input()
    default = profile.build_profile(inp, sorted(inp.activities), settings=ON, retrieved=PINS["retrieved"])
    spec_text = profile.build_profile(inp, sorted(inp.activities), settings=ON, retrieved=PINS["retrieved"], mad_min_documents=2)
    first = {(c["compound"]["parent_chembl"], t["symbol"], b["type"]): b["mad"] for c in default["compounds"] for t in c["targets"] for b in t["by_type"]}
    second = {(c["compound"]["parent_chembl"], t["symbol"], b["type"]): b["mad"] for c in spec_text["compounds"] for t in c["targets"] for b in t["by_type"]}
    assert first != second
    assert any(first[k] is None and second[k] is not None for k in first)


SCENARIOS = [
    (None, "base"),
    ("audit_failed", "audit_failed"),
    ("liver", "liver"),
    ("two_compounds", "two_compounds"),
    ("asof_2020", "asof_2020"),
    ("lane_off", "lane_off"),
]


@pytest.mark.parametrize("view", ["14a", "12a"])
@pytest.mark.parametrize("scenario,name", SCENARIOS)
def test_exposure_reference_outputs(view, scenario, name):
    key = f"{view}_{name}"
    if key not in REF["outputs"]:
        pytest.skip("the reference has no such output")
    inp, compounds, asof, lane = exposure_case(scenario)
    build = exposure.build_14a if view == "14a" else exposure.build_12a
    out = build(inp, compounds, pins=PINS, asof=asof, settings=replace(FULL, share_alike_panel=lane))
    assert same(without_assumed(out), REF["outputs"][key])


def test_lay_view_digest_matches_the_reference():
    inp, compounds, asof, lane = exposure_case()
    out = exposure.build_14a(inp, compounds, pins=PINS, settings=FULL)
    assert exposure.lay_digest(out) == REF["lay_view_sha256"]["14a_base"]
    assert not guard.lint_hits(exposure.lay_view_14a(out))


def test_default_settings_give_the_lane_off_outputs():
    """With every owner decision at the spec default, the outputs are the lane-off outputs of the reference (decision S11-D1 and OD-017)."""
    inp, compounds, _asof, _lane = exposure_case()
    assert same(without_assumed(exposure.build_14a(inp, compounds, pins=PINS)), REF["outputs"]["14a_lane_off"])
    # With the prediction lane off (decision SB10-D5) no audit is read, so the endpoint status is `not_audited`;
    # the reference shows the status of the supplied audit.
    expected = {**REF["outputs"]["12a_lane_off"], "endpoints": [{"id": "bbb", "status": "not_audited"}]}
    assert same(without_assumed(exposure.build_12a(inp, compounds, pins=PINS)), expected)


def test_exposure_needs_pins():
    inp, compounds, _a, _l = exposure_case()
    with pytest.raises(exposure.ExposureError):
        exposure.build_14a(inp, compounds, pins={"label_snapshot": "x"})


def test_canary_toxicity_values_never_reach_an_output():
    doc = load("sb10_14a_12a_exposure.synthetic.json")
    inp, compounds, _a, _l = exposure_case()
    for build in (exposure.build_14a, exposure.build_12a):
        text = str(build(inp, compounds, pins=PINS, settings=FULL))
        assert not any(c in text for c in doc["canary_values"])
    bad = inp.model_copy(update={"allow_list": ["BBB_Martins", "DILI"]})
    with pytest.raises(exposure.ExposureError):
        exposure.build_12a(bad, compounds, pins=PINS, settings=FULL)


def test_sidecar_export_of_the_reference_reading_list():
    out = REF["outputs"]["11e_asof"]
    table = sidecar.sidecar_table(out)
    assert table["columns"] == list(sidecar.COLUMNS)
    assert [r["id"] for r in table["rows"]] == [r["id"] for r in out["reports"]]
    text = sidecar.to_tsv(table)
    assert text.count("\n") == len(out["reports"]) + 1 and not guard.lint_hits(text)
    with pytest.raises(sidecar.ExportRefused):
        sidecar.sidecar_rows(out, replace(defaults.DEFAULTS, export_form="phenopacket"))
