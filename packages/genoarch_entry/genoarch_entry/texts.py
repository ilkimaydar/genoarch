"""Fixed texts of F1b and F1c (SX1 section 5 and the file sx1_messages.json of the specification examples).

Status: PROPOSED_TEXT_PENDING_COUNSEL_REVIEW_OD-013. The wording is the specification's own proposal; counsel has not read it. A text is looked up by
its code, never built from free text, and a slot is filled only with a closed value (a stage name, a count, a date, a kind label). Research use only.
"""

from __future__ import annotations

from typing import Dict, Mapping

TEXT_STATUS = "PROPOSED_TEXT_PENDING_COUNSEL_REVIEW_OD-013"

# Placeholder texts for two refusals that the specification names (SX1 section 4, F1c: "actor ... aal2, admin") but for which sx1_messages.json has no
# text. Written by the implementation agent: UNVERIFIED, for counsel and the owner to replace.
EXTRA_TEXT_STATUS = "PLACEHOLDER_WRITTEN_BY_IMPLEMENTATION_AGENT_UNVERIFIED"

F1B_TEXTS: Mapping[str, str] = {
    "QS_NOT_ONE_ID": ("Each gene or disease must be one identifier: an HGNC id for a gene, a MONDO or ORPHA id for a disease. Nothing was run."),
    "QS_VARIANT_R1": (
        "Variants are not accepted in a question in this release. To include one, enter it as a case so consent and use limits apply. Nothing was sent."
    ),
    "QS_VARIANT_NOT_PUBLIC": "This variant is not a public record. Enter it as a case so consent and use limits apply.",
    "QS_FIELD_REFUSED": ("This field is not accepted in a question. Free text and person or sample fields cannot be entered here. Nothing was run."),
    "QS_TOO_MANY": "A question takes at most 50 genes and 10 diseases. Nothing was run.",
    "QS_STAGE_OFF": "This step is not offered for questions in this release. Nothing was run.",
    "QS_EMPTY": "Enter at least one gene or disease identifier. Nothing was run.",
    "GOV_USE_NOT_PERMITTED": "Your use limits do not permit this.",
    "SKIP_NO_CASE": "{stage} needs a patient case and was not run. Enter a case to run it.",
    "SKIP_NOT_OFFERED": "{stage} is not offered for questions in this release.",
    "NO_CASE_SENTENCE": "No patient case was analysed.",
    "SKIP_NOT_REQUESTED": "{stage} was not requested.",
}

F1C_TEXTS: Mapping[str, str] = {
    "CE_VERSION": ("This consent change cannot be matched to one version of the case record. Reload the case and enter it again. Nothing changed."),
    "CE_KIND": "This consent change type is not recognised. Nothing changed.",
    "needs_human_session": "This action must be done by you in a signed-in browser session, not by a script or key.",
    "NOTICE": (
        "Automated notice: a consent change ({kind_label}) was recorded for one of your cases on {date}. {n_acted} items were "
        "stopped, marked or queued for deletion. Nothing was sent to anyone else."
    ),
    "NOTICE_SENT": (
        "{n_sent} export(s) were already sent and cannot be recalled by the platform; the export list marks them. Whether you "
        "withdrew them from the recipient is for you to record."
    ),
}

KIND_LABELS: Mapping[str, str] = {
    "withdrawn": "consent withdrawn",
    "scope_changed": "use limits narrowed",
    "recontact_changed": "recontact preference changed",
    "expired": "approval expired",
    "relative_withdrawn": "a relative's consent withdrawn",
}

EXTRA_TEXTS: Mapping[str, str] = {
    "needs_mfa": "This action needs a second sign-in step in a browser session. Nothing changed.",
    "not_permitted": "Your session may not record a consent change for this case. Nothing changed.",
    "GOV_NOT_ACTIVE": "This case's consent record is closed to changes. Nothing changed.",
    "not_due": "No consent expiry is due for this case. Nothing changed.",
    "audit_unavailable": "The change could not be written to the audit record, so it was not applied. Nothing changed. Try again later.",
}


def f1b_text(code: str, **slots: str) -> str:
    """The fixed F1b text for a code; a `{stage}` slot takes a stage name such as S01. Raises KeyError for a code without a text."""
    return F1B_TEXTS[code].format(**slots)


def f1c_text(code: str, **slots: object) -> str:
    """The fixed F1c text for a code, or the placeholder for the two refusals that have none in the specification examples."""
    if code in F1C_TEXTS:
        return F1C_TEXTS[code].format(**slots)
    return EXTRA_TEXTS[code]


def all_texts() -> Dict[str, str]:
    """Every fixed text of this package, keyed `F1b.<code>`, `F1c.<code>` or `extra.<code>`: what a text guard or a docs scan reads."""
    found: Dict[str, str] = {}
    found.update({"F1b." + k: v for k, v in F1B_TEXTS.items()})
    found.update({"F1c." + k: v for k, v in F1C_TEXTS.items()})
    found.update({"F1c.kind_label." + k: v for k, v in KIND_LABELS.items()})
    found.update({"extra." + k: v for k, v in EXTRA_TEXTS.items()})
    return found
