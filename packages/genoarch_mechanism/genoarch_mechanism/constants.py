"""Vocabularies, thresholds and notices of S06 (Step 6, mechanism and functional evidence), each with the section of the specification that states it.

"my pick" means the specification itself marks the value as the author's choice; UNVERIFIED means the specification does not state it and this
package chose it so that the code can run (listed in the README and the report). Research use only: nothing here is clinical.
"""

from __future__ import annotations

STAGE_NAME = "mechanism_context"
"""A10 section 2.2 stage 6 (`genoarch_schema.stage.A10_STAGE_NAMES`). S09 section 9 prices stages 5 and 6 together; this package emits one stage."""

FAMILIES = ("expression", "network", "organism", "variant_effect")
"""S06 section 2, S06Output.verdicts.families.name. Section 4.6: one vote per family."""

VERDICTS = ("plausible", "implausible", "unassessable")
"""S06 section 1 and section 2."""

OPERATOR_PROFILES = ("non_commercial_org", "commercial")
"""S06 section 2 (S06Input.operator_profile). Default `commercial`."""
DEFAULT_OPERATOR_PROFILE = "commercial"

BUILDS = ("GRCh38", "GRCh37")
LICENCE_CLASSES = ("A", "B", "C", "D")
"""A10 section 4.1: A open, B attribution, C share-alike (taint), D restricted (memory only)."""

GUARANTEES = ("stratum", "marginal", "none")
"""S06 section 2 (risk_ledger.guarantee). `marginal` is accepted by the model but never produced here: no section says when it arises (UNVERIFIED)."""

ABSTENTION_CODES = ("TISSUE_NOT_COVERED", "FAMILY_COVERAGE_LOW", "INCONCLUSIVE", "IMPLAUSIBLE_WITHHELD", "LICENCE_GATE")
"""S06 section 5, the abstention table."""

DEFAULT_ALPHA6 = 0.05
DEFAULT_MIN_FAMILIES = 2
DEFAULT_LR_PLAUSIBLE = 4.0
"""S06 section 2 (params defaults); lr_plausible 4 is "my pick" (section 4.6)."""

MIN_STRATUM_N = 100
"""S06 section 5(b): no implausible verdict where the stratum holds fewer than 100 calibration cases."""
IMPLAUSIBLE_MIN_COVERAGE = 0.8
"""S06 section 4.6: implausible needs a coverage weight of at least 0.8."""
STACK_CORRELATION_LIMIT = 0.3
"""S06 section 4.6 (my pick): above this residual correlation between family LLRs on the calibration set a logistic stack is needed (not built)."""
SPLICE_WINDOW_BP = 50
"""S06 section 4.5 (my pick): variants within 50 bp of a junction are eligible for the variant-effect family."""
CI_LEVEL = 0.80
"""S06 section 4.6: intervals are 80 percent."""
DEFAULT_MC_DRAWS = 2000
DEFAULT_MC_SEED = 20261223
"""UNVERIFIED as runtime values: the specification names 'Monte Carlo over bin posteriors' (4.6) and uses seed 20261223 only in its demonstration script."""
DEFAULT_NULL_SIZE = 200
"""S06 section 4.3 (my pick): z against 200 random genes matched on STRING degree and studied-ness."""
NETWORK_MIN_SCORE = 0.7
"""S06 section 4.3: experiments and databases channels at 700 or more (STRING scores are written 0 to 1000 there; this package reads 0 to 1)."""

ABSENCE_BLOCKED_STAGES = ("prenatal_onset", "neonatal_onset", "unknown_onset")
"""S06 section 4.1: for prenatal or neonatal onset without a fetal dataset presence counts and absence never does. `neonatal_onset` is the label of the
specification's worked example; `prenatal_onset` follows it; `unknown_onset` fails closed (UNVERIFIED: the specification is silent on unknown onset)."""

NONCODING_CONSEQUENCES = frozenset(
    {
        "intron_variant",
        "synonymous_variant",
        "splice_region_variant",
        "splice_donor_variant",
        "splice_acceptor_variant",
        "splice_donor_5th_base_variant",
        "splice_donor_region_variant",
        "splice_polypyrimidine_tract_variant",
        "5_prime_UTR_variant",
        "3_prime_UTR_variant",
        "non_coding_transcript_exon_variant",
        "non_coding_transcript_variant",
        "upstream_gene_variant",
        "downstream_gene_variant",
        "intergenic_variant",
        "regulatory_region_variant",
        "TF_binding_site_variant",
        "mature_miRNA_variant",
    }
)
"""S06 section 4.5: only variants that S03 marks non-coding, synonymous or within 50 bp of a junction. S03 gives the flag in production; this list of
Sequence Ontology consequence names was written from memory for the shim and is UNVERIFIED."""

RUO_NOTICE = "Research use only. Not a clinical report and not medical advice. This screen of mechanism evidence supports research triage and nothing else."
"""The wording of `genoarch_prov.NOTICE` plus one sentence. Every S06 output carries it (brief R12, scope guard)."""

FORBIDDEN_WORDS = (
    "diagnosis",
    "diagnostic",
    "diagnose",
    "pathogenic call",
    "patient-ready",
    "patient ready",
    "treatment",
    "therapy",
    "therapeutic",
    "dose",
    "dosage",
    "prescribe",
    "prescription",
    "clinically actionable",
    "should be treated",
    "drug design",
)
"""Stand-in lint list for output text (a stand-in for the production guard, per the udp-synthetic-examples skill). Output strings must not hold these."""

PROVENANCE_ACTIVITY = "stage:mechanism_context@0.1.0"
