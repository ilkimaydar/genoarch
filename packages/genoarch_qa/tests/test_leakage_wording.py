"""The leakage gate, the headline-pair check with seeded violations, and the release-note lint."""
from __future__ import annotations

import pytest
from genoarch_qa import leakage, wording
from genoarch_qa.engine import Measurement
from genoarch_qa.models import GoldenCase, LeakageRecord

from . import _helpers as h

NOTICE = "Research use only. SYNTHETIC NOTICE FOR TESTS, not the approved text."


def complete() -> LeakageRecord:
    return LeakageRecord.model_validate(h.record())


def with_intervention() -> LeakageRecord:
    doc = h.record()
    doc["intervention"] = {"kind": "as_of_rerun", "planned": []}
    doc["guard_result"] = {"status": "PASS", "may_publish": "numbers with the overlap strata and the as_of_rerun result beside each headline number",
                           "accuracy_claim_allowed": True, "golden_cases_use": "accuracy"}
    return LeakageRecord.model_validate(doc)


def unstratified() -> LeakageRecord:
    return LeakageRecord.model_validate(h.unstratified_record())


def accuracy_case(record_id="SYNTH-EVAL-001") -> GoldenCase:
    return GoldenCase.model_validate(h.case(use="accuracy", leakage_record_id=record_id))


def regression_case() -> GoldenCase:
    return GoldenCase.model_validate(h.case())


# ---- leakage gate ---------------------------------------------------------------------------------------------------------------------------------
def test_complete_record_and_regression_cases_pass():
    gate = leakage.leakage_gate([regression_case()], [complete()])
    assert (gate.status, gate.reason_code, gate.problems) == ("PASS", None, ())


def test_no_record_is_not_run():
    gate = leakage.leakage_gate([regression_case()], [])
    assert (gate.status, gate.reason_code) == ("NOT_RUN", "NOT_RUN")


def test_an_unstratified_record_abstains_with_its_own_code():
    gate = leakage.leakage_gate([regression_case()], [complete(), unstratified()])
    assert (gate.status, gate.reason_code) == ("NOT_RUN", "LEAKAGE_UNSTRATIFIED")
    assert "SYNTH-EVAL-002" in gate.problems[0] and "1 split unit" in gate.problems[0]


def test_an_accuracy_case_without_a_supplied_record_fails():
    gate = leakage.leakage_gate([accuracy_case("SYNTH-EVAL-009")], [complete()])
    assert gate.status == "FAIL" and "not supplied" in gate.problems[0]


def test_an_accuracy_case_on_a_label_only_record_fails():
    gate = leakage.leakage_gate([accuracy_case()], [complete()])
    assert gate.status == "FAIL" and "regression_only" in gate.problems[0]


def test_an_accuracy_case_on_a_record_with_an_intervention_passes():
    doc = h.record(record_id="SYNTH-EVAL-003")
    record = with_intervention()
    assert leakage.leakage_gate([accuracy_case(record.record_id)], [record]).status == "PASS"
    assert doc["record_id"] == "SYNTH-EVAL-003"


def test_fail_takes_precedence_over_not_run():
    gate = leakage.leakage_gate([accuracy_case()], [complete(), unstratified()])
    assert gate.status == "FAIL"


def test_measurements_for_the_engine():
    assert leakage.leakage_measurement([regression_case()], [complete()], {"p": "1"}).status == "PASS"
    failing = leakage.leakage_measurement([accuracy_case()], [complete()])
    assert (failing.criterion_id, failing.status) == ("EVAL-LEAKAGE", "FAIL")
    unstrat = leakage.leakage_measurement([regression_case()], [unstratified()])
    assert (unstrat.status, unstrat.reason_code) == ("NOT_RUN", "LEAKAGE_UNSTRATIFIED")
    assert leakage.leakage_measurement([], []).reason_code == "NOT_RUN"
    assert isinstance(failing, Measurement)


# ---- the headline pair ---------------------------------------------------------------------------------------------------------------------------
CLEAN = ("With the case's own paper in the index, disease top-1 is 0.613 and gene top-1 is 0.658. With the own paper withheld (strict leave-publication-out), "
         "disease top-1 is 0.232 and gene top-1 is 0.305.")


def codes(text, **kw):
    return [(f.code, f.match) for f in wording.check_headline_pair(text, **kw)]


def test_the_paired_sentence_is_clean():
    assert codes(CLEAN) == []


@pytest.mark.parametrize(("text", "match"), [
    ("Disease top-1 is 0.613 on the test slice.", "0.613"), ("Gene top-1 reaches 0.658.", "0.658"), ("Disease top-1 was 61.3% in the repository.", "61.3%"),
    ("Gene top-1 was 65.8 % in the repository.", "65.8 %"), ("Disease top-1 is about 0.61.", "0.61"), ("Gene top-1 is about 0.66.", "0.66"),
    ("Top-1 for disease is 61% in the README.", "61%")])
def test_a_lone_headline_figure_is_flagged(text, match):
    found = codes(text)
    assert ("HEADLINE_WITHOUT_STRICT", match) in found, found


@pytest.mark.parametrize("text", ["The accuracy was 0.61 in our other model.", "We saw 0.66 here and 61% there.", "Version 10.613 was released.", "x0.6130"])
def test_look_alike_numbers_without_context_are_not_flagged(text):
    assert codes(text) == []


def test_the_strict_figure_must_be_of_the_same_metric():
    text = "Disease top-1 is 0.613 with the own paper in the index. Gene top-1 is 0.305 with the own paper withheld."
    assert ("HEADLINE_WITHOUT_STRICT", "0.613") in codes(text)


def test_the_strict_figure_must_be_near():
    far = "Disease top-1 is 0.613 with the own paper in the index." + " filler" * 200 + " strict figure 0.232"
    assert ("HEADLINE_WITHOUT_STRICT", "0.613") in codes(far)
    assert codes(far, window=2000) == []


@pytest.mark.parametrize("strict", ["0.232", "23.2%", "0.23"])
def test_each_strict_form_counts(strict):
    assert codes(f"Disease top-1 was 0.613 (own paper in the index) against {strict} strict.") == []


def test_an_unlabelled_pair_is_flagged():
    found = codes("Disease top-1 is 0.613 and 0.232.")
    assert found == [("HEADLINE_UNLABELLED", "0.613")]


def test_allowed_lines_are_skipped_and_line_numbers_are_one_based():
    text = "first line\nDisease top-1 is 0.613.\nthird line"
    found = wording.check_headline_pair(text)
    assert [f.line for f in found] == [2]
    assert wording.check_headline_pair(text, allow_lines={2}) == []


def test_findings_come_in_text_order():
    text = "Gene top-1 is 0.658.\n\nDisease top-1 is 0.613."
    assert [f.line for f in wording.check_headline_pair(text)] == [1, 3]


def test_files_and_allowlist(tmp_path):
    bad = tmp_path / "bad.md"
    bad.write_text("Disease top-1 is 0.613.\n", encoding="utf-8")
    good = tmp_path / "good.md"
    good.write_text(CLEAN, encoding="utf-8")
    found = wording.check_headline_pair_files([bad, good])
    assert list(found) == [str(bad)]
    assert wording.check_headline_pair_files([bad], allowlist={str(bad): {1}}) == {}


def test_headline_measurement():
    assert wording.headline_pair_measurement({}, 0).status == "NOT_RUN"
    assert wording.headline_pair_measurement({}, 3).status == "PASS"
    found = {"a.md": wording.check_headline_pair("Disease top-1 is 0.613.")}
    m = wording.headline_pair_measurement(found, 3)
    assert (m.criterion_id, m.status) == ("EVAL-HEADLINE-PAIR", "FAIL") and "a.md line 1" in (m.note or "")


# ---- release-note lint ---------------------------------------------------------------------------------------------------------------------------
HEADINGS = "\n".join(f"## {h_}\n\n- None.\n" for h_ in ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security", "Numbers that moved"))
NOTES = f"# Release notes\n\n{NOTICE}\n\nHPO release 2025-01-01 shown, unaltered.\n\n{HEADINGS}"


def lint(text=NOTES, notice=NOTICE, version="2025-01-01", date="2025-01-01"):
    return [f.code for f in wording.lint_release_notes(text, notice, version, date)]


def test_clean_notes_have_no_findings():
    assert lint() == []


def test_unset_notice_is_reported_and_means_owner_input():
    assert "RUO_NOTICE_UNSET" in lint(notice=None)
    m = wording.lint_measurement(wording.lint_release_notes(NOTES, None, "2025-01-01", "2025-01-01"))
    assert (m.status, m.reason_code) == ("NOT_RUN", "OWNER_INPUT_MISSING")


def test_missing_notice():
    assert "RUO_MISSING" in lint(NOTES.replace(NOTICE, "Some other text."))


@pytest.mark.parametrize("variant", ["Research-use-only.", "For research purposes only.", "research use only", "This is research only software."])
def test_a_variant_wording_is_flagged(variant):
    assert "RUO_VARIANT" in lint(NOTES + f"\n{variant}\n")


def test_the_notice_itself_is_not_a_variant():
    assert "RUO_VARIANT" not in lint(NOTES + f"\n{NOTICE}\n")


def test_hpo_missing_and_altered():
    assert "HPO_MISSING" in lint(NOTES.replace("HPO release 2025-01-01", "The ontology"))
    assert "HPO_ALTERED" in lint(NOTES + "\nHPO moved to 2025-02-02.\n")
    assert "HPO_MISSING" in lint(NOTES.replace("2025-01-01", "2025-02-02", 1))


def test_unset_hpo_pin():
    assert "HPO_PIN_UNSET" in lint(version=None)
    assert wording.lint_measurement(wording.lint_release_notes(NOTES, NOTICE, None, None)).reason_code == "OWNER_INPUT_MISSING"


@pytest.mark.parametrize("heading", ["Added", "Changed", "Deprecated", "Removed", "Fixed", "Security", "Numbers that moved"])
def test_each_required_heading(heading):
    assert "HEADING_MISSING" in lint(NOTES.replace(f"## {heading}\n", f"## {heading} x\n"))


def test_lint_measurement_pass_and_fail():
    assert wording.lint_measurement([]).status == "PASS"
    m = wording.lint_measurement(wording.lint_release_notes(NOTES + "\nresearch only\n", NOTICE, "2025-01-01", "2025-01-01"))
    assert (m.criterion_id, m.status) == ("SL10-RUO-LINT", "FAIL")


def test_sl10_example_notes_lack_the_approved_notice(spec_root):
    text = (spec_root / "SL10_examples" / "release_notes_synthetic.md").read_text(encoding="utf-8")
    found = {f.code for f in wording.lint_release_notes(text, NOTICE, "release B", "2026-12-23")}
    assert "RUO_MISSING" in found and "HEADING_MISSING" not in found
