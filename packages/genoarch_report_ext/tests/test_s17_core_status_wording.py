"""S17-1 (shared core and pin boundary), S17-3 (status hand-off) and S17-5 (outside-use gate and corpus runner)."""

import pytest
from genoarch_report import template_digest
from genoarch_report_ext import s17_core, s17_status, s17_wording
from genoarch_report_ext.decisions import Settings
from genoarch_report_ext.errors import ExtRefused

from .helpers import s17_report

PIN = {
    "pin_id": 41,
    "resource": "hpo",
    "version_label": "v2026-09-01",
    "published_at": "2026-09-01",
    "retrieved_at": "2026-12-01",
    "date_quality": "exact",
    "licence_class": "B",
    "attribution_req": "Human Phenotype Ontology, release v2026-09-01 (synthetic attribution string)",
}


def test_the_notice_is_the_one_shared_copy_and_the_copy_option_is_not_built():
    assert s17_core.shared_notice_ok() is True
    with pytest.raises(ExtRefused) as caught:
        s17_core.shared_notice_ok(Settings(s17_core="copy"))
    assert caught.value.code == "OPTION_NOT_BUILT"


def test_a_pin_maps_by_name_and_says_what_has_no_place_in_the_other_shape():
    out = s17_core.input_pin_to_ref(PIN)
    assert out["ref"]["resource_id"] == "hpo" and out["ref"]["pin_id"] == 41 and out["ref"]["published_at"] == "2026-09-01"
    assert out["ref"]["date_quality"] is None and out["date_quality_unmapped"] is True  # `exact` has no verified counterpart
    assert out["dropped"] == ["licence_class", "attribution_req"] and out["default_assumed"][0]["decision_id"] == "D-S17-1"
    release = s17_core.input_pin_to_ref({**PIN, "date_quality": "release"})
    assert release["ref"]["date_quality"] == "release" and release["date_quality_unmapped"] is False
    assert s17_core.input_pin_to_ref({k: v for k, v in PIN.items() if k != "date_quality"})["date_quality_unmapped"] is False


@pytest.mark.parametrize(
    "bad", [None, "pin", {}, {**PIN, "pin_id": 0}, {**PIN, "published_at": "2026-13-45"}, {k: v for k, v in PIN.items() if k != "resource"}]
)
def test_a_pin_that_the_schema_rejects_is_refused_without_its_values(bad):
    with pytest.raises(ExtRefused) as caught:
        s17_core.input_pin_to_ref(bad)
    assert caught.value.code == "PIN_FIELD_MISSING" and "2026-13-45" not in str(caught.value)


def test_going_back_needs_a_table_and_a_retrieval_date_from_the_caller():
    from genoarch_schema.stage import PinRef

    ref = PinRef(**s17_core.input_pin_to_ref(PIN)["ref"])
    back = s17_core.ref_to_input_pin(ref, attribution_by_resource={"hpo": PIN["attribution_req"]}, class_by_resource={"hpo": "B"}, retrieved_at="2026-12-01")
    assert {k: v for k, v in back.items()} == {k: v for k, v in PIN.items() if k != "date_quality"}
    with pytest.raises(ExtRefused) as unknown:
        s17_core.ref_to_input_pin(ref, attribution_by_resource={}, class_by_resource={"hpo": "B"}, retrieved_at="2026-12-01")
    assert unknown.value.code == "PIN_ATTRIBUTION_UNKNOWN"
    with pytest.raises(ExtRefused) as no_date:
        s17_core.ref_to_input_pin(ref, attribution_by_resource={"hpo": "a"}, class_by_resource={"hpo": "B"}, retrieved_at="")
    assert no_date.value.code == "PIN_FIELD_MISSING"


def test_the_hand_off_is_a_word_with_no_number_and_lists_the_s08_gap():
    out = s17_status.status_handoff(s17_report())
    assert out["status"] == "candidate" and out["composed_guarantee"] == "none_claimed" and out["ceiling_known"] is True
    assert out["s09"] == {"status_word": "candidate", "diagnosis_confidence": None, "number": None}
    assert out["s08"]["gap_listed"] is True and out["s08"]["gap_text"] == s17_status.GAP_TEXT
    assert out["default_assumed"][0]["label"] == "DEFAULT_ASSUMED"
    numbers = [v for v in out.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    assert numbers == []


def test_no_gap_when_the_composed_status_equals_the_ceiling_and_an_unknown_s08_word_leaves_the_ceiling_unknown():
    report = s17_report()
    report["verdict"]["status"] = "answered"
    assert s17_status.status_handoff(report)["s08"]["gap_listed"] is False
    report["verdict"]["s08_routing_status"] = "SOMETHING_ELSE"
    out = s17_status.status_handoff(report)
    assert out["ceiling_known"] is False and out["s08"]["gap_listed"] is False


def test_a_status_above_the_ceiling_is_refused_and_a_bad_report_or_option_is_refused(monkeypatch):
    monkeypatch.setitem(s17_status.S08_CEILING, "WITHHELD", "candidate")
    report = s17_report()
    report["verdict"].update(status="answered", s08_routing_status="WITHHELD")
    with pytest.raises(ExtRefused) as caught:
        s17_status.status_handoff(report)
    assert caught.value.code == "STATUS_RAISED"
    for bad in ({}, {"verdict": {"status": "diagnosed"}}, "x"):
        with pytest.raises(ExtRefused) as shape:
            s17_status.status_handoff(bad)  # type: ignore[arg-type]
        assert shape.value.code == "REPORT_SHAPE"
    with pytest.raises(ExtRefused) as option:
        s17_status.status_handoff(s17_report(), settings=Settings(s17_status_composer="s08_reevaluates"))
    assert option.value.code == "OPTION_NOT_BUILT"


def review(**over):
    base = {
        "actor_type": "human_session",
        "scope": s17_wording.REVIEW_SCOPE,
        "reviewer_ref": "acct-synth-01",
        "template_digest": template_digest(),
        "decided_at": "2026-12-25T10:00:00Z",
    }
    base.update(over)
    return base


def test_outside_use_stays_closed_by_default_and_opens_only_with_the_setting_and_a_current_record():
    assert s17_wording.outside_use()["reason"] == "INTERNAL_ONLY_UNTIL_REVIEWED" and s17_wording.outside_use()["allowed"] is False
    assert s17_wording.outside_use(review())["allowed"] is False  # a record alone does not open it: the owner's setting does
    reviewed = Settings(s17_outside_use="reviewed_by_counsel")
    assert s17_wording.outside_use(settings=reviewed)["reason"] == "REVIEW_RECORD_MISSING"
    assert s17_wording.outside_use(review(), settings=reviewed)["allowed"] is True
    assert s17_wording.outside_use(review(), settings=reviewed)["default_assumed"][0]["label"] == "CHOSEN"


@pytest.mark.parametrize("over", [{"actor_type": "service"}, {"scope": "x"}, {"reviewer_ref": ""}, {"template_digest": "0" * 64}, {"decided_at": "soon"}])
def test_a_wrong_review_record_is_refused_even_under_the_default(over):
    with pytest.raises(ExtRefused) as caught:
        s17_wording.outside_use(review(**over))
    assert caught.value.code == "REVIEW_RECORD_INVALID"


def test_the_corpus_runner_counts_recall_and_false_refusals_of_the_corpus_only():
    cases = [
        {"id": "c1", "text": "The candidate gene was ruled out.", "expected": "refuse"},
        {"id": "c2", "text": "Coverage was assessed with gaps.", "expected": "allow"},
        {"id": "c3", "text": "Dose-response curves were not used.", "expected": "allow"},
        {"id": "c4", "text": "A plain sentence about versions.", "expected": "refuse"},
    ]
    out = s17_wording.run_corpus(cases)
    assert out["n_refuse_cases"] == 2 and out["n_refused_correctly"] == 1 and out["recall"] == 0.5 and out["missed_ids"] == ["c4"]
    assert out["false_refusal_ids"] == ["c3"] and out["n_false_refusals"] == 1 and "this corpus only" in out["scope"]
    assert s17_wording.run_corpus([cases[1]])["recall"] is None


@pytest.mark.parametrize(
    "bad",
    [
        [],
        "text",
        None,
        [{"id": "a", "text": "t"}],
        [{"id": "a", "text": "t", "expected": "maybe"}],
        [{"id": 1, "text": "t", "expected": "allow"}],
        [{"id": "a", "text": "t", "expected": "allow"}, {"id": "a", "text": "u", "expected": "allow"}],
        ["row"],
    ],
)
def test_a_corpus_that_is_not_a_list_of_cases_is_refused(bad):
    with pytest.raises(ExtRefused) as caught:
        s17_wording.run_corpus(bad)
    assert caught.value.code == "CORPUS_INVALID"
