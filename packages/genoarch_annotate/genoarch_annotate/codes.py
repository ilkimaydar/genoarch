"""Closed vocabularies for Step 3 (S03) and sub-steps 3b and 3c (SB2): states, models, reason codes, abstention codes and exact messages.

Every code comes from the specification section named beside it. A code this package had to coin because the spec names none is marked
`UNVERIFIED name` in a comment and is listed in the README; the owner may rename it. Nothing here is clinical: the codes describe research triage only.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

RUO_NOTICE = "Research use only. Not a diagnosis, not clinical advice."

# --- S03 section 4.2: frequency states, tested in this order ---------------------------------------------------------------
COMMON = "COMMON"
RARE_RESOLVED = "RARE_RESOLVED"
UNRESOLVED_ANCESTRY = "UNRESOLVED_ANCESTRY"
UNRESOLVED_SPARSE = "UNRESOLVED_SPARSE"
FREQ_STATES: Tuple[str, ...] = (COMMON, RARE_RESOLVED, UNRESOLVED_ANCESTRY, UNRESOLVED_SPARSE)

# --- S03 section 2: model names and compound-heterozygous phase classes -----------------------------------------------------
MODEL_NAMES: Tuple[str, ...] = ("de_novo", "ad_inherited", "ar_hom", "ar_comp_het", "xl", "mt")
PHASES: Tuple[str, ...] = ("trans_confirmed", "cis", "unknown")

# --- S03 section 2 and 7: reasons a variant is removed from the shortlist (`excluded`) -----------------------------------------
EXCL_COMMON = "common_in_patient_group"  # S03 section 2 worked example
EXCL_OUT_OF_DOMAIN = "out_of_domain"  # S03 section 7
EXCL_QUALITY = "proband_genotype_fails_quality_gate"  # UNVERIFIED name; the gates themselves are S03 section 4.5
EXCL_NOT_CARRIED = "proband_does_not_carry_variant"  # UNVERIFIED name
EXCLUSION_REASONS: Tuple[str, ...] = (EXCL_COMMON, EXCL_OUT_OF_DOMAIN, EXCL_QUALITY, EXCL_NOT_CARRIED)

# Retained variants that fit no model are kept in `variants`, not removed; the reason is recorded on the variant (`fate`).
FATE_SHORTLISTED = "shortlisted"
FATE_NO_MODEL = "retained_no_model"  # UNVERIFIED name
FATE_EXCLUDED = "excluded"
NO_MODEL_FIT = "no_model_fit"  # UNVERIFIED name
NO_MODEL_FOR_CHROMOSOME = "no_model_defined_for_chromosome"  # UNVERIFIED name (S03 lists no Y-linked model)

# Model calls that were considered and withheld (an input was missing or a gate failed): never silent, listed in `withheld`.
WITHHELD_REASONS: Tuple[str, ...] = (
    "parent_genotype_unavailable",
    "parental_alt_reads_possible_mosaicism",
    "parent_alt_reads_unknown",
    "affected_relative_lacks_variant",
    "proband_sex_unknown_for_x_linked",
    "mother_does_not_carry",
    "pedigree_inconsistent",
)  # UNVERIFIED names; the rules are S03 section 4.5

# --- S03 section 5: abstention codes ----------------------------------------------------------------------------------------
ANCESTRY_UNDERREPRESENTED = "ANCESTRY_UNDERREPRESENTED"
NO_PEDIGREE = "NO_PEDIGREE"
PEDIGREE_INCONSISTENT = "PEDIGREE_INCONSISTENT"
BUILD_UNSUPPORTED = "BUILD_UNSUPPORTED"
VEP_UNAVAILABLE = "VEP_UNAVAILABLE"
NO_CALIBRATION_STRATUM = "NO_CALIBRATION_STRATUM"
ASOF_UNAVAILABLE = "ASOF_UNAVAILABLE"  # UNVERIFIED name: S03 section 6 states the as-of rule but names no code
S03_ABSTENTION_CODES: Tuple[str, ...] = (
    ANCESTRY_UNDERREPRESENTED,
    NO_PEDIGREE,
    PEDIGREE_INCONSISTENT,
    BUILD_UNSUPPORTED,
    VEP_UNAVAILABLE,
    NO_CALIBRATION_STRATUM,
    ASOF_UNAVAILABLE,
)

# Exact message templates (S03 section 5 table; the "gnomAD v4.1" of the spec text is the {release} placeholder here).
S03_MESSAGES: Dict[str, str] = {
    ANCESTRY_UNDERREPRESENTED: (
        "Absence from gnomAD {release} cannot show this variant is rare for a patient of {group} ancestry: the reference holds {an} alleles "
        "for this group here and threshold {t} needs {an_required}. Variants above the threshold were still removed. No variant was labelled "
        "rare for this ancestry and no population-absence evidence was passed to Step 4."
    ),
    NO_PEDIGREE: (
        "No pedigree was supplied, so no inheritance model can be tested. Genotype-pattern lists are shown but are not inheritance evidence, "
        "and compound-heterozygous pairs have unknown phase."
    ),
    PEDIGREE_INCONSISTENT: "The genotypes do not match the pedigree ({detail}); de novo and segregation calls are withheld.",
    BUILD_UNSUPPORTED: "Annotation is not available for build {build}.",
    VEP_UNAVAILABLE: "The annotation service is unreachable.",
    NO_CALIBRATION_STRATUM: "The shortlist has no recall guarantee: fewer than 100 calibration cases exist for {model}.",
    ASOF_UNAVAILABLE: "No {source} release dated on or before {date} is available, so {source} fields were not attached.",
}

# What resolves each abstention (S03 section 5, "Resolved by" column). Quantities are filled by the caller where the spec gives a formula.
S03_RESOLVES: Dict[str, List[Dict[str, Any]]] = {
    ANCESTRY_UNDERREPRESENTED: [
        {"action": "add unrelated same-ancestry controls (individuals)", "quantity": None},
        {"action": "use an ancestry-matched panel with at least this many alleles", "quantity": None},
        {"action": "test relatives for segregation", "quantity": None},
    ],
    NO_PEDIGREE: [{"action": "add parents or a trio", "quantity": None}, {"action": "add phased long reads", "quantity": None}],
    PEDIGREE_INCONSISTENT: [{"action": "check for a sample swap", "quantity": None}, {"action": "supply a corrected pedigree", "quantity": None}],
    BUILD_UNSUPPORTED: [{"action": "lift the variants over to GRCh38 or GRCh37 (Step 2)", "quantity": None}],
    VEP_UNAVAILABLE: [{"action": "retry later", "quantity": None}, {"action": "use the batch worker", "quantity": None}],
    NO_CALIBRATION_STRATUM: [{"action": "add calibration cases for this stratum", "quantity": None}],
    ASOF_UNAVAILABLE: [{"action": "choose a later as-of date or supply a replay set for this date", "quantity": 1}],
}

# --- SB2 section 2 and 5: 3b statuses and per-item codes ----------------------------------------------------------------------
CHECK_STATUSES: Tuple[str, ...] = ("VALID", "VALID_NORMALIZED", "VALID_ASSUMED", "INVALID", "UNRESOLVED", "NOT_AN_ALLELE", "OUT_OF_DOMAIN")
KEYED_STATUSES: Tuple[str, ...] = ("VALID", "VALID_NORMALIZED", "VALID_ASSUMED")
# Error and status codes with the status each gives. The code list is read from SB2_examples/sb2_checks.py (STATUS_OF); SB2 section 5 names only
# the four abstention codes and says "26 codes" in section 10 (SB2-01). Codes the example script does not list are not invented here.
HGVS_STATUS_OF: Dict[str, str] = {
    "HGVS_SYNTAX": "INVALID",
    "HGVS_REF_MISMATCH": "INVALID",
    "HGVS_POSITION_OUT_OF_RANGE": "INVALID",
    "HGVS_REF_EQ_ALT": "INVALID",
    "HGVS_RANGE_ORDER": "INVALID",
    "HGVS_INS_FLANKS": "INVALID",
    "HGVS_OFFSET_NOT_AT_EXON_EDGE": "INVALID",
    "HGVS_OFFSET_INSIDE_EXON": "INVALID",
    "HGVS_SYSTEM_MISMATCH": "INVALID",
    "HGVS_SERVICE_DISAGREES": "INVALID",
    "HGVS_UNVERSIONED": "UNRESOLVED",
    "HGVS_NOT_PINNED": "UNRESOLVED",
    "HGVS_NO_COORDS_FOR_BUILD": "UNRESOLVED",
    "HGVS_OUT_OF_DOMAIN": "OUT_OF_DOMAIN",
    "HGVS_PROTEIN_ONLY": "NOT_AN_ALLELE",
    "HGVS_IDENTITY": "NOT_AN_ALLELE",
}
HGVS_WARNING_CODES: Tuple[str, ...] = (
    "HGVS_NOT_3PRIME",
    "HGVS_INS_IS_DUP",
    "HGVS_FORM_CHANGED",
    "HGVS_DELINS_SIMPLIFIED",
    "HGVS_VCF_NOT_NORMALIZED",
    "HGVS_SHIFT_AT_EXON_EDGE",
    "HGVS_GENE_ONLY_MANE_SELECT",
    "HGVS_VIA_SERVICE",
    "HGVS_SERVICE_REFUSED",
    "HGVS_SERVICE_NO_ANSWER",
)
HGVS_CODES: Tuple[str, ...] = tuple(sorted(set(HGVS_STATUS_OF) | set(HGVS_WARNING_CODES)))

# --- SB2 section 5: abstention messages (exact) and what resolves them -------------------------------------------------------
HGVS_UNVERSIONED = "HGVS_UNVERSIONED"
HGVS_NOT_PINNED = "HGVS_NOT_PINNED"
HGVS_NO_COORDS_FOR_BUILD = "HGVS_NO_COORDS_FOR_BUILD"
HGVS_PROTEIN_ONLY = "HGVS_PROTEIN_ONLY"
PANEL_NOT_CHOSEN = "PANEL_NOT_CHOSEN"
PANEL_TERMS_REFUSED = "PANEL_TERMS_REFUSED"
PANEL_ASOF_REFUSED = "PANEL_ASOF_REFUSED"
SB2_MESSAGES: Dict[str, str] = {
    HGVS_UNVERSIONED: "{text} names {acc} without a version. No version was assumed. Nothing was sent off your device.",
    HGVS_NOT_PINNED: "{acc} is outside the offline reference set, so {text} was not checked. Nothing was sent off your device.",
    HGVS_NO_COORDS_FOR_BUILD: "No {build} coordinates exist offline for {acc}. Nothing was sent off your device.",
    HGVS_PROTEIN_ONLY: "A protein change does not name one DNA change. Candidates listed: {n}. None was used.",
    PANEL_NOT_CHOSEN: "No gene panel was chosen, so no panel tiers are shown.",
    PANEL_TERMS_REFUSED: "Panel {panel} was not used: its terms are not recorded as allowing this use.",
    PANEL_ASOF_REFUSED: "Panel {panel} cannot be shown as of {date}, so it was not used.",
}
SB2_RESOLVES: Dict[str, Dict[str, Any]] = {
    HGVS_UNVERSIONED: {"action": "give the accession with its version", "quantity": 1},
    HGVS_NOT_PINNED: {"action": "turn on the validation service for this case, or give a genomic form", "quantity": 1},
    HGVS_NO_COORDS_FOR_BUILD: {"action": "give GRCh38 coordinates, or turn on the validation service", "quantity": 1},
    HGVS_PROTEIN_ONLY: {"action": "give the c. or g. description", "quantity": 1},
    PANEL_NOT_CHOSEN: {"action": "choose or confirm a panel", "quantity": 1},
    PANEL_TERMS_REFUSED: {"action": "record the terms decision for this source", "quantity": 1},
    PANEL_ASOF_REFUSED: {"action": "use a panel with a dated version, or drop the as-of date", "quantity": 1},
}

# --- SB2 section 2 and 4: panel classes, tiers and history classes -----------------------------------------------------------
ENTRY_CLASSES: Tuple[str, ...] = ("not_evaluated", "low", "moderate", "high")  # ascending rank
CLASS_RANK: Dict[str, int] = {name: index for index, name in enumerate(ENTRY_CLASSES)}
TIERS: Tuple[str, ...] = ("P1", "P2", "P3")
PANEL_MODES: Tuple[str, ...] = ("tier", "restrict")
HISTORY_CLASSES: Tuple[str, ...] = ("none", "snapshot_from_now", "user_versioned")
LICENCE_CLASSES: Tuple[str, ...] = ("A", "B", "C", "D", "U", "lab")
PANEL_EXCLUSION_REASONS: Tuple[str, ...] = ("outside_panel", "below_min_class")
MOI_CHECKS: Tuple[str, ...] = ("consistent", "inconsistent", "unknown")


def render(template_code: str, table: Dict[str, str], **fields: Any) -> str:
    """Fill the exact message template of a code. Raises KeyError for an unknown code or a missing field (a message is never half filled)."""
    return table[template_code].format(**fields)


def abstention(code: str, table: Dict[str, str], resolves: List[Dict[str, Any]], extra: Optional[Dict[str, Any]] = None, **fields: Any) -> Dict[str, Any]:
    """One abstention in the S03 shape `{code, message, resolves_with}` plus the extra keys the caller names (for example `variants` or `panel`)."""
    row: Dict[str, Any] = {"code": code}
    if extra:
        row.update(extra)
    row["message"] = render(code, table, **fields)
    row["resolves_with"] = [dict(item) for item in resolves]
    return row
