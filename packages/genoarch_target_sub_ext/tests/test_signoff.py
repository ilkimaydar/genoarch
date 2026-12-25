"""SB9-13: the sign-off drill and the share gate (OWNER SB9-D2, OD-056; DEFAULT_ASSUMED). Reviewer-signed rows stay unsigned and partner_share is refused."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_target.s9b_reach import ReachRuleTable
from genoarch_target_sub_ext.reach_seeds import seed_table
from genoarch_target_sub_ext.settings import CHOICE_LABEL, DEFAULT_LABEL, DEFAULT_SETTINGS
from genoarch_target_sub_ext.signoff import (
    DRILL_PREFIX,
    ROLE_9B,
    ROLE_9C,
    ROLE_DIFF,
    Signature,
    effective_table,
    is_drill_ref,
    run_drill,
    share_gate,
    signed_copy,
    table_diff,
    unsigned_rows,
)

from ._helpers import example_doc, report

REVIEWER = Signature(ROLE_9B, "SYNTH-REVIEW-0001", "2026-12-25")
SECOND = Signature(ROLE_DIFF, "SYNTH-REVIEW-0002", "2026-12-25")
REAL = Signature(ROLE_9B, "REF-0001", "2026-12-25")  # not a drill reference; stands for a person's record that a caller would pass
RECORDED = DEFAULT_SETTINGS.with_values(od_056_review_recorded=True)


def _doc():
    return copy.deepcopy(example_doc()["reach"])


def _table() -> ReachRuleTable:
    return seed_table(_doc()["seed"])


def test_a_drill_reference_begins_with_the_prefix_and_nothing_else_is_one():
    assert DRILL_PREFIX == "SYNTH-" and is_drill_ref("SYNTH-REVIEW-0001")
    assert not is_drill_ref("REF-0001") and not is_drill_ref("") and not is_drill_ref(None)
    assert {ROLE_9B, ROLE_9C, ROLE_DIFF} == {"expert_reviewer", "geneticist", "second_person"}


def test_a_signature_needs_an_iso_date():
    with pytest.raises(ValueError):
        Signature(ROLE_9B, "SYNTH-REVIEW-0001", "25/12/2026")


def test_a_signed_copy_leaves_the_original_draft_untouched():
    table = _table()
    copy_ = signed_copy(table, REVIEWER)
    assert (copy_.state, copy_.signed_on, copy_.reviewer_ref) == ("signed", "2026-12-25", "SYNTH-REVIEW-0001")
    assert (table.state, table.signed_on, table.reviewer_ref) == ("draft", None, None)
    assert [r.id for r in copy_.rows] == [r.id for r in table.rows]


def test_a_table_signed_with_a_drill_reference_is_treated_as_a_draft_and_its_rows_stay_unsigned():
    table = _table()
    drill = effective_table(signed_copy(table, REVIEWER))
    assert (drill.state, drill.signed_on, drill.reviewer_ref) == ("draft", None, None)
    real = effective_table(signed_copy(table, REAL))
    assert real.state == "signed" and real.reviewer_ref == "REF-0001"
    assert effective_table(None) is None and effective_table(table) is table


def test_the_drill_shows_that_a_signature_changes_the_verdict_and_that_nothing_leaks_out():
    out = run_drill(_table(), _doc()["drill"], REVIEWER, SECOND)
    steps = {s["step"]: s for s in out["steps"]}
    assert steps["draft_table"]["reachable_cells"] == 0
    assert steps["drill_signed_copy"]["reachable_cells"] > 0 and steps["drill_signed_copy"]["state"] == "signed"
    assert steps["second_person_diff"]["differences"] == 0 and out["diff"] == []
    assert steps["effective_table"] == {"step": "effective_table", "state": "draft", "reachable_cells": 0}
    assert out["drill_only"] is True and out["use_state"] == "unsigned"
    assert [(a["decision"], a["label"]) for a in out["assumptions"]] == [("SB9-D2", DEFAULT_LABEL), ("OD-056", DEFAULT_LABEL)]


def test_the_second_persons_diff_names_every_difference_of_an_edited_table():
    doc = _doc()
    edited_rows = copy.deepcopy(doc["seed"]["rows"])
    edited_rows[0]["reach_class"] = "receptor_mediated"
    edited_rows[1]["tissues"] = ["UBERON:9999991"]
    del edited_rows[2]
    edited_rows.append({**edited_rows[0], "id": "R-NEW"})
    edited = ReachRuleTable(version="SYN-SEED-0.2", state="draft", rows=edited_rows)
    out = run_drill(_table(), doc["drill"], REVIEWER, SECOND, edited=edited)
    changes = {(d["row"], d["change"], d.get("field")) for d in out["diff"]}
    assert changes == {
        ("R-OLIGO-A", "field_differs", "reach_class"),
        ("R-OLIGO-B", "field_differs", "tissues"),
        ("R-REPL-A", "only_in_first", None),
        ("R-NEW", "only_in_second", None),
    }
    assert table_diff(_table(), _table()) == []


def test_a_drill_refuses_a_real_looking_reference_a_wrong_role_and_a_second_person_who_is_the_reviewer():
    doc = _doc()
    with pytest.raises(ValueError, match="drill references only"):
        run_drill(_table(), doc["drill"], REAL, SECOND)
    with pytest.raises(ValueError, match="drill references only"):
        run_drill(_table(), doc["drill"], REVIEWER, Signature(ROLE_DIFF, "REF-0002", "2026-12-25"))
    with pytest.raises(ValueError, match="roles"):
        run_drill(_table(), doc["drill"], Signature(ROLE_9C, "SYNTH-REVIEW-0001", "2026-12-25"), SECOND)
    with pytest.raises(ValueError, match="another person"):
        run_drill(_table(), doc["drill"], REVIEWER, Signature(ROLE_DIFF, "SYNTH-REVIEW-0001", "2026-12-25"))
    with pytest.raises(ValueError, match="another person"):
        run_drill(_table(), doc["drill"], REVIEWER, None)


def test_the_second_person_step_is_skipped_when_the_choice_is_changed_and_the_label_says_so():
    out = run_drill(_table(), _doc()["drill"], REVIEWER, None, settings=DEFAULT_SETTINGS.with_values(sb9_d2_second_person=False))
    assert out["diff"] is None and {"step": "second_person_diff", "skipped": True} in out["steps"]
    assert out["assumptions"][0]["label"] == CHOICE_LABEL


def test_partner_share_is_refused_while_the_table_is_a_draft_and_internal_and_question_stay_labelled_draft():
    table = _table()
    internal, question = share_gate("internal", table=table, criteria_state="prefill"), share_gate("question", table=table, criteria_state="prefill")
    assert internal["allowed"] and question["allowed"] and internal["labelled"] == question["labelled"] == "draft"
    partner = share_gate("partner_share", table=table, criteria_state="prefill")
    assert partner["allowed"] is False and partner["reason"] == "unsigned_rows" and partner["resolves_with"] == ["owner_decision"]
    assert partner["rows_waiting_for_a_person"] == 3 and partner["criteria_waiting_for_a_person"] is True
    assert partner["message"].endswith("Research use only; not a treatment recommendation.")


def test_a_refusal_counts_the_rows_and_never_names_them():
    partner = share_gate("partner_share", table=_table(), criteria_state="prefill")
    text = json.dumps(partner)
    assert not any(row_id in text for row_id in ("R-OLIGO-A", "R-OLIGO-B", "R-REPL-A"))


def test_a_signed_table_is_still_refused_until_a_person_records_the_review_and_the_criteria_are_assessed():
    real = signed_copy(_table(), REAL)
    no_review = share_gate("partner_share", table=real, criteria_state="assessed")
    assert no_review["allowed"] is False and no_review["reason"] == "review_not_recorded" and no_review["rows_waiting_for_a_person"] == 3
    open_ = share_gate("partner_share", table=real, criteria_state="assessed", settings=RECORDED)
    assert open_["allowed"] is True and open_["labelled"] == "signed" and open_["rows_waiting_for_a_person"] == 0 and open_["message"] is None
    assert open_["assumptions"][1]["label"] == CHOICE_LABEL  # the opening depends on a caller's value, so the label says so
    for state in ("prefill", "drill", None):
        waiting = share_gate("partner_share", table=real, criteria_state=state, settings=RECORDED)
        assert waiting["allowed"] is False and waiting["reason"] == "unsigned_rows" and waiting["criteria_waiting_for_a_person"] is True


def test_a_drill_signature_never_opens_partner_share_even_when_the_review_is_recorded():
    drill = signed_copy(_table(), REVIEWER)
    out = share_gate("partner_share", table=drill, criteria_state="assessed", settings=RECORDED)
    assert out["allowed"] is False and out["reason"] == "unsigned_rows" and out["labelled"] == "draft"
    assert share_gate("partner_share", table=None, criteria_state="assessed", settings=RECORDED)["allowed"] is False


def test_an_unknown_profile_is_refused():
    with pytest.raises(ValueError):
        share_gate("public", table=_table(), criteria_state="prefill")


def test_unsigned_rows_counts_rows_in_tables_without_a_real_signature():
    table = _table()
    assert unsigned_rows([table, signed_copy(table, REVIEWER), signed_copy(table, REAL)]) == 6
    assert unsigned_rows([]) == 0


def test_the_worked_example_shows_internal_allowed_and_both_partner_share_views_refused():
    shares = report()["reach"]["share"]
    assert [(s["profile"], s["allowed"]) for s in shares] == [("internal", True), ("partner_share", False), ("partner_share", False)]
    assert shares[1]["reason"] == "unsigned_rows" and shares[2]["reason"] == "unsigned_rows"  # the third view is a drill-signed copy: still unsigned
