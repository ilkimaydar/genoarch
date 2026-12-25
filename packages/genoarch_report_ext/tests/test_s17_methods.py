"""S17-12: methods text, reference file and checklists, link-out only (S17 section 4.7)."""

import pytest
from genoarch_report import scan_text
from genoarch_report_ext import s17_methods as methods
from genoarch_report_ext.errors import ExtRefused

from .helpers import s17_report


def test_the_methods_block_prints_versions_and_attributions_verbatim_and_lists_author_only_items():
    report = s17_report()
    out = methods.render_methods(report)
    for pin in report["pins"]:
        assert pin["attribution"] in out["text"] and pin["version_label"] in out["text"] and pin["published_at"] in out["text"]
    assert "were not composed" in out["text"] and out["author_only_items"] == report["methods"]["author_only_items"]
    assert "compliant" not in out["text"].lower() and scan_text(out["text"]) == []
    assert out == methods.render_methods(s17_report())  # deterministic


def test_missing_data_and_abstentions_are_stated_even_when_empty():
    report = s17_report()
    report["pins"], report["coverage"], report["abstention_ledger"] = [], {"rows": []}, []
    out = methods.render_methods(report)
    assert methods.NO_PINS in out["text"] and "coverage is unknown" in out["text"] and "0 ledger entries" in out["text"]


def test_a_report_without_its_blocks_or_with_a_bad_pin_is_refused():
    for key in ("pins", "methods", "header"):
        report = s17_report()
        del report[key]
        with pytest.raises(ExtRefused) as caught:
            methods.render_methods(report)
        assert caught.value.code == "REPORT_SHAPE"
    report = s17_report()
    del report["pins"][0]["attribution"]
    with pytest.raises(ExtRefused) as bad_pin:
        methods.render_methods(report)
    assert bad_pin.value.code == "PIN_FIELD_MISSING"


def test_text_that_matches_the_wording_lint_is_not_released():
    report = s17_report()
    report["pins"][0]["attribution"] = "the candidate gene was ruled out"
    with pytest.raises(ExtRefused) as caught:
        methods.render_methods(report)
    assert caught.value.code == "METHODS_LINT"


@pytest.mark.parametrize("standard,n", [("TRIPOD+AI", 27), ("TRIPOD-LLM", 19)])
def test_a_checklist_is_a_link_out_skeleton_that_never_says_satisfied(standard, n):
    out = methods.checklist(standard)
    assert out["n_items"] == n == len(out["items"]) and out["link"].startswith("https://doi.org/10.")
    assert {i["status"] for i in out["items"]} == {"NOT_ASSESSED"} and {i["text"] for i in out["items"]} == {methods.ITEM_TEXT}
    assert out["licence_status"] == "UNVERIFIED" and "never states that a checklist is satisfied" in out["statement"]
    assert "satisfied" not in str([i for i in out["items"]]).lower()


def test_an_unknown_standard_is_refused():
    for name in ("STARD", "", "tripod+ai"):
        with pytest.raises(ExtRefused) as caught:
            methods.checklist(name)
        assert caught.value.code == "STANDARD_UNKNOWN"


def test_references_are_written_from_rows_sorted_and_never_invented():
    text = methods.render_references(methods.standard_references())
    assert text.index("@misc{LLM25") < text.index("@misc{TR24") and "doi = {10.1136/bmj-2023-078378}" in text and "title = " not in text
    for bad in (
        {"key": "9x", "doi": "10.1000/x"},
        {"key": "ok", "doi": "doi:10.1000/x"},
        {"key": "ok", "doi": "10.1000/x", "note": "a{b"},
        {"doi": "10.1000/x"},
        "row",
    ):
        with pytest.raises(ExtRefused) as caught:
            methods.render_references([bad])  # type: ignore[list-item]
        assert caught.value.code == "REFERENCE_INVALID"


def test_a_report_of_the_wrong_type_or_with_a_malformed_stage_row_is_refused():
    for bad in ("report", None, 3):
        with pytest.raises(ExtRefused) as caught:
            methods.render_methods(bad)  # type: ignore[arg-type]
        assert caught.value.code == "REPORT_SHAPE"
    report = s17_report()
    report["methods"]["stages"][0] = {"stage": "S01"}
    with pytest.raises(ExtRefused) as stage:
        methods.render_methods(report)
    assert stage.value.code == "REPORT_SHAPE"
    report = s17_report()
    report["cascade"]["stage_ledger"][0] = {"stage": "S01"}
    with pytest.raises(ExtRefused) as ledger:
        methods.render_methods(report)
    assert ledger.value.code == "REPORT_SHAPE"
