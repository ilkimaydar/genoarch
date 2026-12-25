"""Fixed vocabularies and texts of the research findings report.

Sources: S17 sections 2, 4 and 5 (plan file `S17 - Research findings report.md`) and the reference assembler that ships with it
(`S17_examples/s17_assemble_lint.py`, a specification aid). The notice and the fixed statements are NOT written here: they are imported from
`genoarch_dossier.constants`, which holds the one byte-exact copy of the S15 and S17 texts (S17 section 5: the notice is byte-identical to S15's
constant, sha256 prefix 0379e00fc64c). Anything marked "my pick" is not stated by a specification and is UNVERIFIED.
"""

from __future__ import annotations

from genoarch_dossier.constants import FIXED as _DOSSIER_FIXED
from genoarch_dossier.constants import RUO_NOTICE as RUO_NOTICE  # re-exported: the one byte-exact notice (S17 section 5)
from genoarch_dossier.constants import RUO_NOTICE_SHA256_PREFIX as RUO_NOTICE_SHA256_PREFIX

from ._version import __version__

ASSEMBLER_NAME = "genoarch_report"
ASSEMBLER_VERSION = __version__
RULE_ID = "monotone_downgrade_v1"  # S17 section 4.2
PROFILES = {"phase_a": ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08")}  # S17 section 2 (profile) and 4.1 (one envelope per stage S01 to S08)
OWN_STAGE = "S17"  # the stage name under which the report writes its own ledger entries

# Section titles are an enum of eight (S17 section 4.1); no "Results", "Interpretation" or "Conclusion" heading exists.
SECTION_ORDER = (
    "Run status",
    "Abstentions and limits",
    "Coverage and what was not tested",
    "Candidate variants",
    "Investigator review",
    "How to read this report",
    "Data and model versions",
    "Provenance",
)
FORBIDDEN_HEADINGS = ("results", "interpretation", "conclusion", "conclusions", "diagnosis", "recommendation", "recommendations")

# The eight statements every report carries (S17 section 5); `fewer3` joins when fewer than three hypotheses are listed.
REQUIRED_FIXED = (
    "research_report",
    "no_dx",
    "no_e2e",
    "reading_negative",
    "reading_positive",
    "reading_abstain",
    "signoff_note",
    "secondary_not_sought",
)
FIXED = {key: _DOSSIER_FIXED[key] for key in (*REQUIRED_FIXED, "fewer3", "prepared_not_sent")}

# Vocabularies (S17 section 2, `SignOff`, `Report`).
DECISIONS_DEFAULT = ("candidate", "rejected", "unknown")  # D-S17-3 recommends none of the extra decisions
DECISIONS_EXTRA = ("contributory", "causative")  # only when config.allow_causative
ACMG_CLASSES = ("benign", "likely_benign", "uncertain_significance", "likely_pathogenic", "pathogenic", "not_provided")
REASON_CODES = ("evidence_reviewed", "insufficient_evidence", "phenotype_mismatch", "segregation_pending", "technical_artefact_suspected", "other_no_text")
COVERAGE_REPORTABLE = ("assessed_adequately", "assessed_with_gaps", "not_assessed")  # the only states a source may report (S17 section 4.3)
COVERAGE_STATES = (*COVERAGE_REPORTABLE, "coverage_unknown")  # coverage_unknown is the default when no source reported
LICENCE_CLASSES = ("A", "B", "C", "D", "U")
WITHHELD_LICENCE_CLASSES = ("D", "U")  # U (unresolved) fails closed like D (S17 section 3)
STAGE_STATUSES = ("PENDING", "READY", "RUNNING", "SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED")
BAD_STATUS = frozenset({"ABSTAINED", "SKIPPED", "DENIED", "BLOCKED", "FAILED"})
ABSTAIN_VERDICTS = frozenset({"abstain", "abstained", "unassessable"})
DOWNGRADE_S06 = frozenset({"implausible"})  # S17 section 4.2
DOWNGRADE_S07 = frozenset({"contradicted", "discordant"})  # S17 section 4.2
CALIBRATING_GUARANTEES = ("stratum", "marginal", "class_conditional", "gate")  # a calibrated label needs one of these (reference lint, label rule)

# Evidence identifiers (the reference's PROV_RE): a provenance event, a version pin, or a stage's risk ledger. `ledger:S17` is the report's own ledger.
EVIDENCE_ID_PATTERN = r"^(?:prov_event:[0-9]+|pin:[0-9]+|ledger:S[0-9]{2})$"
SHA_PATTERN = r"^sha256:[0-9a-f]{64}$"

# Modalities a Phase A run can miss (S17 section 4.3). The owning stages are the spec's own pick, to be confirmed by the stage owners (UNVERIFIED).
MODALITIES = (
    ("snv_indel", ("S02", "S03", "S04")),
    ("structural_and_copy_number", ("S20",)),
    ("repeat_expansion", ()),
    ("mitochondrial_genome", ()),
    ("mosaic_variants", ()),
)

# Keys that may never appear in the report (S17 section 2: no signature, free-text, diagnosis, dose or recommendation field).
FORBIDDEN_KEYS = frozenset(
    {
        "dose",
        "dosage",
        "dosing",
        "regimen",
        "route",
        "smiles",
        "eligible",
        "eligibility",
        "recommendation",
        "efficacy",
        "signature",
        "signature_image",
        "signed_by",
        "e_signature",
        "approved_by",
        "diagnosis",
        "interpretation",
        "conclusion",
        "free_text",
        "email",
        "phone",
    }
)
# Integer-valued keys that are structure, not measurements: they need no provenance (reference STRUCT_KEYS).
STRUCT_KEYS = frozenset(
    {
        "rank",
        "pin_id",
        "seq",
        "n",
        "count",
        "n_cal",
        "n_total",
        "n_reviewed",
        "n_stale",
        "n_not_reviewed",
        "n_variants",
        "n_ledger",
        "ranks",
        "target_ranks",
        "carry_forward",
    }
)

# Refusal codes: S15's list and S17's five new ones (S17 section 5). `TEMPLATE` and `HASH` are this package's picks (UNVERIFIED): a stored report whose
# template set or content hash does not match what it was built from.
REFUSAL_CODES = (
    "INPUT",
    "ASOF",
    "RUO",
    "FORBIDDEN",
    "LEDGER",
    "PROVENANCE",
    "LABEL",
    "LICENCE",
    "HYPOTHESES",
    "SIGNOFF",
    "STALE",
    "NEGATIVE",
    "HGVS",
    "VERDICT",
    "TEMPLATE",
    "HASH",
)
