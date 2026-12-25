"""S17-10: the Phenopacket fragment and its opt-in gate (S17 section 4.4; owner decision D-SF4-3)."""

import pytest
from genoarch_report_ext import s17_fragment as frag
from genoarch_report_ext.decisions import Settings
from genoarch_report_ext.errors import ExtRefused

from .helpers import optin, s17_report


def test_the_report_export_equals_a_rebuild_and_follows_the_fixed_rules():
    report = s17_report()
    assert frag.check_fragment(report, report["exports"]) == []
    rows = frag.build_fragment(report)["phenopacket_interpretations"]
    assert [r["interpretationStatus"] for r in rows] == ["CANDIDATE", "UNKNOWN_STATUS", "UNKNOWN_STATUS"]  # live, stale, not reviewed
    assert [r["variantInterpretation"]["acmgPathogenicityClassification"] for r in rows] == ["UNCERTAIN_SIGNIFICANCE", "NOT_PROVIDED", "NOT_PROVIDED"]
    assert {r["variantInterpretation"]["therapeuticActionability"] for r in rows} == {"UNKNOWN_ACTIONABILITY"}
    assert frag.build_fragment(report)["progressStatus"] == "IN_PROGRESS"


def test_release_needs_the_opt_in_and_carries_the_label_and_the_validator_statement():
    report = s17_report()
    out = frag.release_fragment(report, optin(report))
    assert out["status"] == "RELEASED" and len(out["fragment_digest"]) == 64 and "was not run" in out["validator"]
    assert out["default_assumed"][0]["decision_id"] == "D-SF4-3" and out["default_assumed"][0]["label"] == "DEFAULT_ASSUMED"
    with pytest.raises(ExtRefused) as caught:
        frag.release_fragment(report)
    assert caught.value.code == "OPTIN_REQUIRED"


@pytest.mark.parametrize("over", [{"actor_type": "service"}, {"scope": "other"}, {"investigator_ref": ""}, {"investigator_ref": 7}, {"decided_at": "tomorrow"}])
def test_an_opt_in_that_is_not_a_persons_record_is_refused(over):
    report = s17_report()
    with pytest.raises(ExtRefused) as caught:
        frag.release_fragment(report, optin(report, **over))
    assert caught.value.code == "OPTIN_INVALID"
    with pytest.raises(ExtRefused):
        frag.release_fragment(report, "yes")


def test_an_opt_in_for_other_content_is_stale():
    report = s17_report()
    with pytest.raises(ExtRefused) as caught:
        frag.release_fragment(report, optin(report, report_content_digest="sha256:" + "0" * 64))
    assert caught.value.code == "OPTIN_STALE"


def test_a_changed_fragment_is_refused_with_a_code_and_no_value():
    report = s17_report()
    cases = {
        "FRAGMENT_FORBIDDEN_KEY": lambda f: f["phenopacket_interpretations"][0].update(diagnosis="x"),
        "FRAGMENT_PROGRESS": lambda f: f.update(progressStatus="SOLVED"),
        "FRAGMENT_DIFFERS": lambda f: f["phenopacket_interpretations"][1].update(interpretationStatus="CANDIDATE"),
    }
    for code, change in cases.items():
        broken = s17_report()["exports"]
        change(broken)
        assert code in frag.check_fragment(report, broken)
        bad_report = s17_report()
        bad_report["exports"] = broken
        with pytest.raises(ExtRefused) as caught:
            frag.release_fragment(bad_report, optin(bad_report))
        assert caught.value.code == "FRAGMENT_INVALID" and "x" not in str(caught.value).split(":")[0]
    assert frag.check_fragment(report, "text") == ["FRAGMENT_SHAPE"]
    assert frag.check_fragment(report, {"phenopacket_interpretations": 1}) == ["FRAGMENT_SHAPE"]


def test_a_decision_word_that_the_default_does_not_export_is_refused():
    report = s17_report()
    report["variants"][0]["investigator_review"]["decision"] = "causative"
    with pytest.raises(ExtRefused) as caught:
        frag.build_fragment(report)
    assert caught.value.code == "FRAGMENT_INVALID"
    report["variants"][0]["investigator_review"]["decision"] = "rejected"
    assert frag.build_fragment(report)["phenopacket_interpretations"][0]["interpretationStatus"] == "REJECTED"


def test_a_report_without_its_blocks_is_refused_and_level_two_words_are_not_built():
    with pytest.raises(ExtRefused) as caught:
        frag.build_fragment({"header": {}, "variants": []})
    assert caught.value.code == "REPORT_SHAPE"
    with pytest.raises(ExtRefused) as not_built:
        frag.build_fragment(s17_report(), settings=Settings(sf4_fragment_status_words="level2_diagnosis"))
    assert not_built.value.code == "OPTION_NOT_BUILT"


def test_a_report_without_exports_gets_a_rebuilt_fragment():
    report = s17_report()
    del report["exports"]
    assert frag.release_fragment(report, optin(report))["fragment"] == frag.build_fragment(report)


def test_a_report_of_the_wrong_type_is_refused():
    for call in (frag.build_fragment, frag.release_fragment):
        with pytest.raises(ExtRefused) as caught:
            call("report")  # type: ignore[arg-type]
        assert caught.value.code == "REPORT_SHAPE"
