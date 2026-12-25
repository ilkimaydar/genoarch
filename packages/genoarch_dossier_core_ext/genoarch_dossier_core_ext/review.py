"""The question generator with its review state (S15 task 13; owner decision D-S15-3; label DEFAULT_ASSUMED).

``genoarch_translation`` already holds the 14 templates and the rule that fills them. What was missing is the review: S15 section 4.8 and the backlog
ask a reader with genetics expertise (and a regulatory-affairs reader) to look at the wording. No such reviewer is named (decision OD-147 is open), so
nothing here signs a template. Under the default (the interim label of OD-055, option c) every question carries ``review_state`` and a visible label while
no signed record exists, and a signed record can only come from a human-supplied row.

* ``template_inventory`` lists the 14 templates with trigger kind, partner type, slot names and review state;
* ``check_templates`` runs the rules of S15 section 4.8 on the set: exactly 14, every partner type covered, no number and no procedure in a text, and the
  wording lint of ``genoarch_translation`` over each text;
* ``generate_questions`` wraps ``build_questions`` and adds the review state. With ``refuse_partner_share_unreviewed`` a partner-share profile that holds a
  question from an unsigned template is refused; the default only labels.

A review row is ``{"template_id", "state", "reviewer_role", "reviewed_on"}``: a role word from the partner types, never a name. A state ``signed_off`` needs
both the role and the date. Nothing in this module reads a clock.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Sequence, get_args

from genoarch_translation.dossier import LedgerEntry, RegulatoryMap, RetrievalRow, Target, TrialLandscape
from genoarch_translation.lint import prose_findings
from genoarch_translation.questions import build_questions
from genoarch_translation.questions_data import PARTNER_ORDER, TEMPLATE_SET_VERSION, TEMPLATES
from genoarch_translation.vocab import PartnerType

from .assumptions import DEFAULTS, Assumptions

STATES = ("unreviewed", "reviewed_unsigned", "signed_off")
UNREVIEWED_LABEL = "Draft wording: no reviewer has signed this question yet (decision D-S15-3)."
ROLES = get_args(PartnerType)
_SLOT = re.compile(r"\{([a-z_]+)\}")
_PROCEDURE = re.compile(r"\b(?:procedure|step by step|steps? to|instructions?|recipe|prepare|mix|incubate|centrifuge|pipette|dilute|inject|administer)\b", re.I)


class ReviewRefused(Exception):
    """A review row that cannot be accepted, or a partner-share set that holds unsigned questions under the strict choice."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(f"{code}: {reason}")
        self.code, self.reason = code, reason


@dataclass(frozen=True)
class TemplateReview:
    template_id: str
    state: str
    reviewer_role: Optional[str]
    reviewed_on: Optional[date]


def load_reviews(rows: Sequence[Mapping[str, Any]]) -> Dict[str, TemplateReview]:
    """Review rows into a map by template id. Unknown templates, unknown states and a signed state without a role and a date are refused."""
    known = {t["template_id"] for t in TEMPLATES}
    out: Dict[str, TemplateReview] = {}
    for row in rows:
        tid = row.get("template_id")
        state = row.get("state")
        role = row.get("reviewer_role")
        on = row.get("reviewed_on")
        if tid not in known:
            raise ReviewRefused("REVIEW-TEMPLATE", "the row names a template that is not in the set")
        if state not in STATES:
            raise ReviewRefused("REVIEW-STATE", "state must be one of " + ", ".join(STATES))
        if role is not None and role not in ROLES:
            raise ReviewRefused("REVIEW-ROLE", "reviewer_role must be a role word, never a name")
        try:
            parsed = date.fromisoformat(on) if isinstance(on, str) else None
        except ValueError:
            raise ReviewRefused("REVIEW-DATE", "reviewed_on must be a calendar date written year-month-day") from None
        if state == "signed_off" and (role is None or parsed is None):
            raise ReviewRefused("REVIEW-SIGN", "a signed row needs a role word and a review date")
        if tid in out:
            raise ReviewRefused("REVIEW-DUPLICATE", "one row per template")
        out[str(tid)] = TemplateReview(str(tid), str(state), role, parsed)
    return out


def _state_of(template_id: str, reviews: Mapping[str, TemplateReview]) -> str:
    return reviews[template_id].state if template_id in reviews else "unreviewed"


def template_inventory(reviews: Optional[Mapping[str, TemplateReview]] = None) -> List[Dict[str, Any]]:
    """One row per template in set order: id, partner type, trigger kind, slot names, review state."""
    reviews = reviews or {}
    return [
        {
            "template_id": t["template_id"],
            "partner_type": t["partner_type"],
            "trigger": t["trigger"]["kind"],
            "slots": sorted(set(_SLOT.findall(t["text"]))),
            "review_state": _state_of(t["template_id"], reviews),
        }
        for t in TEMPLATES
    ]


def check_templates() -> List[str]:
    """Problems with the template set, as short codes (an empty list when the set holds): count, partner coverage, digits, procedure words, wording lint."""
    problems: List[str] = []
    if len(TEMPLATES) != 14:
        problems.append("TEMPLATE-COUNT")
    if {t["partner_type"] for t in TEMPLATES} != set(PARTNER_ORDER):
        problems.append("TEMPLATE-PARTNER-COVERAGE")
    for t in TEMPLATES:
        text = t["text"]
        if re.search(r"\d", text):
            problems.append(f"TEMPLATE-NUMBER:{t['template_id']}")
        if _PROCEDURE.search(text):
            problems.append(f"TEMPLATE-PROCEDURE:{t['template_id']}")
        if prose_findings(re.sub(r"\{[a-z_]+\}", "X", text)):
            problems.append(f"TEMPLATE-WORDING:{t['template_id']}")
    return problems


def generate_questions(
    *,
    partner_types: Sequence[str],
    profile: str,
    jurisdictions: Sequence[str],
    ledger: Sequence[LedgerEntry],
    landscape: TrialLandscape,
    retrieval: Sequence[RetrievalRow],
    regulatory_map: RegulatoryMap,
    orphan_status: str,
    targets: Sequence[Target],
    top_gene: Optional[str],
    reviews: Optional[Mapping[str, TemplateReview]] = None,
    assumptions: Assumptions = DEFAULTS,
) -> Dict[str, Any]:
    """The questions of ``genoarch_translation`` with review state and label, and a summary by state.

    Under ``refuse_partner_share_unreviewed`` a partner-share profile with any question from a template that is not ``signed_off`` raises ``ReviewRefused``;
    under the default the questions are kept and labelled, so a reader sees which wording a person has not yet read.
    """
    built = build_questions(
        partner_types=partner_types,
        profile=profile,
        jurisdictions=jurisdictions,
        ledger=ledger,
        landscape=landscape,
        retrieval=retrieval,
        regulatory_map=regulatory_map,
        orphan_status=orphan_status,
        targets=targets,
        top_gene=top_gene,
    )
    return label_questions(built, profile=profile, reviews=reviews, assumptions=assumptions)


def label_questions(
    questions: Sequence[Any],
    *,
    profile: str,
    reviews: Optional[Mapping[str, TemplateReview]] = None,
    assumptions: Assumptions = DEFAULTS,
) -> Dict[str, Any]:
    """Review state and label for questions that are already built (the ``partner_questions`` of a dossier, or the output of ``build_questions``)."""
    reviews = reviews or {}
    rows: List[Dict[str, Any]] = []
    for q in questions:
        state = _state_of(q.template_id, reviews)
        rows.append(
            {
                "qid": q.qid,
                "template_id": q.template_id,
                "partner_type": q.partner_type,
                "text": q.text,
                "derived_from": list(q.derived_from),
                "review_state": state,
                "review_label": None if state == "signed_off" else UNREVIEWED_LABEL,
            }
        )
    unsigned = sorted({r["template_id"] for r in rows if r["review_state"] != "signed_off"})
    if assumptions.question_review == "refuse_partner_share_unreviewed" and profile == "partner_share" and unsigned:
        raise ReviewRefused("REVIEW-PARTNER-SHARE", f"{len(unsigned)} template(s) have no signed review: " + ", ".join(unsigned))
    counts = {s: sum(1 for r in rows if r["review_state"] == s) for s in STATES}
    return {
        "template_set_version": TEMPLATE_SET_VERSION,
        "questions": rows,
        "by_state": counts,
        "unsigned_templates": unsigned,
        "assumed": assumptions.stamp("question_review"),
    }
