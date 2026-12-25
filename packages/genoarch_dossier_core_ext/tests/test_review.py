"""S15 task 13: question templates with a review state. Nothing here signs a template; a signed row has to be supplied by a person."""

from __future__ import annotations

import pytest
from genoarch_dossier_core_ext import review
from genoarch_dossier_core_ext.assumptions import Assumptions
from genoarch_translation.questions_data import TEMPLATES

from ._support import base_input


def row(template_id="Q-CLN-01", state="signed_off", role="functional_wet_lab", on="2026-12-22"):
    return {"template_id": template_id, "state": state, "reviewer_role": role, "reviewed_on": on}


class Q:
    def __init__(self, template_id, partner="regulatory_affairs"):
        self.qid, self.template_id, self.partner_type, self.text, self.derived_from = f"q-{template_id}", template_id, partner, "text", ["x"]


def test_fourteen_templates_cover_every_partner_type_with_no_number_and_no_procedure():
    assert len(TEMPLATES) == 14 and review.check_templates() == []
    inventory = review.template_inventory()
    assert len(inventory) == 14 and {r["review_state"] for r in inventory} == {"unreviewed"}


def test_the_check_names_a_broken_template(monkeypatch):
    broken = [dict(t) for t in TEMPLATES]
    broken[0]["text"] = "Please prepare 5 samples and incubate them."
    monkeypatch.setattr(review, "TEMPLATES", broken)
    problems = review.check_templates()
    assert any(p.startswith("TEMPLATE-NUMBER") for p in problems) and any(p.startswith("TEMPLATE-PROCEDURE") for p in problems)
    monkeypatch.setattr(review, "TEMPLATES", broken[:13])
    assert "TEMPLATE-COUNT" in review.check_templates()


def test_review_rows_carry_a_role_word_never_a_name():
    reviews = review.load_reviews([row()])
    assert reviews["Q-CLN-01"].state == "signed_off"
    with pytest.raises(review.ReviewRefused):
        review.load_reviews([row(role="A Person")])
    with pytest.raises(review.ReviewRefused):
        review.load_reviews([row(role="")])


def test_a_signed_row_needs_a_role_and_a_date_and_a_known_template_and_state():
    for bad in (row(on=None), row(on="not a date"), row(template_id="Q-NOPE-01"), row(state="approved"), {"template_id": "Q-CLN-01"}):
        with pytest.raises(review.ReviewRefused):
            review.load_reviews([bad])
    assert review.load_reviews([row(state="reviewed_unsigned")])["Q-CLN-01"].state == "reviewed_unsigned"
    with pytest.raises(review.ReviewRefused):
        review.load_reviews([row(), row()])  # one row per template


def test_by_default_every_question_is_labelled_until_a_person_signs():
    out = review.label_questions([Q("Q-CLN-01"), Q("Q-RGA-01")], profile="partner_share", reviews=review.load_reviews([row("Q-RGA-01")]))
    states = {r["template_id"]: (r["review_state"], r["review_label"]) for r in out["questions"]}
    assert states["Q-RGA-01"] == ("signed_off", None)
    assert states["Q-CLN-01"] == ("unreviewed", review.UNREVIEWED_LABEL)
    assert out["by_state"] == {"unreviewed": 1, "reviewed_unsigned": 0, "signed_off": 1} and out["unsigned_templates"] == ["Q-CLN-01"]
    assert out["assumed"]["label"] == "DEFAULT_ASSUMED" and out["assumed"]["choices"][0]["decision_id"] == "D-S15-3"


def test_the_stricter_choice_refuses_a_partner_share_with_an_unsigned_question_and_only_that():
    strict = Assumptions(question_review="refuse_partner_share_unreviewed")
    with pytest.raises(review.ReviewRefused) as caught:
        review.label_questions([Q("Q-CLN-01")], profile="partner_share", assumptions=strict)
    assert caught.value.code == "REVIEW-PARTNER-SHARE"
    assert review.label_questions([Q("Q-CLN-01")], profile="internal", assumptions=strict)["by_state"]["unreviewed"] == 1
    signed = review.label_questions([Q("Q-CLN-01")], profile="partner_share", assumptions=strict, reviews=review.load_reviews([row()]))
    assert signed["unsigned_templates"] == []


def test_the_full_path_builds_questions_from_the_core_and_labels_them():
    from genoarch_translation import assemble_from_dict

    dossier = assemble_from_dict(base_input())
    out = review.label_questions(dossier.partner_questions, profile="internal")
    assert len(out["questions"]) == len(dossier.partner_questions) > 0
    assert all(r["review_label"] == review.UNREVIEWED_LABEL for r in out["questions"])
    assert out["template_set_version"]


def test_the_label_text_makes_no_claim_of_review():
    assert "no reviewer has signed" in review.UNREVIEWED_LABEL and review.UNREVIEWED_LABEL.endswith("(decision D-S15-3).")
