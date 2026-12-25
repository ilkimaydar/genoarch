"""Exact texts for the SB13 abstentions, refusals and fixed statements (SB13 section 5), plus the S15 research-use notice they sit beside.

Each abstention text is exact; `{...}` is filled by rule with a value that is never free text (a pathway name, a gene symbol, a count). The refusal
texts `S15-REFUSE-UNSIGNED`, `SB12-REFUSE-OUTBOUND` and the fixed `person_note` belong to S15 and SB12: they are copied here only because neither has a
package yet (integration shim); a later change there wins. The wording drafts have not been read by a lay or patient-advocate reader, so every block
that carries `pathway_note` also carries the flag `UNVERIFIED:fixed_text:lay_review_pending` (SB13 section 4.2, item 6). Research use only.
"""

from __future__ import annotations

# The exact S15 research-use notice (S15 reference lint, RUO_NOTICE). S15 owns the text; an export header must carry it unchanged.
RUO_NOTICE = (
    "RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE\n\n"
    "Genoarch is a research tool for generating hypotheses about biological mechanism in rare and undiagnosed disease. "
    "It is intended for use by researchers. It is not intended to diagnose, cure, mitigate, treat or prevent any disease "
    "in any individual, and not for use in clinical care or in any time-critical decision.\n\n"
    "Genoarch is not a medical device. It has not been reviewed, cleared or approved by the US Food and Drug Administration "
    "or any other regulator, and has not been clinically validated.\n\n"
    "Outputs are ranked hypotheses generated from public databases and statistical models. They are frequently incomplete "
    "and may be wrong. Each is shown with the evidence and sources that produced it so you can review that basis yourself. "
    "No output should be used to make a decision about any patient.\n\n"
    "Do not enter protected health information, personally identifiable information, or any data you are not authorised "
    "to disclose to a third party. See the Data Handling Statement."
)

# code -> (exact text with {placeholders}, resolves_with)
ABSTENTIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "S15H-NO_DOCUMENT_CONTENT": (
        "For {pathway}, the documents are listed with their dates, but no reviewer has entered what each one asks for, so no gaps are shown for it. "
        "A reviewer can add this from the documents themselves. Research use only.",
        ("reviewer_enter_document_content",),
    ),
    "S15H-NO_MECHANISM": (
        "No mechanism assessment is available for {gene}, so the route map lists documents without case-specific gaps. "
        "Run the target assessment to fill them in. Research use only.",
        ("run_upstream_step",),
    ),
    "S15H-JURISDICTION": (
        "This map covers United States documents only. No document for {country} has been read, so none is shown. Research use only.",
        ("check_official_page",),
    ),
    "S15I-NOT_ASSESSABLE": (
        "The {element} row cannot be assessed because an earlier step gave no answer for this case. Run that step to fill it in. Research use only.",
        ("run_upstream_step",),
    ),
    "SB13-LOOKUP_OFF": (
        "Trial records were not mapped for {block} because the trial lookup was switched off for this run. "
        "Switch it on to see matching records. Research use only.",
        ("enable_trial_lookup",),
    ),
    "S15L-NO_CLAIM_RECORDS": (
        "No claim records were supplied for this dossier, so no claim was checked. Ask the renderer to send them to run the audit. Research use only.",
        ("provide_claim_records",),
    ),
    "S15M-NO_LOCAL_VCF": (
        "The annotated VCF was not made because no VCF file was chosen on this computer. Choose a file here; it is not uploaded. Research use only.",
        ("provide_local_vcf",),
    ),
    "S15N-REFUSED": (
        "This extract was not accepted: {reasons}. No row from the file was kept. Correct the file and try again. Research use only.",
        ("correct_extract_file",),
    ),
}

REFUSALS: dict[str, str] = {
    "S15-REFUSE-UNSIGNED": (
        "Dossier not assembled: {n} regulatory rows have no reviewer sign-off, and a partner-share dossier may not include them. "
        "Ask a reviewer to sign them off or use the internal profile."
    ),
    "SB12-REFUSE-OUTBOUND": "Request not sent: the query held a field that may not leave the platform ({key}). Nothing was sent.",
    "S15L-REFUSE-AUDIT": "Dossier not shared: {n} claims failed the source check. Fix or remove them, or use the internal profile. Nothing was exported.",
    "S15M-REFUSE-ATTESTATION": (
        "Export not made: a level 2 export needs a consent attestation and none was given. Use level 1 or add the attestation. Nothing was exported."
    ),
}

FIXED: dict[str, str] = {
    "person_note": (
        "This tool compares published criteria at disease level only. It cannot say whether a person qualifies for a programme or a trial. "
        "The programme or trial team and the treating clinician decide."
    ),
    "pathway_note": (
        "This map lists documents and what each one asks for, as read on the dates shown. It is not a finding that any route applies to a person, "
        "and nothing has been submitted. Documents change, so check each page for its current status."
    ),
    "mechanism_gap_note": (
        "For each of the five elements, this table lists the sources the dossier cites and the evidence still missing. "
        "It does not rate the evidence or say what an agency will accept. The agency decides."
    ),
    "trial_coverage_note": (
        "Registry searched: ClinicalTrials.gov, a United States registry. Trials listed only in other registries are not shown, and records change. "
        "None found here does not mean none exist."
    ),
    "stop_reason_note": (
        "Stop reasons are as the sponsor stated them in the registry record. A stopped trial does not show that an approach does not work, "
        "and a trial that is not listed does not show that none was tried."
    ),
    "claim_audit_note": (
        "A pass means the cited item exists, is dated on or before the as-of date, is not marked retracted, and its numbers match. "
        "It does not mean the source supports the sentence. A person must read it."
    ),
    "export_note": (
        "These files are for research use only. Each file carries its as-of date, a data dictionary and the dossier hash. "
        "A value in a file is no stronger than the step that produced it."
    ),
    "extract_note": (
        "Counts from a registry are shown as that registry reported them, with its name and date. "
        "This tool does not check them, and a count below the minimum is never shown."
    ),
}

# Phrases that fill {reasons} in S15N-REFUSED (SB13 section 5).
EXTRACT_PHRASES: dict[str, str] = {
    "ROW_LEVEL": "row-level data found (count {n})",
    "SMALL_CELL": "cells below the minimum count of {threshold} (count {n})",
    "SCHEMA_MISMATCH": "the columns do not match the agreed layout",
}


def abstention(code: str, **fill: object) -> dict:
    """The abstention entry for `code` with its exact text; an unknown code or a missing placeholder raises KeyError."""
    text, resolves = ABSTENTIONS[code]
    return {"code": code, "message": text.format(**fill), "resolves_with": list(resolves)}


def refusal(code: str, **fill: object) -> str:
    """The exact refusal text for `code`."""
    return REFUSALS[code].format(**fill)
