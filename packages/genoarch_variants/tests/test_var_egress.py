"""The egress screen (S02 section 4.1): lint of the report, the governance gate at level E0 and the privacy detector over the report's own sentences."""

import json
from datetime import datetime, timezone

import pytest
from genoarch_variants import EgressViolation, assert_egress_safe, lint_report, screen_report
from genoarch_variants import egress as egress_module
from var_helpers import EXAMPLES, run_example

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
RECORD = json.loads((EXAMPLES / "gov" / "cgr_c1_deidentified.synthetic.json").read_text(encoding="utf-8"))


def piece(*parts):
    return "".join(parts)  # secret-looking strings are built at run time, never written whole


@pytest.mark.parametrize("key", sorted(egress_module.FORBIDDEN_KEYS))
def test_every_forbidden_key_is_found_even_when_nested_in_a_list_or_a_map(key):
    assert lint_report({"a": [{"b": {key: 1}}]}) == [f"FORBIDDEN_KEY at .a[0].b.{key}"]
    assert lint_report({key.upper(): 1}) == [f"FORBIDDEN_KEY at .{key.upper()}"]


def test_text_that_looks_like_a_variant_or_a_position_is_refused():
    assert lint_report({"t": "see 1-100-G-A"}) == ["VARIANT_TEXT at .t"]
    assert lint_report({"t": "chr1:12345 is odd"}) == ["VARIANT_TEXT at .t"]
    assert lint_report({"t": "the mean depth is 42 and Ti/Tv is 3.1"}) == []


def test_a_digest_is_refused_except_at_the_two_places_the_schema_allows():
    digest = piece("ab" * 32)
    assert lint_report({"t": digest}) == ["DIGEST at .t"]
    assert lint_report({"resources": [{"sha256": digest}]}) == []
    assert lint_report({"record_qc": {"thresholds_hash": digest}}) == []
    assert lint_report({"record_qc": {"other_hash": digest}}) == ["DIGEST at .record_qc.other_hash"]


def test_forbidden_strings_such_as_original_sample_names_are_refused():
    assert lint_report({"x": "hello CANARY_NAME"}, forbidden=["CANARY_NAME"]) == ["FORBIDDEN_STRING in report"]
    assert lint_report({"x": "clean"}, forbidden=["CANARY_NAME", ""]) == []


def test_assert_egress_safe_raises_with_the_problem_class_only():
    with pytest.raises(EgressViolation) as caught:
        assert_egress_safe({"genotype": "0/1"})
    assert "FORBIDDEN_KEY" in str(caught.value) and "0/1" not in str(caught.value)


def test_the_example_reports_are_clean_and_pass_the_governance_and_privacy_gates():
    for name in ("synthetic_single_grch38.vcf", "synthetic_trio_grch38.vcf", "synthetic_conflict_rewritten_header.vcf"):
        run = run_example(name, governance_record=RECORD, now=NOW)
        assert run.egress.ok is True and run.egress.problems == () and run.egress.gov_verdict == "allow"
        assert lint_report(json.loads(run.report_json), forbidden=list(run.variant_set.sample_map.values()) if run.variant_set else []) == []


def test_the_gate_refuses_a_record_that_is_not_active_or_was_changed():
    for change in ({"status": "revoked"}, {"status": "draft"}, {"data_class": "C3"}):
        outcome = screen_report({"verdict": "pass"}, governance_record=dict(RECORD, **change), now=NOW)
        assert outcome.ok is False and outcome.gov_verdict == "deny" and outcome.problems == ("GOVERNANCE_GATE did not allow level E0",)


def test_a_bad_record_or_clock_fails_closed_and_the_message_holds_no_record_content():
    for record, now in (({"canary_field": "a record"}, NOW), (RECORD, "not a time")):
        outcome = screen_report({"verdict": "pass"}, governance_record=record, now=now)
        assert outcome.ok is False
        assert "canary_field" not in " ".join(outcome.problems) and "a record" not in " ".join(outcome.problems)


def test_the_privacy_request_has_no_case_content_and_names_the_step():
    request = egress_module.privacy_request(RECORD, [{"id": "abstention_0", "lang": "en", "text": "Nothing was sent off your device."}], "2026-12-25")
    assert request["dest"] == {"step": "E0", "service": "local", "payload": "hpo"} and request["gov"]["contains"]["genotype_data"] in (True, False)
    assert request["fields"] == {} and request["texts"][0]["id"] == "abstention_0"


def test_report_sentences_hold_no_name_class_spans():
    run = run_example("synthetic_conflict_rewritten_header.vcf", governance_record=RECORD, now=NOW)
    assert run.egress.privacy_classes == ()
    assert "SYN_SAMPLE_ONE" not in run.report_json
