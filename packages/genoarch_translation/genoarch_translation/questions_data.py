"""The 14 partner-question templates of S15 section 4.8 (``partner_questions.templates.json`` of the specification examples, version
``pq-2026-12-23.1``). Questions only: no protocols, no procedures, no numbers. Slots are filled by rule; no language model writes a question.

Partner types and wording need review by a clinical geneticist and a regulatory-affairs reader (owner decision D-S15-3). Copied by a one-off script.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

TEMPLATE_SET_VERSION = "pq-2026-12-23.1"
PARTNER_ORDER: Tuple[str, ...] = (
    "clinical_geneticist",
    "functional_wet_lab",
    "biobank_or_registry",
    "trial_methodologist",
    "regulatory_affairs",
    "bioethics_or_irb",
)

TEMPLATES: List[Dict[str, Any]] = [
    {
        "template_id": "Q-CLN-01",
        "partner_type": "clinical_geneticist",
        "trigger": {"kind": "ledger_code", "match": ["below_threshold", "nota_leads", "calibration_void"]},
        "text": (
            "The platform withheld a ranked answer for this case. From the clinical picture, which listed hypothesis would "
            "you rank first, and which single finding in the person would most change that ranking?"
        ),
    },
    {
        "template_id": "Q-CLN-02",
        "partner_type": "clinical_geneticist",
        "trigger": {"kind": "resolves_kind", "match": ["parental_genotypes"]},
        "text": ("Are parental genotypes available or obtainable for {gene}, and would segregation change how you weigh the candidate variant?"),
    },
    {
        "template_id": "Q-CLN-03",
        "partner_type": "clinical_geneticist",
        "trigger": {"kind": "ledger_code", "match": ["ANCESTRY_UNDERREPRESENTED", "UNRESOLVED_ANCESTRY"]},
        "text": (
            "Frequency filtering could not be certified for this ancestry group. Do you hold ancestry-matched frequency "
            "data, or a local cohort that could be queried, for the affected variants?"
        ),
    },
    {
        "template_id": "Q-CLN-04",
        "partner_type": "clinical_geneticist",
        "trigger": {"kind": "ledger_code", "match": ["no_omics_data"]},
        "text": (
            "No RNA, protein or metabolite results were supplied. Is a sample from a clinically accessible tissue "
            "available, and would a result change how you weigh {gene}?"
        ),
    },
    {
        "template_id": "Q-LAB-01",
        "partner_type": "functional_wet_lab",
        "trigger": {"kind": "ledger_code", "match": ["MECHANISM_CONFLICT", "MECHANISM_UNKNOWN"]},
        "text": (
            "Public evidence does not establish whether {gene} activity is raised or lowered in this condition. Which "
            "functional readout, in which cell or tissue context, would your group accept as decisive between loss and gain "
            "of function, and what would it take in time?"
        ),
    },
    {
        "template_id": "Q-LAB-02",
        "partner_type": "functional_wet_lab",
        "trigger": {"kind": "ledger_code", "match": ["FAMILY_COVERAGE_LOW"]},
        "text": ("Too few independent evidence families cover {gene}. Do you hold, or can you reach, expression or model data from a relevant tissue for it?"),
    },
    {
        "template_id": "Q-LAB-03",
        "partner_type": "functional_wet_lab",
        "trigger": {"kind": "ledger_code", "match": ["low_structural_confidence"]},
        "text": (
            "No structure of sufficient confidence covers the variant position in {gene}. Is a structure, or biochemical "
            "characterisation of that region, planned or available in your group or network?"
        ),
    },
    {
        "template_id": "Q-LAB-04",
        "partner_type": "functional_wet_lab",
        "trigger": {"kind": "ledger_code", "match": ["TARGET_DATA_SPARSE", "COVERAGE_CELLTYPE"]},
        "text": (
            "Public measured data were too sparse for the platform to rank compounds or to estimate a perturbation response "
            "for {gene}. Do you hold, or can you reach, measured activity data or reference-cell data for {gene}, and under "
            "what terms could they be shared with the platform?"
        ),
    },
    {
        "template_id": "Q-REG-01",
        "partner_type": "biobank_or_registry",
        "trigger": {"kind": "always"},
        "text": (
            "Does your registry or biobank hold natural-history or genotype data for conditions linked to {gene}, and under "
            "what access and consent terms could a consented, de-identified query be made?"
        ),
    },
    {
        "template_id": "Q-TRI-01",
        "partner_type": "trial_methodologist",
        "trigger": {"kind": "trial_relation", "match": ["inconsistent_with_s09_set"]},
        "text": (
            "Registry record {nct_id} states a mechanism class that differs from the platform's set for {gene}. Does that "
            "difference change how your team reads the record?"
        ),
    },
    {
        "template_id": "Q-TRI-02",
        "partner_type": "trial_methodologist",
        "trigger": {"kind": "evidence_level", "match": ["annotation_only"]},
        "text": (
            "The retrieval findings are annotation-level only. What level of evidence would your team require before "
            "treating any entry as more than a hypothesis?"
        ),
    },
    {
        "template_id": "Q-RGA-01",
        "partner_type": "regulatory_affairs",
        "trigger": {"kind": "section_present", "match": ["regulatory_map"]},
        "text": (
            "Which of the listed routes in {jurisdictions} does your institution treat as relevant at this stage of "
            "knowledge, and which stated conditions are unmet for this case?"
        ),
    },
    {
        "template_id": "Q-RGA-02",
        "partner_type": "regulatory_affairs",
        "trigger": {"kind": "section_status", "section": "orphan_designations", "status": "not_queried"},
        "text": (
            "Orphan and rare pediatric designations were not queried in this run. Do you hold current designation status, "
            "with jurisdiction and date, for products acting on {gene}?"
        ),
    },
    {
        "template_id": "Q-ETH-01",
        "partner_type": "bioethics_or_irb",
        "trigger": {"kind": "profile", "match": ["partner_share"]},
        "text": (
            "Sharing variant-level or detailed phenotype content with {partner} goes beyond the platform's attestation. "
            "Does your protocol cover onward sharing, and in what form?"
        ),
    },
]
