"""Closed vocabularies, thresholds and the source catalogue of S21 (indication and unmet-need landscape). Research use only.

Every constant names the section of `S21 - Indication and unmet-need landscape.md` (the spec) or of its example folder `S21_examples/`
(`s21_rules.py`, `s21_output.schema.json`, `s21_input.schema.json`) that it comes from. A value the spec calls "my pick" is a starting value for the
owner (decision D-S21-n), not a validated cut-off, and is marked MY PICK here.
"""

from __future__ import annotations

from datetime import date

NODE_LANDSCAPE = "indication_landscape"  # spec section 1: node 1 (steps 21 and 21a)
NODE_POPULATION = "addressable_population"  # spec section 1: node 2 (step 21b)
STAGE_LABEL = "S21"
RUO = "Research use only; not a treatment recommendation."  # s21_output.schema.json $defs.ruo (a constant)

# ----- statuses (spec section 2; schema $defs.status) -------------------------------------------------------------------------------------------
COMPONENT_STATUSES = ("ASSESSED", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT", "NOT_APPLICABLE")
THERAPY_STATUSES = ("THERAPY_FOUND", "NO_THERAPY_FOUND_IN_SCOPE", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT")
# Statuses that leave a rung unknown. The reference rule (`s21_rules.maturity`) treats any status outside this set as "incomplete".
COMPLETE_STATUSES = frozenset({"ASSESSED", "THERAPY_FOUND", "NO_THERAPY_FOUND_IN_SCOPE"})
MAPPING_STATUSES = ("exact", "broader", "narrower", "ambiguous", "none")
MATCH_LEVELS = ("M1", "M2", "M3")  # spec 4.4: M1 exact disease, M2 parent group, M3 manifestation or complication (reported, not a rung)
THERAPY_MATCH_LEVELS = ("M1", "M2")  # schema therapy row: M3 therapy rows are not retrieved in v1
STRATA = ("K0", "K1", "K2", "K3", "K4")  # spec 4.6
STOP_OUTCOMES = ("proceed", "proceed_with_context", "stop_for_review")  # spec 4.7
STOP_REASONS = ("THERAPY_RECORDED", "MAPPING_NOT_EXACT", "AMBIGUOUS_MAPPING", "OUT_OF_DOMAIN")  # schema $defs.landscape.stop_rule
ABSTENTION_REASONS = (
    "below_threshold",
    "no_evidence_found",
    "ambiguous_mapping",
    "licence_forbids",
    "input_out_of_domain",
    "upstream_abstained",
    "sequence_too_long",
    "insufficient_credits",
)  # schema $defs.abstention.reason; spec 5 uses only ambiguous_mapping and input_out_of_domain for node 1
NODE1_ABSTENTION_REASONS = ("ambiguous_mapping", "input_out_of_domain")  # spec 5: "Node 1 abstains only when the disease cannot be fixed"
FRAME_LABELS = ("individualized", "cluster", "broader", "not_assessable")  # spec 2, 4.8
GROUP_DEFINITIONS = ("variant", "mechanism_group")
THERAPY_KINDS = ("approved_product_us", "approved_anywhere_open_targets", "label_text", "treatable_list")  # s21_rules.THERAPY_KINDS, spec 4.5
ASOF_MODES = ("live", "replay")  # spec 6
ASOF_SUPPORT = ("exact", "approximate", "none")  # spec 6, schema $defs.resource
LICENCE_LETTERS = ("A", "B", "C", "D")  # schema $defs.resource: D is restricted or unverified (A10)
OUTBOUND_KEY_KINDS = ("disease_term", "disease_id", "gene_symbol", "gene_id", "nct_id")  # schema $defs.outbound: the closed list (G02-062)
EPI_TYPES = ("Point prevalence", "Prevalence at birth", "Lifetime Prevalence", "Annual incidence", "Case(s)", "Family(ies)")
EPI_CLASSES = (">1/1,000", "1-5/10,000", "6-9/10,000", "1-9/100,000", "1-9/1,000,000", "<1/1,000,000", "Not yet documented", "Unknown")
MOI_VALUES = ("AD", "AR", "XLD", "XLR", "MT", "unknown")
S09_DECISIONS = ("proceed", "proceed_with_flags", "no_modality_fit", "abstain")  # s21_input.schema.json population_input (field names UNVERIFIED against S09)
MECHANISMS = ("LoF", "GoF", "DN")

# ----- thresholds (spec 4.3, 4.6, 4.8; s21_rules.py) ---------------------------------------------------------------------------------------------
PUBS_MIN = 5  # spec 4.6: K1 needs at least 5 PubMed hits. MY PICK (D-S21-6).
DISCORDANCE_RATIO = 5  # spec 4.3: flag PubMed versus Open Targets literature counts beyond a factor of 5. MY PICK.
INDIVIDUALIZED_MAX = 2  # spec 4.8: "up to 2"; follows the FDA draft ASO guidance (December 2021), per the spec.
CLUSTER_MAX = 9  # spec 4.8: 3 to 9 is cluster, 10 or more broader. MY PICK (D-S21-7).
# spec 4.2 and s21_rules.CLASS_BOUNDS_PER_100K: "my reading of the Orphadata class labels". UNVERIFIED against the Orphadata documentation.
CLASS_BOUNDS_PER_100K: dict[str, tuple[float, float | None]] = {
    ">1/1,000": (100.0, None),
    "1-5/10,000": (10.0, 50.0),
    "6-9/10,000": (60.0, 90.0),
    "1-9/100,000": (1.0, 9.0),
    "1-9/1,000,000": (0.1, 0.9),
    "<1/1,000,000": (0.0, 0.1),
}
# spec 6: the treatable seed is static to early 2021; for an as-of date before 2021-02 it is excluded (leakage guard).
SEED_EARLIEST_ASOF = date(2021, 2, 1)
# spec 5: a downstream stage merges any stratum with fewer than ceil(1/alpha) - 1 calibration cases into the next lower one (9 at alpha 0.10, S09's rule).
DEFAULT_ALPHA = "0.10"

# Rung order, descriptive, adapted from the PLUTO ladder (spec 4.6; s21_rules.RUNGS).
RUNGS = ("pub", "trial", "designation", "therapy")
# (stratum, rule id) evaluated top-down, first match wins (s21_rules.STRATA).
STRATUM_RULES = (
    ("K4", "K4.therapy_recorded"),
    ("K3", "K3.designated"),
    ("K2", "K2.trial_registered"),
    ("K1", "K1.described"),
    ("K0", "K0.default"),
)
FRAME_RULES = {  # s21_rules.frame
    "individualized": "F1.few_observations",
    "cluster": "F2.some_observations",
    "broader": "F3.many_observations",
    "not_assessable": "F0.no_count",
}
HAPLOSPECIFIC_HINT = "HAPLOSPECIFIC_MAY_WIDEN_POOL"  # spec 4.8: v1 emits a hint only
HAPLOSPECIFIC_REFS = ("UDL-04386", "UDL-06276")  # [KimMcManus26], [Sakaki26] (spec References)

# ----- source catalogue (spec section 3 licence classes; section 6 as-of support) ----------------------------------------------------------------
# name -> (licence letter, as-of support per spec section 6, who decides). The names are the resource names used in the example outputs.
SOURCE_CATALOGUE: dict[str, tuple[str, str]] = {
    "orphadata_science": ("B", "approximate"),  # spec 3: B (CC BY 4.0). spec 6: pin a release, row dates not seen, so approximate (the example file says exact)
    "fda_oopd_snapshot": ("D", "approximate"),  # spec 3: D until terms are read; spec 6: filter by designation date, approximate
    "clinicaltrials_gov_api_v2": ("B", "approximate"),  # spec 3: B; spec 6: drop rows first posted after D, status unrecoverable
    "open_targets_platform": ("A", "exact"),  # spec 3: A (CC0); spec 6: pinned release, evidence dates partial
    "pubmed_eutils": ("B", "approximate"),  # spec 3: B; spec 6: [dp] window, approximate
    "treatable_seed": ("B", "exact"),  # spec 3: B (article CC BY 4.0), D for the app; spec 6: static to early 2021
    "openfda": ("A", "approximate"),  # spec 3: A; as-of support not stated in spec 6 (UNVERIFIED, approximate assumed)
    "drugcentral": ("C", "none"),  # spec 3: C; spec 6: no dated history found
    "eu_designations": ("D", "none"),  # spec 3: D; spec 6: no dated history found
    "clinvar_eutils": ("B", "approximate"),  # spec 3: B (node 2); as-of support not stated in spec 6 (UNVERIFIED, approximate assumed)
}
# A count source named in a node 2 output maps to the resource that carries its version (the example calls the count source `clinvar_gene_list`).
SOURCE_ALIASES = {"clinvar_gene_list": "clinvar_eutils"}
# Which resource must carry the version and retrieval time of each number-bearing component (spec 6: every output carries resources[]).
COMPONENT_RESOURCES = {
    "epidemiology": "orphadata_science",
    "literature_pubmed": "pubmed_eutils",
    "literature_open_targets": "open_targets_platform",
    "trials": "clinicaltrials_gov_api_v2",
    "designations_us": "fda_oopd_snapshot",
    "population_counts": "clinvar_eutils",
}
THERAPY_SOURCE_NAMES = {  # therapy route -> (scope source name used in the example, resource name, row kind)
    "oopd_approved": ("fda_oopd_approved_products", "fda_oopd_snapshot", "approved_product_us"),
    "open_targets_drugs": ("open_targets_drug_rows", "open_targets_platform", "approved_anywhere_open_targets"),
    "openfda_label": ("openfda_label_text", "openfda", "label_text"),
    "treatable_seed": ("treatable_seed", "treatable_seed", "treatable_list"),
    "drugcentral": ("drugcentral", "drugcentral", ""),  # class C: never queried in v1 (D-S21-3); a request yields NOT_ASSESSED_LICENCE and no rows
}
RESOURCE_ORDER = (  # canonical order of resources[] (the order of the example outputs)
    "orphadata_science",
    "clinicaltrials_gov_api_v2",
    "fda_oopd_snapshot",
    "pubmed_eutils",
    "open_targets_platform",
    "treatable_seed",
    "openfda",
    "drugcentral",
    "eu_designations",
    "clinvar_eutils",
)
VIA_ORDER = ("orphadata_alignment", "open_targets_dbxref")  # schema example order of `mapping.via`
QUERY_ORDER = ("pubmed_eutils", "clinicaltrials_gov_api_v2", "openfda", "open_targets_platform", "clinvar_eutils")  # canonical order of outbound_queries

# ----- banners (spec section 7) ----------------------------------------------------------------------------------------------------------------
BANNER_US_ONLY = "US designations only"  # spec 7: 'No EU data: banner "US designations only"'
