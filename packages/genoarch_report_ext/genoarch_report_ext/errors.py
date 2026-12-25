"""Coded refusals and withheld-reason texts of genoarch_report_ext.

Every refusal is a code with a fixed sentence. A sentence never holds a value from the input: a caller may have typed anything into a field, so a
refusal names the
rule that failed and nothing else. Research use only.
"""

from __future__ import annotations

REFUSALS: dict[str, str] = {
    # settings and owner decisions
    "SETTING_VALUE": "A setting holds a value outside its list of allowed values.",
    "OPTION_NOT_BUILT": "That option of the owner decision is not built in this package; only the recommended default is.",
    # S16 hand-offs
    "S16_REQUEST_TYPE": "The S16 request or output is not a mapping of the shape this adapter reads.",
    "PROPOSAL_DISPLAY_ONLY": "The owner decision D-S16-4 is set to display only, so no evidence item is built for S04.",
    "PROPOSAL_FIELD": "A person must supply the citation, the as-of date and the reviewer reference; this adapter never invents one.",
    "S05_KIND_UNKNOWN": "A next-evidence kind is outside the closed S05 list, so no row is built.",
    # S16 worker route
    "NO_LIVE_WORKER": "No live worker transport is built; the default transport refuses every job.",
    "ATTESTATION_INVALID": "The transfer attestation is not a record made by a person in a human session for this request.",
    "WORKER_RESULT_DIGEST": "The worker's result does not carry the digest of the request it answers.",
    "JOB_NEEDS_WORKER_ROUTE": "A job is built only for the request that was routed to the worker.",
    # S16 pedigree mapping
    "MAPPING_TABLE_INVALID": "The mapping table is not a table of internal field names and target field names.",
    "MAPPING_FORBIDDEN_TARGET": "The mapping table names a target field for a name or a date, which S16 never carries.",
    # S17 core
    "PIN_FIELD_MISSING": "A pin lacks a field that the other pin shape needs, and the adapter does not invent one.",
    "PIN_ATTRIBUTION_UNKNOWN": "No attribution string is known for this resource, and the adapter does not invent one.",
    "STATUS_RAISED": "The composed status is above the ceiling that the reconciliation stage set; a status is never raised.",
    "REPORT_SHAPE": "The report is not a mapping with the S17 verdict and variants blocks.",
    # S17 wording
    "CORPUS_INVALID": "The wording corpus is not a list of cases with an id, a text and an expected outcome.",
    "REVIEW_RECORD_INVALID": "The counsel review record is not a record made by a person in a human session for the current wording.",
    # S17 Phenopacket fragment
    "OPTIN_REQUIRED": "The fragment leaves only on the investigator's opt-in; none was given.",
    "OPTIN_INVALID": "The opt-in is not a record made by a person in a human session.",
    "OPTIN_STALE": "The opt-in was recorded for a report with other content.",
    "FRAGMENT_INVALID": "The fragment does not pass the local structure check.",
    # S17 methods and references
    "STANDARD_UNKNOWN": "No checklist is generated for that reporting standard.",
    "REFERENCE_INVALID": "A reference lacks its key or its DOI, or one of them has the wrong shape.",
    "METHODS_LINT": "The methods text matched the wording lint, so it was not released.",
    # S17 release package
    "RELEASE_META": "The release metadata lacks a field the crate needs, or a field has the wrong shape.",
    "RELEASE_CASE_DATA": (
        "The report is built from case data; the default is synthetic or aggregate data only, "
        "and a case-level deposit needs a consent decision by a person."
    ),
    "RELEASE_CONSENT_INVALID": "The consent decision is not a record made by a person in a human session for this report.",
    "RELEASE_CLASS_D_OR_U": "A class D or unresolved (class U) resource would be copied into the package.",
    "RELEASE_IDENTIFIER": "A file of the package holds a string shaped like an address, a credential, a proxy host or a session identifier.",
    "RELEASE_DEST": "The destination folder already holds files, so nothing is written.",
}

WITHHELD: dict[str, str] = {
    "AR_XL_POINTS_WITHHELD": (
        "No points are passed on for an autosomal recessive or X-linked run: "
        "the sensitivity grid for these models is not built (S16 section 7, task S16-07)."
    ),
    "NO_SCORED_ITEM": "The run carries no scored PP1 or BS4 item (abstained, not applicable, or no criterion).",
    "JARVIK_BELOW_TIER": "The Bayes factor is below the first single-family tier, so the tiers-only option passes nothing on.",
    "WORKER_NOT_ATTESTED": "Relatives' data stays on the device unless the person records a transfer attestation (owner decision D-S16-8).",
    "ABOVE_SIZE_CAP": "The family is larger than the size cap (owner decision D-S16-8).",
    "PEDIGREE_UNREADABLE": "The family block could not be read as a pedigree.",
    "DEFERRED_D_S16_3": "The GA4GH Pedigree mapping is deferred: the default is the Phenopacket Family block now (owner decision D-S16-3).",
}


class ExtRefused(ValueError):
    """A coded refusal. `code` is a key of `REFUSALS`; the message is fixed by the code and repeats nothing from the input."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(f"{code}: {REFUSALS[code]}")


__all__ = ["REFUSALS", "WITHHELD", "ExtRefused"]
