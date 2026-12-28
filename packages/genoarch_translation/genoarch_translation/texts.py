"""Exact texts of the platform: S15 header and fixed statements (S15 section 2 and the reference linter), the SB12 abstention, refusal and fixed
texts (SB12 section 5, ``messages.json`` of the spec examples), and the S15 refusal codes (S15 section 5).

Every string here is reviewed text: a lint exempts it only when a string equals it exactly (or matches a template below with its slots filled).
Texts are copied from the specification examples by a one-off script, not retyped. Research use only.
"""

from __future__ import annotations

import re
from typing import Dict, Tuple

RUO_NOTICE = (
    "RESEARCH USE ONLY — NOT FOR CLINICAL USE\n\nGenoarch is a research tool for generating hypotheses "
    "about biological mechanism in rare and undiagnosed disease. It is intended for use by researchers. "
    "It is not intended to diagnose, cure, mitigate, treat or prevent any disease in any individual, and "
    "not for use in clinical care or in any time-critical decision.\n\nGenoarch is not a medical device. "
    "It has not been reviewed, cleared or approved by the US Food and Drug Administration or any other "
    "regulator, and has not been clinically validated.\n\nOutputs are ranked hypotheses generated from "
    "public databases and statistical models. They are frequently incomplete and may be wrong. Each is "
    "shown with the evidence and sources that produced it so you can review that basis yourself. No "
    "output should be used to make a decision about any patient.\n\nDo not enter protected health "
    "information, personally identifiable information, or any data you are not authorised to disclose to "
    "a third party. See the Data Handling Statement."
)

S15_FIXED: Dict[str, str] = {
    "no_rec": (
        "This dossier is a research document. It makes no clinical recommendation, no claim of efficacy and "
        "no determination of eligibility for any trial or programme."
    ),
    "no_dx": ("No diagnosis is asserted by this document."),
    "no_e2e": (
        "No end-to-end error guarantee is claimed. Stage guarantees are listed as reported; they apply to "
        "different units of analysis and were not composed by this dossier."
    ),
    "fewer3": ("Fewer than three candidate hypotheses were carried forward. This does not mean that other explanations are excluded."),
    "trial_note": ("Registry records are listed for landscape review only. Whether any person could enrol is decided by the trial sponsor and investigators."),
    "reg_note": (
        "Regulatory rows describe published information routes. They are not legal advice and not a determination that any route applies to this case."
    ),
    "prepared_not_sent": ("Prepared by the platform; nothing has been submitted or sent. Any submission is a human action."),
    "safety_note": ("A missing safety flag does not show that anything is safe. Sources that were not assessed are listed in the abstention ledger."),
    "retro_trial": (
        "This is an as-of run: registry records are limited to those first posted by the as-of date, but their status and enrolment reflect the retrieval time."
    ),
    "redacted_variants": ("Variant-level content is withheld in this partner-share dossier because no live level-2 consent attestation is attached."),
    "licence_c": (
        "Some rows derive from share-alike material (CC BY-SA 3.0 taint). Redistribution of those rows follows that licence; owner decision D1 is open."
    ),
}

SCREENING_NOTE = (
    "Predicted potencies and effect sizes stay in the stage outputs (digests in provenance). They are "
    "not copied here because a number beside a case invites an efficacy reading."
)

# SB12 section 5: code -> (exact text with {slots}, resolves_with)
SB12_ABSTENTIONS: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "S15B-NO_COMPARABLE_STUDIES": (
        (
            "No comparable registered studies were found for {disease} in the sources searched on {date}. This "
            "does not show that no outcome measures have been used: unregistered studies, other registries and "
            "other disease names are not covered. Research use only."
        ),
        ("broaden_disease_term", "search_another_source"),
    ),
    "S15B-LOOKUP_OFF": (
        (
            "Outcome measures were not retrieved because the trial lookup was switched off for this run. Switch "
            "it on to see the outcome measures that studies registered. Research use only."
        ),
        ("enable_trial_lookup",),
    ),
    "SB12-NO_DISEASE": (
        ("No disease identifier was given, so {block} was not run. Add a disease identifier to run it. Research use only."),
        ("provide_disease_identifier",),
    ),
    "S15C-NO_REGISTRY_FOUND": (
        (
            "No patient registry or natural-history study was found for {disease} in the sources searched on "
            "{date} ({sources}). This does not show that none exists: many registries are not listed in these "
            "sources. Research use only."
        ),
        ("search_another_source", "broaden_disease_term"),
    ),
    "S15D-PROGRAMME_STATUS_UNVERIFIED": (
        (
            "The status of {instrument} was not verified at run time. The stored page reading is {age} days old, "
            "from {date}. Check the official page before relying on this row. This is not regulatory advice. "
            "Research use only."
        ),
        ("check_official_page", "reviewer_sign_off"),
    ),
    "S15D-CANNOT_COMPARE": (
        (
            "The published population threshold for {instrument} cannot be compared with this disease: {reason}. "
            "This does not show that the threshold is met or not met. Research use only."
        ),
        ("pin_population_figure", "provide_disease_identifier"),
    ),
    "S15D-NO_ROWS_AT_ASOF": (
        (
            "No regulatory table row was recorded on or before {date}, so no programme comparison is shown for "
            "that date. This does not show that no programme existed. This is not regulatory advice. Research "
            "use only."
        ),
        ("check_official_page",),
    ),
    "S15E-NO_PATENTS_FOUND": (
        (
            "No patent documents were found for {subject} in the sources searched on {date}. This does not show "
            "that no patents exist, and it is not a freedom-to-operate opinion. This is not legal advice. Ask "
            "patent counsel. Research use only."
        ),
        ("search_another_source", "ask_counsel"),
    ),
    "S15E-SOURCE_NOT_ENABLED": (
        (
            "Patent search is not enabled in this release because the terms of the sources have not been read. "
            "This is not legal advice. Ask patent counsel. Research use only."
        ),
        ("read_source_terms", "ask_counsel"),
    ),
    "S15F-NO_MATCHING_OPPORTUNITY": (
        (
            "No matching funding opportunity was found for {disease} in {sources} on {date}. This does not show "
            "that none exists: other funders and programmes are not covered. Research use only."
        ),
        ("broaden_disease_term", "search_another_source"),
    ),
    "S15G-NO_SUITABLE_MODEL_SYSTEM": (
        (
            "No suitable model system was found for {gene} in the sources searched on {date}: {reason}. This "
            "does not show that none exists, and it is not advice on how to test the hypothesis. Research use "
            "only."
        ),
        ("discuss_with_lab_partner", "read_source_terms"),
    ),
    "S15G-HANDOFF": (
        (
            "This tool does not give protocols or bench details. The open evidence gap is {gap}. Public "
            "identifiers for discussion: {ids}. Please talk with a laboratory partner. Research use only."
        ),
        ("discuss_with_lab_partner",),
    ),
}

# SB12 section 5 refusals (nothing is produced; each appends one audit event)
SB12_REFUSALS: Dict[str, str] = {
    "S15-REFUSE-UNSIGNED": (
        "Dossier not assembled: {n} regulatory rows have no reviewer sign-off, and a partner-share dossier "
        "may not include them. Ask a reviewer to sign them off or use the internal profile."
    ),
    "S15G-REFUSE-LINT": (
        "Plan not issued: the text at {pointer} holds a quantity, a procedure or a sequence ({rule}). This "
        "tool names kinds of assays and public resources only. Nothing was exported."
    ),
    "SB12-REFUSE-OUTBOUND": ("Request not sent: the query held a field that may not leave the platform ({key}). Nothing was sent."),
}

# SB12 section 5 fixed statements (the `fixed` ids)
SB12_FIXED: Dict[str, str] = {
    "endpoint_note": (
        "Outcome measures are listed as study sponsors registered them. A listed measure is a record of "
        "precedent. It is not a recommendation, and it does not show that any regulator accepts it."
    ),
    "registry_note": (
        "Registries and natural-history studies are listed as links. A listing does not show that data are "
        "available, that access terms allow a given use, or that the list is complete. Ask the registry."
    ),
    "programme_note": (
        "This compares disease-level figures with published criteria only. It is not a finding that any programme applies. The programme decides."
    ),
    "person_note": (
        "This tool compares published criteria at disease level only. It cannot say whether a person "
        "qualifies for a programme or a trial. The programme or trial team and the treating clinician decide."
    ),
    "patent_note": ("Patent documents are listed from public sources. This is not legal advice and not a freedom-to-operate opinion. Ask patent counsel."),
    "funding_notice": ("This product uses the Grants.gov API but is not endorsed or certified by the U.S. Department of Health and Human Services."),
    "funding_note": ("Funding opportunities change. Check the funder's page for the current notice before acting."),
    "plan_note": (
        "Plan, not protocol. This card lists kinds of assays and public resources to discuss with a lab "
        "partner. It gives no procedures, quantities or conditions."
    ),
}

# S15 section 5: refusal code -> rest of the message ({} slots filled by rule). Every message begins "Dossier not assembled:".
S15_REFUSAL_PREFIX = "Dossier not assembled: "
S15_REFUSALS: Dict[str, str] = {
    "RUO": "the research-use-only notice is missing or altered. Nothing was exported.",
    "INPUT": "{detail}. A stage that did not run must still send a result record that says so.",
    "LEDGER": (
        "{n} upstream abstentions or limits are not listed in the abstention ledger and {m} ledger entries have no upstream source "
        "(first: {pointer}). Nothing may be left out or invented."
    ),
    "UNVERIFIED": "{n} unverified items are not listed in the unverified register (first: {pointer}).",
    "PROVENANCE": "a number has no resolvable provenance at {pointer}. Every number must trace to a dated source.",
    "LABEL": "the value at {pointer} is labelled calibrated, but stage {stage} reports guarantee '{g}'.",
    "FORBIDDEN": (
        "content at {pointer} breaks the no-recommendation rule ({rule}). This dossier states no efficacy, dosing, eligibility or treatment recommendation."
    ),
    "LICENCE": "content at {pointer} is restricted or share-alike material that may not appear in this form ({rule}).",
    "ASOF": "{resource} is dated after the as-of date {D}, or has no usable date in an as-of run (at {pointer}).",
    "CONSENT": "variant-level content is present in a partner-share dossier without a live level-2 consent attestation.",
    "DIRECTION": (
        "the row at {pointer} depends on a direction of effect that the target assessment does not support (row says '{x}'; target assessment says '{y}')."
    ),
    "HYPOTHESES": "fewer than three hypotheses are listed and the required statement is missing.",
}

BANNER = RUO_NOTICE.split("\n", 1)[0]  # the one-line notice printed on every rendered page
SLOT_WITHHELD = "[text withheld]"  # replaces a text slot that the wording lint flags (VER23-003-R12, VER26-012)


def s15_refusal_text(code: str, **slots: object) -> str:
    """The exact refusal message for an S15 refusal code, slots filled."""
    return S15_REFUSAL_PREFIX + S15_REFUSALS[code].format(**slots)


def _template_regex(template: str) -> "re.Pattern[str]":
    """A regex that matches a template with each ``{slot}`` replaced by any non-empty text."""
    parts = re.split(r"\{[A-Za-z_]+\}", template)
    return re.compile("^" + ".+?".join(re.escape(part) for part in parts) + "$", re.S)


_ABSTENTION_RX = {code: _template_regex(text) for code, (text, _) in SB12_ABSTENTIONS.items()}
_REFUSAL_RX = [_template_regex(text) for text in SB12_REFUSALS.values()]
_S15_REFUSAL_RX = [_template_regex(S15_REFUSAL_PREFIX + text) for text in S15_REFUSALS.values()]


def abstention_message(code: str, **slots: object) -> str:
    """The exact text of an SB12 abstention code with its slots filled (KeyError for an unknown code).

    A string that fills a slot is data from a source record or a case field, never platform wording, and ``is_reviewed_text`` exempts the whole sentence from
    the lint. So a string that the stand-in wording lint flags is replaced by ``SLOT_WITHHELD`` before it enters the sentence; this covers every caller.
    Numbers and clean strings pass unchanged.
    """
    from .lint import prose_findings  # imported here: the lint module imports this one for its reviewed-text exemption

    clean = {name: (SLOT_WITHHELD if isinstance(value, str) and prose_findings(value) else value) for name, value in slots.items()}
    return SB12_ABSTENTIONS[code][0].format(**clean)


def abstention_resolves_with(code: str) -> Tuple[str, ...]:
    """The closed ``resolves_with`` list that goes with an SB12 abstention code."""
    return SB12_ABSTENTIONS[code][1]


def is_abstention_text(code: str, message: str) -> bool:
    """True when ``message`` is the exact text of ``code`` (slots may hold any text)."""
    rx = _ABSTENTION_RX.get(code)
    return bool(rx and rx.match(message))


def is_reviewed_text(text: str) -> bool:
    """True when ``text`` is reviewed platform wording: the RUO notice, a fixed statement, a refusal, or an abstention with slots filled."""
    if text == RUO_NOTICE or text == SCREENING_NOTE or text in S15_FIXED.values() or text in SB12_FIXED.values():
        return True
    return any(rx.match(text) for rx in _REFUSAL_RX) or any(rx.match(text) for rx in _S15_REFUSAL_RX) or any(rx.match(text) for rx in _ABSTENTION_RX.values())
