"""SB9-11: assumed seeds of the 9b rule table and the reviewer pack (OWNER SB9-D2, OD-056; DEFAULT_ASSUMED). The pack never signs and never fills a verdict."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_target.s9b_reach import ReachRuleTable
from genoarch_target_sub_ext.reach_seeds import SEED_NOTES, build_reviewer_pack, check_seed_table, render_pack_markdown, seed_table
from genoarch_target_sub_ext.settings import CHOICE_LABEL, DEFAULT_LABEL, DEFAULT_SETTINGS
from genoarch_target_sub_ext.signoff import ROLE_9B, Signature, signed_copy

from ._helpers import example_doc


def _seed_doc():
    return copy.deepcopy(example_doc()["reach"]["seed"])


def test_the_seed_table_is_a_draft_with_assumed_rows_and_no_signature():
    table = seed_table(_seed_doc())
    assert table.state == "draft" and table.signed_on is None and table.reviewer_ref is None
    assert len(table.rows) == 3 and {r.strength for r in table.rows} == {"assumed"}
    assert check_seed_table(table) == []


def test_a_seed_document_without_the_notice_or_with_another_strength_is_refused():
    doc = _seed_doc()
    del doc["synthetic_notice"]
    with pytest.raises(ValueError):
        seed_table(doc)
    doc = _seed_doc()
    doc["rows"][0]["strength"] = "curated"
    with pytest.raises(ValueError):
        seed_table(doc)


def test_a_signed_table_or_a_row_without_a_source_fails_the_seed_check():
    table = seed_table(_seed_doc())
    signed = signed_copy(table, Signature(ROLE_9B, "SYNTH-REVIEW-0001", "2026-12-25"))
    assert any("draft" in problem for problem in check_seed_table(signed))
    doc = _seed_doc()
    doc["rows"][1]["source_ref"] = ""
    assert any("no source id" in problem for problem in check_seed_table(seed_table(doc)))


def test_the_seed_check_reports_what_an_injected_guard_finds():
    class OneHitGuard:
        name = "test guard"

        def text_hits(self, text):
            return []

        def tree_hits(self, tree, *, class_mode_block=False):
            return [("/rows/0", "blocked_key")]

    problems = check_seed_table(seed_table(_seed_doc()), OneHitGuard())
    assert problems == ["scope guard: /rows/0 blocked_key"]


def test_the_reviewer_pack_holds_every_row_with_an_empty_verdict_and_an_unsigned_form():
    table = seed_table(_seed_doc())
    pack = build_reviewer_pack(table)
    assert pack["table"] == {"version": table.version, "state": "draft", "rows": 3}
    assert [r["id"] for r in pack["rows"]] == [r.id for r in table.rows]
    assert all(r["reviewer_verdict"] is None and r["question"] for r in pack["rows"])
    assert pack["sign_off"] == {
        "required_role": "expert_reviewer",
        "second_person_diff_required": True,
        "reviewer_ref": None,
        "signed_on": None,
        "second_person_ref": None,
        "signed": False,
    }
    assert "zero reachable" in pack["effect_of_no_signature"]


def test_the_pack_says_unreviewed_until_a_review_is_recorded_and_the_choice_changes_the_output():
    table = seed_table(_seed_doc())
    default = build_reviewer_pack(table)
    assert default["wording_state"] == "unreviewed"
    assert [(a["decision"], a["label"]) for a in default["assumptions"]] == [("SB9-D2", DEFAULT_LABEL), ("OD-056", DEFAULT_LABEL)]
    recorded = build_reviewer_pack(table, DEFAULT_SETTINGS.with_values(od_056_review_recorded=True))
    assert recorded["wording_state"] == "review_recorded" and recorded["assumptions"][1]["label"] == CHOICE_LABEL
    no_second = build_reviewer_pack(table, DEFAULT_SETTINGS.with_values(sb9_d2_second_person=False))
    assert no_second["sign_off"]["second_person_diff_required"] is False and no_second["assumptions"][0]["label"] == CHOICE_LABEL
    assert recorded["sign_off"]["signed"] is False  # recording a review in the settings never marks the form signed


def test_the_seed_notes_are_unverified_statements_and_not_engine_defaults():
    assert len(SEED_NOTES) == 4 and len({n["id"] for n in SEED_NOTES}) == 4
    assert all(n["status"].startswith("UNVERIFIED") and n["source_ref"] for n in SEED_NOTES)
    assert json.dumps(SEED_NOTES).count("not an engine default") >= 1


def test_the_markdown_pack_is_byte_stable_and_states_that_it_is_an_unsigned_draft():
    pack = build_reviewer_pack(seed_table(_seed_doc()))
    first, second = render_pack_markdown(pack), render_pack_markdown(pack)
    assert first == second
    assert first.startswith("# Reach table review pack (draft, unsigned)")
    assert first.count("(empty)") == 3 and "signed: False" in first and "Research use only." in first
    assert all(row["id"] in first for row in pack["rows"]) and "UNVERIFIED" in first


def test_a_row_names_a_family_tissues_a_reach_class_a_strength_and_a_source_and_no_plan():
    table = seed_table(_seed_doc())
    keys = set(table.model_dump(by_alias=True)["rows"][0])
    assert {"id", "family", "tissues", "reach_class", "strength", "source_ref"} <= keys
    assert not keys & {"dose", "route", "schedule", "plan", "vector", "sequence"}
    assert isinstance(table, ReachRuleTable)
