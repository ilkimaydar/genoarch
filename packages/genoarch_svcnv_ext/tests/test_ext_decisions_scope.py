"""The decision settings, the labels they put on outputs and the wording scan."""

import pytest
from genoarch_svcnv_ext import DEFAULT_ASSUMED, DEFAULT_SETTINGS, NON_DEFAULT_ASSUMED, DecisionSettings, fixtures, scan_object, scan_text
from genoarch_svcnv_ext.constants import RUO_NOTICE, TEXTS
from genoarch_svcnv_ext.decisions import DECISION_SPECS, SPEC_BY_ID, settings_fields, stamp_output
from genoarch_svcnv_ext.fixtures import FixtureError, has_notice, read_text, strip_notice


def test_every_spec_has_a_field_and_a_default_value():
    assert [s.field for s in DECISION_SPECS] == settings_fields()
    for spec in DECISION_SPECS:
        assert getattr(DEFAULT_SETTINGS, spec.field) == spec.default
        assert spec.default not in spec.alternatives and spec.basis


def test_default_stamp_is_default_assumed_and_names_no_owner_record():
    rows = DEFAULT_SETTINGS.stamp("D-S20-4", "SX3-D6", "D-S20-4")
    assert [r["decision"] for r in rows] == ["D-S20-4", "SX3-D6"]
    assert all(r["label"] == DEFAULT_ASSUMED and r["owner_record"] is None for r in rows)


@pytest.mark.parametrize("spec", DECISION_SPECS, ids=lambda s: s.decision_id)
def test_another_value_changes_the_label_and_an_unknown_value_is_refused(spec):
    other = DEFAULT_SETTINGS.with_value(spec.decision_id, spec.alternatives[0])
    assert other.label_of(spec.decision_id) == NON_DEFAULT_ASSUMED
    assert other.value_of(spec.decision_id) == spec.alternatives[0]
    assert DEFAULT_SETTINGS.value_of(spec.decision_id) == spec.default  # the default object is frozen and untouched
    with pytest.raises(ValueError):
        DEFAULT_SETTINGS.with_value(spec.decision_id, "no such value")


def test_stamp_output_copies_and_labels():
    out = {"a": 1}
    labelled = stamp_output(out, DEFAULT_SETTINGS, "O3")
    assert "default_assumed" not in out and labelled["default_assumed"][0]["decision"] == "O3"
    assert SPEC_BY_ID["O3"].default == "none"


def test_scan_text_flags_unnegated_words_only():
    assert scan_text("this is a diagnosis") == ["diagnosis"]
    assert scan_text("not a diagnosis, not clinical advice, and not a treatment recommendation") == []
    assert scan_text("clinical use is allowed") == ["clinical"]
    assert scan_object({"safe": ["no dose here", "a dose here"]})[0][0] == "safe"  # a key is scanned too


def test_fixed_texts_pass_the_scan():
    assert scan_text(RUO_NOTICE) == []
    assert scan_object(TEXTS) == []


def test_fixture_notice_rules(tmp_path, monkeypatch):
    assert has_notice("SYNTHETIC, not a real person\nrest") and strip_notice("SYNTHETIC, not a real person\nrest") == "rest"
    assert strip_notice("no notice\nrest") == "no notice\nrest"
    assert read_text("mane_like_genes.synthetic.tsv").startswith("#Invented gene models")
    monkeypatch.setattr(fixtures, "EXAMPLES_DIR", tmp_path)
    (tmp_path / "bad.tsv").write_text("a\tb\n", encoding="utf-8")
    (tmp_path / "bad.json").write_text('{"synthetic_notice": "something else"}', encoding="utf-8")
    (tmp_path / "good.json").write_text('{"synthetic_notice": "SYNTHETIC, not a real person", "x": 1}', encoding="utf-8")
    with pytest.raises(FixtureError):
        read_text("bad.tsv")
    with pytest.raises(FixtureError):
        fixtures.read_json("bad.json")
    assert fixtures.read_json("good.json")["x"] == 1


def test_settings_are_immutable():
    with pytest.raises(Exception):
        DEFAULT_SETTINGS.withdrawal = "keep"  # type: ignore[misc]
    assert isinstance(DEFAULT_SETTINGS, DecisionSettings)
