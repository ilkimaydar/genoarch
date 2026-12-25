"""Closed vocabularies, codes and constants with the section that gives each one. Anything the specification does not give is marked UNVERIFIED.

Sources: S05 = "S05 - Phenotype-genotype reconciliation" (draft-spec-v0.1); SB5 = "SB5 - Reconciliation and assay sub-steps 5a 5b 6a" (draft-spec-v0.1);
SB5-ref = the reference file `SB5_examples/sb5_contract.py` next to the spec (synthetic; read, not copied).
"""
from __future__ import annotations

RUO_NOTICE = "Research use only. Not a diagnosis, not clinical advice, not a test order."  # S05 section 5 message, SB5 section 12

# ---------------------------------------------------------------------------------------------------------------- S05
MODES = ("phenotype_and_genotype", "genotype_led", "phenotype_only")  # S05 section 2 S05Output.mode
WITHHELD_BECAUSE = ("below_threshold", "nota_leads", "calibration_void")  # S05 section 2 Gate.withheld_because
S05_NEXT_KINDS = ("parental_genotypes", "segregation", "extra_hpo_terms", "variant_reclassification",
                  "rna_or_sv_analysis", "ancestry_matched_frequencies", "reanalysis_later")  # S05 section 2 NextEvidence.kind
SB5_EXTRA_KINDS = ("functional_assay", "second_allele_search", "intake_item")  # SB5 "Conflicts with neighbours" 1: proposed additions to S05
ALL_NEXT_KINDS = S05_NEXT_KINDS + SB5_EXTRA_KINDS
TIERS = ("P", "LP", "VUS", "LB", "B")  # S05 section 2 VariantEvidence.tier
FREQ_STATES = ("COMMON", "RARE_RESOLVED", "UNRESOLVED_ANCESTRY", "UNRESOLVED_SPARSE")  # S05 section 2
MOI = ("AD", "AR", "XLD", "XLR", "MT")  # S05 section 2
RECESSIVE_MOI = frozenset({"AR", "XLR"})  # UNVERIFIED reading: the two recessive entries of the S05 MOI list

DEFAULT_ALPHA = 0.10  # S05 section 2 S05Input.alpha
STEP1_SHORTLIST = 100  # S05 section 4: Step 1's top 100 diseases (CP3's shortlist size)
CARRY_FORWARD_MAX = 3  # S05 section 7
CARRY_FORWARD_MIN_POSTERIOR = 0.05  # S05 section 7
# S05 section 7, "No VCF" row (my wording)
VCF_ASK = "No variant file (VCF) was supplied. Adding one lets the variant evidence be weighed and may separate the candidates."
NO_QUALIFYING_VARIANT_LR = 1 / 20  # S05 section 4: LIRICAL's hand-set constant without a qualifying variant (read by the spec's author, not re-read here)

# v0 scoring choices that the specification leaves to fitting (S05 T6, T7: conditional logit on real reference data, which is not built here).
UNFITTED_TEMPERATURE = 1.0  # UNVERIFIED: no spec value; the spec's example uses 2.0 for an invented certificate
PHENOTYPE_ABSENT_POSTERIOR = 0.01  # UNVERIFIED: floor used for a hypothesis that Step 1 did not list
PROBABILITY_EPS = 1e-6  # UNVERIFIED: clip before a logit or a log ratio

# ---------------------------------------------------------------------------------------------------------------- 5a
STATUSES_5A = ("unexamined", "refinement", "contradicted", "not_yet_expected", "matched", "record_conflict")  # SB5 section 2
STATUS_ORDER_5A = {"unexamined": 0, "refinement": 0, "contradicted": 1, "record_conflict": 2, "not_yet_expected": 3, "matched": 4}  # SB5-ref
MIN_TERMS_5A = 5  # SB5 section 5 (my pick there, SB5-D9)
FREQUENCY_CLASS_MIDPOINTS = {  # SB5 section 4 (5a item 4) and SB5-ref; ids not re-read in the HPO release in this session
    "HP:0040280": 1.0, "HP:0040281": 0.895, "HP:0040282": 0.545, "HP:0040283": 0.17, "HP:0040284": 0.025, "HP:0040285": 0.0,
}
UNKNOWN_FREQUENCY = 0.5  # SB5 section 4 (5a item 4)
ONSET_LOWER_YEARS = {  # SB5-ref ONSET_LOWER_YEARS ("lower bounds from the pinned hp.json definitions"; hp.json not read here: UNVERIFIED)
    "HP:0003581": 16.0, "HP:0011462": 16.0, "HP:0003596": 40.0, "HP:0003584": 60.0, "HP:0011463": 1.0, "HP:0003621": 5.0,
}

# ---------------------------------------------------------------------------------------------------------------- 5b
COST_CLASSES = ("C0", "C1", "C2", "C3", "C4")  # SB5 section 4 (5b item 4): ordinal, never prices
COST_ORDER = {name: i for i, name in enumerate(COST_CLASSES)}
NULL_DRAWS = 2000  # SB5 section 4 (5b item 3)
NULL_QUANTILE = 0.95  # SB5 section 4 (5b item 3)
NULL_SEED = 20261223  # SB5-ref input default; the spec says only "fixed seed"
TEMPERATURE_SENSITIVE_RATIO = 0.25  # SB5 section 4 (5b item 2)
LIKELIHOOD_FLOOR = 1e-6  # SB5-ref: floor on outcome probabilities (UNVERIFIED in the spec text)
LEDGER_DEPENDENT_KINDS = frozenset({"rna_or_sv_analysis", "parental_genotypes", "second_allele_search"})  # UNVERIFIED reading of "sequencing and omics kinds"

# ---------------------------------------------------------------------------------------------------------------- 6a
CODES_6A = ("NO_VALIDATED_CONTROLS", "MECHANISM_MISMATCH", "ASSAY_CLASS_NOT_APPLICABLE", "VARIANT_NOT_MAPPABLE", "CIRCULAR_CONTROLS",
            "LICENCE_GATE", "RESULT_AFTER_ASOF", "ODDSPATH_MISMATCH", "AWAITING_ATTESTATION")  # SB5 section 5 (6a): nine codes
STRENGTH_RANK = {"none": 0, "Supporting": 1, "Moderate": 2, "Strong": 3, "Very Strong": 4}
HOSTED_LICENCES = ("CC0", "CC-BY", "user_supplied")  # SB5-ref assess_assay (the spec names the gate but not the list: UNVERIFIED)
# Brnich 2019 Table 3 as given in SB5 section 4 (6a item 2); equality at each edge is the spec's own pick.
ODDSPATH_EDGES = {"BS3_strong": 0.053, "BS3_moderate": 0.23, "BS3_supporting": 0.48, "indeterminate_high": 2.1, "PS3_moderate": 4.3,
                  "PS3_strong": 18.7, "PS3_very_strong": 350.0}
CONTROL_COUNT_SUPPORTING_MAX = 10  # SB5 section 4 (6a item 2): Supporting up to 10 variant controls, Moderate from 11 (my pick there)
CONCORDANCE_CAP = 0.90  # SB5 section 4 (6a item 2), my pick there
ODDSPATH_MISMATCH_TOLERANCE = 0.10  # SB5-ref: relative difference allowed between a supplied and a recomputed OddsPath (UNVERIFIED in the spec)
