"""The assessment glue object: golden bytes, fail-closed paths, declines, the allow-list route and the owner choices."""
import hashlib
import json

import pytest
from genoarch_intake.ledger import DeclineRecord
from genoarch_intake_ext import (
    AdapterPolicy,
    GeneAllowList,
    assess,
    assess_document,
    assessment_digest,
    assessment_text,
)
from genoarch_schema import canonical_json

from ._helpers import GOLDEN_PATH, example_models, form, held, triaged


def test_the_example_form_gives_the_golden_bytes():
    assert assessment_text(assess_document(form())) == GOLDEN_PATH.read_text(encoding="utf-8")


def test_the_digest_is_the_sha256_of_the_canonical_text_and_the_run_is_repeatable():
    first, second = assess_document(form()), assess_document(form())
    assert assessment_text(first) == assessment_text(second)
    assert assessment_digest(first) == "sha256:" + hashlib.sha256(canonical_json(first).encode("utf-8")).hexdigest() == assessment_digest(second)


def test_the_example_assessment_says_what_each_part_does():
    out = assess_document(form())
    assert out.verdict == "READY_WITH_LIMITS" and out.abstention is None and out.intake_supplied and out.synthetic_notice == "SYNTHETIC, not a real person"
    assert out.s03.abstention is not None and out.s03.abstention.code == "ADAPT_ANCESTRY_FROM_LAB_UNMAPPED"
    assert out.s02.coverage_unknown_test_ids == ["T02"] and out.s04.prior_reports[0].variant_id == "V01"
    assert out.handoff.counts == {"ABSTAINED": 1, "MAPPED": 2} and [r.variant_id for r in out.reinterpretation][:1] == ["V01"]
    assert out.restart.restart_from == ["S01", "S03", "S04"] and out.restart.era_outcomes == {"NOT_COMPUTED": 2}
    assert "not a probability" in out.notice


def test_a_declined_question_is_not_asked_again_but_stays_in_the_record():
    out = assess_document(form())
    assert out.suppressed_request_codes == ["ASK_PARENTS"]
    assert not [i for i in out.next_evidence.items if i.detail.startswith("ASK_PARENTS")]
    case, intake, _result = example_models()
    without = assess(case, intake)
    assert [i for i in without.next_evidence.items if i.detail.startswith("ASK_PARENTS")] and without.suppressed_request_codes == []


def test_a_closed_gate_holds_every_feed_and_still_lists_the_gate_request_first():
    case, intake, _result = held()
    out = assess(case, intake)
    assert out.verdict == "HOLD" and out.abstention is not None and out.abstention.code == "HOLD_F1_GATE"
    codes = {out.s01.abstention.code, out.s02.abstention.code, out.s03.abstention.code, out.s04.abstention.code, out.s08.abstention.code}
    assert codes == {"ADAPT_INTAKE_HELD"}
    assert out.next_evidence.items[0].detail.startswith("ASK_F1_GATE")


def test_no_intake_fails_closed_without_a_hand_off():
    case, _intake, _result = triaged()
    out = assess(case, None)
    assert out.verdict == "HOLD" and out.intake_supplied is False and out.handoff.outcomes == [] and out.s04.abstention is not None


def test_a_gene_off_the_allow_list_holds_the_case_as_a_schema_failure_with_the_path_only():
    case, intake, _result = example_models()
    out = assess(case, intake, allow=GeneAllowList.from_symbols("synthetic-genes-1", ["GENEA", "GENEB"]))
    assert out.verdict == "HOLD" and out.abstention is not None and out.abstention.code == "HOLD_SCHEMA"
    assert out.abstention.fields == ["intake.prior_variants.2.gene"] and "GENEC" not in assessment_text(out)
    assert out.spec_hash is None and out.s01.abstention is not None


def test_another_policy_value_changes_the_assessment():
    case, intake, _result = example_models()
    base, other = assess(case, intake), assess(case, intake, policy=AdapterPolicy(ancestry_from_lab="AS_UNKNOWN"))
    assert base.s03.abstention is not None and other.s03.abstention is None and assessment_text(base) != assessment_text(other)
    refuse = assess(case, intake, policy=AdapterPolicy(s05_new_values="REFUSE"))
    assert refuse.next_evidence.items == [] and base.next_evidence.items
    assert [a.value for a in other.assumptions if a.setting == "ancestry_from_lab"] == ["AS_UNKNOWN"]


def test_the_assumptions_are_listed_with_their_label_in_the_output():
    out = json.loads(assessment_text(assess_document(form())))
    assert len(out["assumptions"]) == 5 and {a["label"] for a in out["assumptions"]} == {"DEFAULT_ASSUMED"}


def test_a_form_without_the_synthetic_notice_is_refused():
    doc = form()
    del doc["synthetic_notice"]
    with pytest.raises(ValueError):
        assess_document(doc)
    with pytest.raises(ValueError):
        assess_document({**form(), "synthetic_notice": "a real person"})


def test_a_form_without_a_reference_leaves_the_hand_off_unmapped():
    doc = form()
    for key in ("reference", "snapshot", "run_utc"):
        del doc[key]
    out = assess_document(doc)
    assert {o.code for o in out.handoff.outcomes if o.variant_id in ("V01", "V02")} == {"HANDOFF_NO_TRANSCRIPT_SNAPSHOT"}


def test_a_decline_of_an_undeclinable_item_is_refused_by_the_ledger_model():
    with pytest.raises(ValueError):
        DeclineRecord(key="f1_gate")
