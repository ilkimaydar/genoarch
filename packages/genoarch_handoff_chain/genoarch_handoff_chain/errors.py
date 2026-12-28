"""Refusals of the adapters: a fixed code and a fixed sentence, never an echo of the input.

An adapter either returns a value that the receiving package's own model accepts, or raises `HandoffRefused`. It never guesses a value: a missing
fact stays missing, and an abstention upstream stays an abstention downstream (research use only; nothing here is a result).
"""
from __future__ import annotations

REFUSALS: dict[str, str] = {
    "CASE_LABEL_INVALID": "the case label is empty, longer than 64 characters, or looks like a personal identifier",
    "SAMPLE_MAP_INVALID": "the sample map is empty or not a map of sample pseudonyms to sample names",
    "PEDIGREE_INVALID": "the pedigree cannot be placed (see the cause code)",
    "PROBAND_SAMPLE_UNKNOWN": "the proband is not a sample of the sample map",
    "VARIANT_ID_INVALID": "the text is neither a chrom-pos-ref-alt key nor a structural event id",
    "SV_EVENT_INVALID": "the structural event parts do not make an event id",
    "GENOTYPE_UNUSABLE": "the genotype cannot be written as one of ref, het, hom, hemi or nocall",
    "SEX_NEEDED_FOR_SEX_CHROMOSOME": "a genotype on X or Y needs the declared sex to be called hemizygous or not",
    "MOI_UNKNOWN_WORD": "the inheritance word is not in the table of this adapter",
    "MOI_X_LINKED_AMBIGUOUS": "a bare X-linked word does not say dominant or recessive; the stage that wrote it must say which",
    "TIER_UNKNOWN_WORD": "the tier or class word is not in the table of this adapter",
    "UNIVERSE_NOT_SUPPORTED": "the case universe has no S01 equivalent; S01 takes all or omim only",
    "ANCESTRY_STATUS_OWNER_DECISION": "ancestry declared from a lab report has no S03 source word until the owner decides",
    "ANCESTRY_GROUPS_NOT_SUPPLIED": "no table from S02 proximity labels to gnomAD groups was supplied",
    "PERMIT_TABLE_INVALID": "the permit object or the model family table has the wrong shape",
    "S03_VARIANT_INVALID": "an S03 variant record lacks the fields S04 reads",
    "HGVS_NO_ACCESSION": "the c. text has no accession and no MANE Select accession was supplied to qualify it",
    "ABSTENTION_SHAPE_UNKNOWN": "the object has the field names of no abstention shape this adapter knows",
    "ABSTENTION_CODE_UNMAPPED": "the abstention code has no A10 reason in the table of this stage",
    "ASOF_INVALID": "the case date is not an ISO date",
    "SEGREGATION_BLOCK_INVALID": "the segregation block lacks the fields the S04 draft needs",
    "STEP1_PARTS_MISSING": "the Step 1 result lacks the parts S05 reads; S05 runs genotype-led",
    "EVIDENCE_DRAFT_INCOMPLETE": "the draft lacks a public citation, an as-of date or a reviewer reference; only a person can supply them",
    "EVIDENCE_ROW_INVALID": "the evidence row does not have the shape of the stage that wrote it",
    "S05_ROW_INVALID": "the S04 or S03 record lacks fields that S05 reads",
    "S04_INPUT_INVALID": "the S04 input model refuses the assembled record (the cause names the kind of error, never the value)",
}


class HandoffRefused(ValueError):
    """An adapter that cannot convert without guessing. `code` is a key of `REFUSALS`; `cause` may name the code of the package that refused first."""

    def __init__(self, code: str, cause: str | None = None):
        if code not in REFUSALS:
            raise KeyError(code)
        super().__init__(f"{code}: {REFUSALS[code]}")
        self.code = code
        self.cause = cause


__all__ = ["REFUSALS", "HandoffRefused"]
