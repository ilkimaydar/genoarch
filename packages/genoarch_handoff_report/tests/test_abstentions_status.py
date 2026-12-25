"""Abstention records, denials, resolving tokens, detail length, status and replay words, list gaps (AD05, AD08, AD10, AD11, AD14, AD19, AD20, AD25, AD26,
AD27, AD31)."""

import json
from typing import get_args

import pytest
from genoarch_dossier.constants import REVIEW_DECISIONS, S17_TITLES
from genoarch_handoff_report import (
    DEFAULT_PICKS,
    HandoffRefusal,
    composed_status,
    convert_abstention,
    convert_s06_abstention,
    fit_detail,
    fix_denied,
    list_gaps,
    replay_verdict,
    require_cascade_agreement,
    resolve_with,
    s06_stage_word,
    s17_to_dossier_status,
    template_overruns,
    to_skip_code,
)
from genoarch_handoff_report.status import ListGap, assert_subset, cascade_from_gate
from genoarch_mechanism import abstain as s06_abstain
from genoarch_report.constants import SECTION_ORDER
from genoarch_report.model import Decision as S17Decision
from genoarch_schema import ResolveWith
from genoarch_schema.runs import Denial
from handoff_helpers import example_input


def test_s07_abstention_converts_and_keeps_its_code():
    record = example_input()["s07_output"]["abstentions"][0]
    converted = convert_abstention(record, "S07")
    assert converted.abstention.code == "S07-ABSTAIN-POWER" and converted.abstention.reason.value == "below_threshold"
    assert converted.abstention.resolves_with[0].action == "deeper_rna_coverage"


def test_a_code_without_a_table_row_fails_closed():
    with pytest.raises(HandoffRefusal) as caught:
        convert_abstention({"code": "NEW_STAGE_CODE", "message": "A message that is long enough to count.", "resolves_with": []}, "S06")
    assert caught.value.code == "HR-REASON-UNMAPPED" and caught.value.detail_code
    with pytest.raises(HandoffRefusal):  # consent_missing is a denial, not an abstention reason: it has no row on purpose
        convert_abstention({"reason": "consent_missing", "detail": "A sentence.", "statistic": None, "next_action": "give_consent"}, "S08")


def test_licence_gate_becomes_a_denial_not_an_abstention():
    converted = convert_abstention(s06_abstain.licence_gate("spliceai").model_dump(mode="json"), "S06")
    assert converted.abstention is None and isinstance(converted.denial, Denial)


def test_s06_sentences_become_tokens_with_the_message_kept_as_detail():
    item = s06_abstain.family_coverage_low("GENE_B", ["splice"], {"expression": None}, 2).model_dump(mode="json")
    converted = convert_s06_abstention(item)
    assert converted.abstention.resolves_with[0].action == "rna_seq_accessible_tissue"
    assert converted.abstention.detail == item["message"]
    token, detail = resolve_with("RNA-seq from a clinically accessible tissue of the patient", 2)
    assert isinstance(token, ResolveWith) and token.quantity == 2 and detail.startswith("RNA-seq")
    with pytest.raises(HandoffRefusal):  # a sentence without a registered token is refused, never guessed
        resolve_with("add a single-cell or fetal dataset of the affected tissue")
    with pytest.raises(HandoffRefusal):
        convert_s06_abstention({"code": "FAMILY_COVERAGE_LOW", "message": "x" * 20, "resolves_with": [{"action": "an unregistered sentence"}]})


def test_detail_limit_is_enforced_not_cut():
    assert fit_detail("x" * 300) == "x" * 300
    with pytest.raises(HandoffRefusal):
        fit_detail("x" * 301)
    messages = {
        "tissue": s06_abstain.tissue_not_covered("GENE_A", ["whole blood"], ["neuron"], "neonatal_onset").message,
        "family": s06_abstain.family_coverage_low("GENE_B", ["splice"], {"expression": None}, 2).message,
        "inconclusive": s06_abstain.inconclusive("GENE_A", -0.2, 0.4, ["organism"]).message,
        "withheld": s06_abstain.implausible_withheld("GENE_A", -2.0, 12, "stratum_x").message,
        "licence": s06_abstain.licence_gate("spliceai").message,
    }
    over = template_overruns(messages)
    assert set(over) == {name for name, text in messages.items() if len(text) > 300}  # the helper and the rule agree for every real S06 message
    for name, text in messages.items():  # and the converter agrees with the helper: an overlong message is refused, a fitting one converts
        code = {
            "tissue": "TISSUE_NOT_COVERED",
            "family": "FAMILY_COVERAGE_LOW",
            "inconclusive": "INCONCLUSIVE",
            "withheld": "IMPLAUSIBLE_WITHHELD",
            "licence": "LICENCE_GATE",
        }[name]
        record = {"code": code, "message": text, "resolves_with": []}
        if name in over:
            with pytest.raises(HandoffRefusal) as caught:
                convert_abstention(record, "S06")
            assert caught.value.code == "HR-DETAIL-LONG"
        else:
            convert_abstention(record, "S06")


def test_denied_envelope_loses_abstention_hash_and_cascade_and_gains_a_denial():
    old = {
        "status": "DENIED",
        "cascade_status": "ABSTAINED",
        "abstention": {"reason": "consent_missing", "detail": "Consent is not on record."},
        "output_hash": "sha256:" + "0" * 64,
        "pins": [],
    }
    fixed = fix_denied(old)
    assert "abstention" not in fixed and "output_hash" not in fixed and "cascade_status" not in fixed
    assert fixed["denial"]["code"] == "GOV_ATTESTATION_REQUIRED" and fixed["denial"]["detail"] == "Consent is not on record."
    answered = {"status": "ANSWERED", "output_hash": "sha256:" + "1" * 64}
    assert fix_denied(answered) == answered


def test_cascade_status_is_derived_from_the_gate_and_compared():
    gate = {"answered": True}
    assert cascade_from_gate(gate) == "ANSWERED" and cascade_from_gate({"answered": False}) == "ABSTAINED"
    assert require_cascade_agreement(gate, {"cascade_status": "ANSWERED"}) == "ANSWERED"
    with pytest.raises(HandoffRefusal) as caught:
        require_cascade_agreement(gate, {"cascade_status": "ABSTAINED"})
    assert caught.value.code == "HR-CASCADE-DISAGREE"
    for bad in ("yes", 1, None):
        with pytest.raises(HandoffRefusal):
            cascade_from_gate({"answered": bad})


def test_status_words_map_through_the_interop_table_or_fail_closed():
    assert composed_status("answered").completeness == "complete" and composed_status("candidate").completeness == "partial"
    assert composed_status("abstained").status.value == "ABSTAINED"
    with pytest.raises(HandoffRefusal):
        composed_status("probable")
    verdicts = [{"verdict": "unassessable"}, {"verdict": "plausible"}]
    assert (
        s06_stage_word(verdicts) == "partial"
        and s06_stage_word([{"verdict": "unassessable"}]) == "abstained"
        and s06_stage_word([{"verdict": "plausible"}]) == "complete"
    )
    with pytest.raises(HandoffRefusal):
        s06_stage_word([])


def test_skip_and_replay_words():
    code, detail = to_skip_code("not_requested", "no RNA data in this run")
    assert code.value == "branch_not_taken" and detail.startswith("was not_requested")
    assert to_skip_code("no_case")[0].value == "input_unavailable"
    with pytest.raises(HandoffRefusal):
        to_skip_code("other")
    assert [replay_verdict(w).value for w in ("identical", "differs", "cannot_replay")] == ["identical", "mismatch", "replay_impossible"]
    with pytest.raises(HandoffRefusal):  # a run on other inputs is a new run, not a replay
        replay_verdict("not_comparable_input_differs")


def test_s17_verdict_to_dossier_status_is_a_word_table_not_a_model_choice():
    assert s17_to_dossier_status("answered") == {"status": "REPORTED", "caveat": None}
    assert s17_to_dossier_status({"status": "candidate"}) == {"status": "REPORTED", "caveat": "candidate_not_answered"}
    assert s17_to_dossier_status("abstained")["status"] == "ABSTAINED"
    with pytest.raises(HandoffRefusal):
        s17_to_dossier_status("unknown_word")


def test_the_two_spec_lists_that_must_agree_do_agree_today():
    assert list_gaps(SECTION_ORDER, S17_TITLES) == {"only_in_first": [], "only_in_second": []}
    assert_subset(REVIEW_DECISIONS, get_args(S17Decision))
    with pytest.raises(ListGap) as caught:
        assert_subset(["candidate", "invented_word"], get_args(S17Decision))
    assert caught.value.gaps == ["invented_word"]


def test_every_picks_table_default_is_json_clean():
    """No `default=` hook: a hook turns any object into text, so a value that is not JSON could never fail this test (VER18-033)."""
    dumped = json.dumps({k: dict(v) if hasattr(v, "items") else v for k, v in vars(DEFAULT_PICKS).items()})
    assert json.loads(dumped)["no_disease_text"] == "no disease linked"
