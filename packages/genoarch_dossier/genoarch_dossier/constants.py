"""Fixed texts, registries and vocabularies of the dossier.

Every fixed text here is exempt from the wording and numbers guards only by exact string equality (see `EXEMPT_TEXTS`).
The notice and the fixed statements are the Step 17 texts (plan file `S17 - Research findings report.md` and its
`S17_examples/s17_assemble_lint.py`); the sentences marked "own wording" are this package's picks and need owner review.
"""

from __future__ import annotations

import hashlib

GENERATOR_NAME = "genoarch_dossier"
GENERATOR_VERSION = "0.1.0"
INPUT_SCHEMA = "genoarch.dossier.input/1"
DOSSIER_SCHEMA = "genoarch.dossier/1"
TITLE = "Research findings dossier"

# Section and step states of the dossier. The upstream stage status (A10 section 2.3) maps onto them.
REPORTED, ABSTAINED, NOT_RUN, DENIED = "REPORTED", "ABSTAINED", "NOT_RUN", "DENIED"
STATUSES = (REPORTED, ABSTAINED, NOT_RUN, DENIED)
SEVERITY = {REPORTED: 0, NOT_RUN: 1, ABSTAINED: 2, DENIED: 3}  # a section shows its worst step state
UPSTREAM_STATUS = {
    "SUCCEEDED": REPORTED,
    "ABSTAINED": ABSTAINED,
    "DENIED": DENIED,
    "PENDING": NOT_RUN,
    "READY": NOT_RUN,
    "RUNNING": NOT_RUN,
    "SKIPPED": NOT_RUN,
    "BLOCKED": NOT_RUN,
    "FAILED": NOT_RUN,
    "CANCELLING": NOT_RUN,
    "CANCELLED": NOT_RUN,
}

GAP_KINDS = ("abstention", "denial", "not_run", "limit")
MEASURE_LABELS = ("calibrated_stratum", "calibrated_marginal", "uncalibrated", "reported_by_source", "derived")
CALIBRATING_GUARANTEES = ("stratum", "marginal", "class_conditional", "gate")
VERSION_KINDS = ("declared", "etag", "digest", "observed_date")
LICENCE_CLASSES = ("A", "B", "C", "D", "U")
WITHHELD_LICENCE_CLASSES = ("D", "U")
COVERAGE_STATES = ("assessed_adequately", "assessed_with_gaps", "not_assessed", "coverage_unknown")
REVIEW_STATES = ("live", "stale", "not_reviewed", "needs_second_review")
REVIEW_DECISIONS = ("candidate", "rejected", "unknown")
REASON_CODES = ("evidence_reviewed", "insufficient_evidence", "phenotype_mismatch", "segregation_pending", "technical_artefact_suspected", "other_no_text")

STAGES = (
    ("S01", "Deep phenotyping and candidate ranking"),
    ("S02", "Variant ingestion and QC"),
    ("S03", "Annotation and inheritance filtering"),
    ("S04", "Variant pathogenicity assessment"),
    ("S05", "Phenotype-genotype reconciliation"),
    ("S06", "Mechanism and functional evidence"),
    ("S07", "Multi-omics corroboration"),
    ("S08", "Unsolved-case routing"),
    ("S09", "Target assessment"),
    ("S10", "Structure and binding site"),
    ("S11", "Compound and repurposing retrieval"),
    ("S12", "Virtual screening and affinity"),
    ("S13", "Perturbation and simulation screens"),
    ("S14", "Safety and liability screen"),
    ("S15", "Translation package"),
    ("S16", "Pedigree construction and segregation"),
)
STAGE_TITLES = dict(STAGES)
STAGE_IDS = tuple(stage for stage, _ in STAGES)
REVIEW_STAGE = "REVIEW"  # gaps the assembler itself records for the human review step

# The eight S17 section titles keep S17's relative order; the other four hold stage evidence S17 leaves to its sources (owner decision).
SECTIONS = (
    ("run_status", "Run status", ()),
    ("abstentions_limits", "Abstentions and limits", ()),
    ("coverage", "Coverage and what was not tested", ("S02",)),
    ("genes_diseases", "Candidate genes and diseases", ("S01", "S05")),
    ("variants", "Candidate variants", ("S03", "S04", "S16")),
    ("review", "Investigator review", ()),
    ("mechanism", "Mechanism and functional evidence", ("S06", "S07")),
    ("targets", "Targets, structure and existing compounds", ("S09", "S10", "S11", "S12", "S13", "S14")),
    ("routing", "Routing and translation", ("S08", "S15")),
    ("how_to_read", "How to read this report", ()),
    ("versions", "Data and model versions", ()),
    ("provenance", "Provenance", ()),
)
SECTION_IDS = tuple(section for section, _, _ in SECTIONS)
S17_TITLES = (
    "Run status",
    "Abstentions and limits",
    "Coverage and what was not tested",
    "Candidate variants",
    "Investigator review",
    "How to read this report",
    "Data and model versions",
    "Provenance",
)

# Research use only notice: draft text from A9 Appendix A with the platform name filled in, as S17 quotes it (needs attorney review).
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
RUO_NOTICE_SHA256_PREFIX = "0379e00fc64c"  # the prefix S17 quotes for the notice
RUO_HEADLINE = RUO_NOTICE.split("\n", 1)[0]

FIXED = {
    "research_report": "This is a research findings report. It is not a clinical or laboratory report and must not be used for any decision about care.",
    "no_dx": "No diagnosis is asserted by this document.",
    "no_e2e": "No end-to-end error guarantee is claimed. Stage guarantees are listed as reported and were not composed.",
    "reading_negative": (
        "A gene or variant type missing from this report was not found, not covered or not assessed; the "
        "coverage table says which. Absence here is not evidence of absence in the person."
    ),
    "reading_positive": (
        "A listed candidate is a hypothesis shown with its evidence. Its points tier is computed by the "
        "platform; it becomes a classification only if a named investigator records one."
    ),
    "reading_abstain": "Abstained means the platform declined to answer at its stated error target. It does not mean that nothing is wrong.",
    "signoff_note": (
        "Investigator review is a research decision recorded by the named person. It is not a clinical "
        "sign-out, laboratory classification or signature on a clinical document."
    ),
    "fewer3": "Fewer than three candidate hypotheses were carried forward. This does not mean that other explanations are excluded.",
    "secondary_not_sought": "Secondary findings were not sought and no pharmacogenomic result is produced. This report says nothing about either.",
    "prepared_not_sent": "Prepared by the platform; nothing has been deposited, submitted or sent. Any deposit or submission is a human action.",
}

# Own wording (owner decision D-IMP07-1: these sentences need review before any shared use).
OWN = {
    "genes_diseases": (
        "Listed genes and diseases are hypotheses shown with the evidence behind them. A list is not a "
        "diagnosis, and a gene or disease that is missing from it was not shown to be unrelated to the "
        "person."
    ),
    "mechanism": (
        "Mechanism and functional evidence is hypothesis-generating. Evidence that favours a mechanism does "
        "not prove it, and evidence that does not favour a mechanism does not rule it out."
    ),
    "targets": (
        "Targets, structures and existing compounds are listed from public sources for retrieval and "
        "planning only. This report does not create or modify any compound, and it is not guidance for any "
        "person."
    ),
    "versions": "A version label says which release of a resource or model was read. It does not say that the release was complete, current or free of errors.",
    "provenance": "Provenance identifies the inputs and software that produced this document. It does not vouch for the accuracy of the sources.",
    "status_reported": "REPORTED means the step finished and its results are shown with their evidence and limits.",
    "status_abstained": (
        "ABSTAINED means the step declined to answer at its stated error target. The reason and what would resolve it are listed under Abstentions and limits."
    ),
    "status_not_run": "NOT_RUN means the step did not finish in this run. Nothing is shown for it, and its absence is not a finding.",
    "status_denied": (
        "DENIED means the step was refused because a required permission or consent was not in place. "
        "Nothing is shown for it, and the refusal is not a finding."
    ),
    "no_resolution": "The step stated no action that would resolve this.",
    "ledger_empty": "No abstention, denial or unfinished step was recorded in this run.",
    "run_status_note": "Each step has its own status. Abstentions, denials, steps not run and stated limits are listed under Abstentions and limits.",
    "no_review": "No investigator review had been recorded when this dossier was assembled. Every candidate variant is shown as not reviewed.",
    "no_review_resolution": "A named investigator records a decision in a human session. The platform never records one.",
    "no_rows": "No evidence rows are shown for this section.",
    "no_coverage": "No coverage rows were supplied, so the platform cannot say whether any gene was adequately covered.",
    "sharing": (
        "This document has not been de-identified. A list of genes or variants can point to a person or to "
        "that person's relatives, so share it only with people who are entitled to see the case."
    ),
    "ai_use": (
        "AI-use disclosure: this document was assembled by deterministic software that uses no language "
        "model. Text from the pipeline steps is passed through as the steps wrote it. "
        "Models used by the steps are listed under Data and model versions. A manuscript that uses this "
        "document needs its own AI-use declaration by its authors."
    ),
}
SECTION_STATUS_NOTES = {
    ABSTAINED: "At least one step in this section abstained, so the section is incomplete.",
    NOT_RUN: "At least one step in this section did not run, so the section is incomplete.",
    DENIED: "At least one step in this section was denied, so the section is incomplete.",
}
STEP_NOTES = {
    "ABSTAINED": "This step declined to answer at its stated error target.",
    "DENIED": "This step was refused because a required permission or consent was not in place. A refusal is not a finding.",
    "BLOCKED": "This step did not run because an upstream step gave no answer. Nothing is shown for it, and its absence is not a finding.",
    "SKIPPED": "This step was skipped because its precondition did not apply. Nothing is shown for it, and its absence is not a finding.",
    "FAILED": "This step failed to complete. A failure is not a decline to answer and is not a negative finding.",
    "PENDING": "This step had not finished when the dossier was assembled. Nothing is shown for it, and its absence is not a finding.",
    "READY": "This step had not finished when the dossier was assembled. Nothing is shown for it, and its absence is not a finding.",
    "RUNNING": "This step had not finished when the dossier was assembled. Nothing is shown for it, and its absence is not a finding.",
    "CANCELLING": "This step was cancelled before it finished. Nothing is shown for it, and its absence is not a finding.",
    "CANCELLED": "This step was cancelled before it finished. Nothing is shown for it, and its absence is not a finding.",
}
# Coverage templates are the S17 NEG_TEXT texts; {ref} is the coverage source.
COVERAGE_TEXT = {
    "assessed_adequately": (
        "No candidate variant passed the platform filters in {gene}. Coverage was assessed as adequate ({ref}). This is not an exclusion of any variant."
    ),
    "assessed_with_gaps": (
        "No candidate variant passed the platform filters in {gene}. Coverage had gaps ({detail}; {ref}), so "
        "variants in those regions could not be seen. This is not an exclusion of any variant."
    ),
    "not_assessed": "{gene} was not assessed ({detail}); nothing can be said about it.",
    "coverage_unknown": (
        "No candidate variant passed the platform filters in {gene}. No coverage evidence was supplied, so "
        "the platform cannot say whether the gene was adequately covered. This is not an exclusion of any "
        "variant."
    ),
}
BLOCKED_RESOLUTION = "Resolve the upstream step {stage}; this step can run once it gives an answer."

# The text exempt from the guards by exact equality: the notice, the S17 fixed statements and this package's own fixed sentences.
EXEMPT_TEXTS = frozenset([RUO_NOTICE, RUO_HEADLINE, *FIXED.values(), *OWN.values(), *SECTION_STATUS_NOTES.values(), *STEP_NOTES.values()])


def ruo_notice_sha256() -> str:
    """Return the sha256 hex digest of the notice text (its first twelve characters are the prefix S17 quotes)."""
    return hashlib.sha256(RUO_NOTICE.encode("utf-8")).hexdigest()
