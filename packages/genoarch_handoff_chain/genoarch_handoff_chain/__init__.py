"""Hand-off adapters from intake to reconciliation (research use only; synthetic data only).

Pure functions that sit between the stage packages of the chain S19, S01, S02, S03, S16, S20, S04 and S05. They import the R12 packages and add only the step
that is missing between two of them; nothing is copied from a package and no package is edited. An adapter returns what the receiving package's own model
accepts, or raises `HandoffRefused` with a fixed code (it never echoes input and never guesses). A gap that needs a specification edit or a change in a
package is in `docs/impl/IMP50/PATCH_NOTES.md`, not in code.
"""
from __future__ import annotations

from ._version import __version__
from .errors import REFUSALS, HandoffRefused
from .evidence import DraftBatch, EvidenceDraft, complete_draft, draft_from_segregation, drafts_from_curation, drafts_from_mito
from .feeds import PermitResult, ancestry_for_s03, permit_allows, permit_gate, s01_universe
from .ids import (
    IdSplit,
    S05IdGate,
    SampleMembers,
    SvEventParts,
    case_id_for,
    case_id_table,
    classify_variant_id,
    parse_sv_event,
    qualify_hgvsc,
    s05_accepts,
    s05_id_gate,
    sample_members,
    split_variant_ids,
    sv_event_id,
    variant_key_for,
)
from .reasons import Normalised, ReasonRow, action_token, normalise_abstention, reason_register, reason_table, unmapped_codes
from .s03_to_s04 import S04Variants, build_s04_input, frequency_flags, s04_variants
from .s05_inputs import PhenotypeInput, S05Build, S05Variants, build_s05_input, flatten_variants, gene_moi_for_s05, phenotype_input, s05_models
from .settings import (
    CALLER_SET,
    DEFAULT_ASSUMED,
    DEFAULT_FREQUENCY_POLICY,
    DEFAULT_PERMIT_POLICY,
    DEFAULT_REASON_PICKS,
    DEFAULT_SEGREGATION_POLICY,
    FrequencyFlagPolicy,
    PermitPolicy,
    ReasonPicks,
    SegregationPolicy,
    assumed_label,
)
from .vocab import BuildDecision, as_of_date, call_from_genotype, chain_build, moi_for_s05, moi_to_schema, ped_rows

__all__ = [
    "CALLER_SET", "DEFAULT_ASSUMED", "DEFAULT_FREQUENCY_POLICY", "DEFAULT_PERMIT_POLICY", "DEFAULT_REASON_PICKS", "DEFAULT_SEGREGATION_POLICY", "REFUSALS",
    "BuildDecision",
    "DraftBatch", "EvidenceDraft", "FrequencyFlagPolicy", "HandoffRefused", "IdSplit", "Normalised", "PermitPolicy", "PermitResult", "PhenotypeInput",
    "ReasonPicks",
    "ReasonRow", "S04Variants", "S05Build", "S05IdGate", "S05Variants", "SampleMembers", "SegregationPolicy", "SvEventParts", "__version__", "action_token",
    "ancestry_for_s03", "as_of_date", "assumed_label", "build_s04_input", "build_s05_input", "call_from_genotype", "case_id_for", "case_id_table",
    "chain_build",
    "classify_variant_id", "complete_draft", "draft_from_segregation", "drafts_from_curation", "drafts_from_mito", "flatten_variants", "frequency_flags",
    "gene_moi_for_s05", "moi_for_s05", "moi_to_schema", "normalise_abstention", "parse_sv_event", "ped_rows", "permit_allows", "permit_gate", "phenotype_input",
    "qualify_hgvsc", "reason_register", "reason_table", "s01_universe", "s04_variants", "s05_accepts", "s05_id_gate", "s05_models", "sample_members",
    "split_variant_ids", "sv_event_id", "unmapped_codes", "variant_key_for",
]
