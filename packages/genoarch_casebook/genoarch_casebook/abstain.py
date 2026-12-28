"""The eight SX3 abstention reasons with their fixed texts (spec section 5), and the bridge to the platform's `Abstention`.

Every abstention of this package is built from a template: the `detail` and `next_action` texts cannot be freed. A model that carries one
re-checks the text against the template, so an edited sentence is refused at construction (the texts are what SI1 registers and what the
lint has passed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional

from genoarch_schema import Abstention, AbstentionReason, ResolveWith
from pydantic import model_validator

from .common import StrictModel
from .errors import RuleViolation
from .vocab import RESOLVES_WITH


@dataclass(frozen=True)
class Template:
    """One row of the spec section 5 table."""

    reason: str
    row: str
    a10: str
    detail: str
    next_action: str
    resolves_with: str


TEMPLATES: dict[str, Template] = {
    t.reason: t
    for t in (
        Template(
            "phenotype_nonspecific",
            "5c",
            "input_out_of_domain",
            "Fewer than four specific features, or Step 1 declined to rank this phenotype. No published cases were searched.",
            "Add specific features, then search again. Research use only.",
            "extra_hpo_terms",
        ),
        Template(
            "corpus_pin_missing",
            "5c",
            "input_out_of_domain",
            "No case corpus is pinned for this run, so no published cases were searched.",
            "A person must pin a corpus release first. Research use only.",
            "pin_corpus",
        ),
        Template(
            "no_case_above_floor",
            "5c",
            "no_evidence_found",
            "No published case in corpus {release} shares enough features with this phenotype to be listed. This does not show that no similar patient exists.",
            "Add specific features, or search again after a newer corpus release is pinned. Research use only.",
            "extra_hpo_terms",
        ),
        Template(
            "card_missing",
            "17f",
            "none",
            "{n} limits in this analysis have no plain-language text yet. They are named by stage and kind only.",
            "A person must write the missing cards before release. Research use only.",
            "card_added",
        ),
        Template(
            "lint_refused",
            "17f",
            "none",
            "A sentence failed the wording check, so this page was not built.",
            "A person must fix the template. Research use only.",
            "report_template_issue",
        ),
        Template(
            "dossier_unverified",
            "8i",
            "input_out_of_domain",
            "The dossier hash does not match a stored dossier, so no hypothesis was recorded.",
            "Open the dossier and record again. Research use only; not a treatment recommendation.",
            "dossier_hash",
        ),
        Template(
            "candidate_unconfirmed",
            "8i",
            "no_evidence_found",
            "{n} suggested events from public registries are not counted until a person confirms each one.",
            "Review each suggestion. Research use only; not a treatment recommendation.",
            "person_confirm",
        ),
        Template(
            "outcome_not_reported",
            "8i",
            "no_evidence_found",
            "{n} hypotheses have no outcome reported. They are counted as not reported, never as failure.",
            "Enter the outcome when it is known. Research use only; not a treatment recommendation.",
            "enter_outcome",
        ),
    )
}

_PLACEHOLDER = re.compile(r"\\\{[^}]*\\\}")


def template_matches(template: str, text: str) -> bool:
    """True when `text` is `template` with each `{name}` replaced by one or more characters."""
    pattern = _PLACEHOLDER.sub(".+?", re.escape(template))
    return re.fullmatch(pattern, text) is not None


class SX3Abstention(StrictModel):
    """`abstention{reason, detail, statistic, next_action, resolves_with}` of spec section 2, with the closed texts of section 5."""

    reason: str
    detail: str
    statistic: dict[str, float]
    next_action: str
    resolves_with: str

    @model_validator(mode="after")
    def _matches_template(self) -> "SX3Abstention":
        template = TEMPLATES.get(self.reason)
        if template is None:
            raise RuleViolation("AB-01", "the abstention reason is not one of the eight SX3 reasons", "reason")
        if self.resolves_with not in RESOLVES_WITH or self.resolves_with != template.resolves_with:
            raise RuleViolation("AB-02", "resolves_with is not the closed-list member of this reason", "resolves_with")
        if not template_matches(template.detail, self.detail):
            raise RuleViolation("AB-03", "detail is not the fixed text of this reason", "detail")
        if not template_matches(template.next_action, self.next_action):
            raise RuleViolation("AB-04", "next_action is not the fixed text of this reason", "next_action")
        return self

    def to_platform(self) -> Optional[Abstention]:
        """The platform's `Abstention` (reason from the A10 column, this reason as `code`), or None for the two 17f page-level reasons.

        Spec section 5 gives the A10 column `none` for `card_missing` and `lint_refused`: a refused page is not a stage abstention, and the
        schema package has no A10 reason to carry it, so no object is made.
        """
        a10 = TEMPLATES[self.reason].a10
        if a10 == "none":
            return None
        return Abstention(
            reason=AbstentionReason(a10),
            detail=self.detail,
            code=self.reason,
            statistic=dict(self.statistic) or None,
            resolves_with=[ResolveWith(action=self.resolves_with)],
        )


def make_abstention(reason: str, statistic: Optional[Mapping[str, float]] = None, **fields: Any) -> SX3Abstention:
    """Build an abstention from its template; `fields` fill the placeholders (`release`, `n`). Statistic values are stored as floats."""
    template = TEMPLATES.get(reason)
    if template is None:
        raise RuleViolation("AB-01", "the abstention reason is not one of the eight SX3 reasons", "reason")
    values = {key: (str(value) if not isinstance(value, str) else value) for key, value in fields.items()}
    try:
        detail = template.detail.format(**values)
    except KeyError as exc:
        raise RuleViolation("AB-05", "a placeholder of the detail text was not given", str(exc.args[0])) from exc
    return SX3Abstention(
        reason=reason,
        detail=detail,
        statistic={key: float(value) for key, value in (statistic or {}).items()},
        next_action=template.next_action,
        resolves_with=template.resolves_with,
    )


def message_rows() -> list[dict[str, str]]:
    """The eight message rows proposed for the SI1 register (SX3-01): reason, row, A10 column, detail, next action, resolves_with."""
    return [
        {"reason": t.reason, "row": t.row, "a10": t.a10, "detail": t.detail, "next_action": t.next_action, "resolves_with": t.resolves_with}
        for t in TEMPLATES.values()
    ]
