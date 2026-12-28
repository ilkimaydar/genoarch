"""CaseIntake and the S19 completeness triage (rules R01 to R20).

Source: `S19 - Case intake and completeness triage.md` (sections 4.1 to 4.3) and the executable reference `S19_examples/s19_contract.py`.
S19 keeps the prior-testing ledger and `f1_case_ref` in its own `CaseIntake` (owner decision D-S19-1, sibling object); here they sit in
`CaseSpec` (task brief for IMP01), so `CaseIntake` holds the remaining blocks and `completeness_triage(case, intake)` reads both.

Adaptations to that split, all flagged for the owner:
* R01 is MISSING when the F1 gate is not OPEN **or** the case has no `f1_case_ref` (without a reference no gate can be read).
* With no intake the triage fails closed: the gate is UNKNOWN, so the verdict is HOLD (abstention HOLD_F1_GATE).
* `intake_year` falls back to `case.created_year` when no intake is given.
* A schema failure reports field paths only and leaves `spec_hash`, `intake_hash` and `case_id` empty (S19 hashes the raw input, which would
  expose low-entropy identifiers to a dictionary attack).

The verdict is a deterministic rule result, not a probability; nothing here evaluates consent (the F1 gate flag is read, never decided).
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal, Optional

from pydantic import Field, StrictBool, StrictFloat, StrictInt, StringConstraints, ValidationError, model_validator
from pydantic_core import PydanticCustomError

from ._types import StrictModel, safe_error_paths
from .canonical import sha256_hex
from .case import (
    EXOME_GENOME_METHODS,
    NEEDS_BUILD_METHODS,
    RAW_DATA_KINDS,
    SEQ_METHODS,
    CaseSpec,
    CreatedYear,
    PriorTest,
    Year,
)

INTAKE_SCHEMA_VERSION = "1.0"
RULESET_VERSION = "S19-rules-0.1"

# Validation rules of the intake models (cross-field, so a JSON Schema cannot state them). The S19 triage rules R01 to R20 are `RULES` below.
INTAKE_RULES: dict[str, str] = {
    "IN-01": "a prior variant names a gene, an hgvs_g or an hgvs_c",
    "IN-02": "prior_variants_status LISTED requires, and only allows, a non-empty prior_variants list",
    "IN-03": "variant_id values must be distinct",
}

Tri = Literal["YES", "NO", "UNKNOWN"]
Gene = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9-]{0,14}$")]  # symbol-shaped token; the HGNC allow-list is the real guard
VarId = Annotated[str, StringConstraints(pattern=r"^V[0-9]{2}$")]
HgvsG = Annotated[str, StringConstraints(pattern=r"^(chr)?[0-9XYM]+:g\.[0-9]+[ACGT]+>[ACGT]+$")]  # identical to the A10 CaseSpec v1 pattern
_POS = r"(?:[-*]?[0-9]+(?:[+-][0-9]+)?)"
_EDIT = r"(?:[ACGT]>[ACGT]|del[ACGT]*|dup[ACGT]*|ins[ACGT]+|delins[ACGT]+|inv|=)"
# coding (c.), non-coding (n.) and mitochondrial (m.) forms; a format filter, not a validity check
_HGVS_PREFIX = r"(?:NM_[0-9]{6,9}\.[0-9]{1,3}:c|NR_[0-9]{6,9}\.[0-9]{1,3}:n|NC_[0-9]{6}\.[0-9]{1,3}:m)"
HgvsC = Annotated[str, StringConstraints(pattern="^" + _HGVS_PREFIX + r"\." + _POS + "(?:_" + _POS + ")?" + _EDIT + "$")]
Acmg = Literal["PATHOGENIC", "LIKELY_PATHOGENIC", "UNCERTAIN_SIGNIFICANCE", "LIKELY_BENIGN", "BENIGN", "NOT_PROVIDED"]
Moi = Literal["AD", "AR", "XLD", "XLR", "MT", "UNKNOWN"]
Severity = Literal["BLOCKING", "LIMITING", "ADVISORY"]
ItemStatus = Literal["PRESENT", "MISSING", "NOT_APPLICABLE", "ATTESTED_UNVERIFIED"]
Priority = Literal["HIGH", "MEDIUM", "LOW"]
Verdict = Literal["READY", "READY_WITH_LIMITS", "HOLD"]


class PhenotypingInfo(StrictModel):
    source: Literal["CLINICIAN_CODED", "PATIENT_REPORTED", "TEXT_EXTRACTED_REVIEWED", "TEXT_EXTRACTED_UNREVIEWED", "UNKNOWN"]
    last_review_year: Optional[Year]


class PriorVariant(StrictModel):
    variant_id: VarId
    test_id: Annotated[str, StringConstraints(pattern=r"^T[0-9]{2}$")]
    gene: Optional[Gene]
    hgvs_g: Optional[HgvsG]
    hgvs_c: Optional[HgvsC]
    assembly: Literal["GRCh37", "GRCh38", "UNKNOWN"]
    reported_class: Acmg
    zygosity: Literal["HET", "HOM", "HEMI", "UNKNOWN"]
    origin: Literal["DE_NOVO", "MATERNAL", "PATERNAL", "INHERITED_UNKNOWN_PARENT", "PARENTS_NOT_TESTED", "UNKNOWN"]
    reported_gene_moi: Moi
    lab_phenotype_fit: Literal["FIT", "PARTIAL_FIT", "MISFIT", "NOT_STATED"]

    @model_validator(mode="after")
    def _identifiable_variant(self) -> "PriorVariant":
        if self.gene is None and self.hgvs_g is None and self.hgvs_c is None:
            raise PydanticCustomError("IN-01", INTAKE_RULES["IN-01"])
        return self


class FamilySummary(StrictModel):
    """Presence flags only. Pedigree structure and validation belong to step 16 and S03."""

    parents_available: Literal["BOTH", "MOTHER_ONLY", "FATHER_ONLY", "NONE", "UNKNOWN"]
    affected_relatives: Literal["NONE", "ONE", "TWO_OR_MORE", "UNKNOWN"]
    parental_consanguinity: Tri
    pedigree: Literal["NONE", "DRAWN_ONLY", "STRUCTURED_AVAILABLE", "UNKNOWN"]


class SampleAvailability(StrictModel):
    """Coded flags about follow-up feasibility. Provenance and consent for samples stay in F1."""

    proband_dna: Tri
    proband_rna_or_tissue: Tri
    parent_dna: Tri
    affected_relative_dna: Tri
    resampling_possible: Tri


class CaseIntake(StrictModel):
    """The S19 intake blocks that are not in CaseSpec. Every field is an enumeration, a pattern-constrained token or a bounded integer."""

    schema_version: Literal["1.0"] = "1.0"
    f1_gate: Literal["OPEN", "CLOSED", "UNKNOWN"]  # read from F1, never evaluated here
    intake_year: CreatedYear
    phenotyping: PhenotypingInfo
    prior_variants_status: Literal["LISTED", "NONE_REPORTED", "UNKNOWN"]
    prior_variants: list[PriorVariant] = Field(default_factory=list, max_length=25)
    family: FamilySummary
    samples: SampleAvailability
    ancestry_status: Literal["DECLARED_SELF", "DECLARED_FROM_LAB", "NOT_DECLARED", "DECLINED"]

    @model_validator(mode="after")
    def _consistent(self) -> "CaseIntake":
        if (self.prior_variants_status == "LISTED") != bool(self.prior_variants):
            raise PydanticCustomError("IN-02", INTAKE_RULES["IN-02"])
        ids = [v.variant_id for v in self.prior_variants]
        if len(set(ids)) != len(ids):
            raise PydanticCustomError("IN-03", INTAKE_RULES["IN-03"])
        return self

    @classmethod
    def unknown(cls, intake_year: int) -> "CaseIntake":
        """The fail-closed intake used when none is supplied: the gate and every flag UNKNOWN."""
        return cls(
            f1_gate="UNKNOWN",
            intake_year=intake_year,
            phenotyping=PhenotypingInfo(source="UNKNOWN", last_review_year=None),
            prior_variants_status="UNKNOWN",
            family=FamilySummary(parents_available="UNKNOWN", affected_relatives="UNKNOWN", parental_consanguinity="UNKNOWN", pedigree="UNKNOWN"),
            samples=SampleAvailability(
                proband_dna="UNKNOWN", proband_rna_or_tissue="UNKNOWN", parent_dna="UNKNOWN", affected_relative_dna="UNKNOWN", resampling_possible="UNKNOWN"
            ),
            ancestry_status="NOT_DECLARED",
        )


class TriageConfig(StrictModel):
    """Thresholds. The defaults are S19's own picks (owner decision D-S19-6), not evidence-based values: UNVERIFIED, expose as configuration."""

    min_present_terms: Annotated[StrictInt, Field(ge=1, le=60)] = 3  # UNVERIFIED default, S19 section 4.1 "3 terms ... my picks (D-S19-6)"
    pre_acmg_year: Annotated[StrictInt, Field(ge=1990, le=2100)] = 2015  # UNVERIFIED default: the ACMG/AMP standards year, S19 section 4.3
    review_stale_after_years: Annotated[StrictInt, Field(ge=1, le=20)] = 1  # UNVERIFIED default, S19 section 4.1 "one year ... my picks (D-S19-6)"


DEFAULT_CONFIG = TriageConfig()

# rule -> (code, severity, consumers, ask-key, effect); per-record rules add the record id to the ask-key.
RULES: dict[str, tuple[str, Severity, list[str], str, str]] = {
    "R01": ("F1_GATE_NOT_OPEN", "BLOCKING", ["ALL"], "ASK_F1_GATE", "no stage runs"),
    "R02": ("NOTHING_TO_ANALYSE", "BLOCKING", ["ALL"], "ASK_PHENOTYPE_OR_VARIANT", "no stage runs"),
    "R03": ("NO_PHENOTYPE_TERMS", "LIMITING", ["S01", "S05"], "ASK_PHENOTYPE", "S01 and S05 cannot rank by phenotype"),
    "R04": ("FEW_PHENOTYPE_TERMS", "LIMITING", ["S01", "S05"], "ASK_PHENOTYPE_MORE", "phenotype ranking is weakly constrained"),
    "R05": ("ONSET_UNKNOWN", "LIMITING", ["S01", "S03"], "ASK_ONSET", "onset-based filters and priors are skipped"),
    "R06": ("PHENOTYPE_REVIEW_UNKNOWN_OR_OLD", "ADVISORY", ["S01", "S08"], "ASK_PHENOTYPE_REVIEW", "re-phenotyping is not triggered"),
    "R07": ("PRIOR_TESTS_STATUS_UNKNOWN", "LIMITING", ["S02", "S05", "S08"], "ASK_PRIOR_TESTS", "negatives cannot be read; assays may be duplicated"),
    "R08": ("TEST_YEAR_UNKNOWN", "LIMITING", ["S08"], "ASK_TEST_YEAR", "elapsed-time rerun trigger cannot be computed"),
    "R09": ("TEST_BUILD_UNKNOWN", "LIMITING", ["S02"], "ASK_TEST_BUILD", "coordinates of reported findings are ambiguous"),
    "R10": (
        "COVERAGE_STATEMENT_MISSING", "LIMITING", ["2b", "S02", "S05"], "ASK_COVERAGE", "S02 abstains on candidate-gene coverage; negatives not exclusions"
    ),
    "R11": ("RAW_DATA_NOT_HELD", "ADVISORY", ["S08", "2a"], "ASK_RAW_DATA", "only report-level reanalysis is possible"),
    "R12": ("PRIOR_VARIANTS_NOT_LISTED", "LIMITING", ["S03", "S04", "S08"], "ASK_PRIOR_VARIANTS", "reported VUS cannot be re-interpreted"),
    "R13": ("PRIOR_VARIANT_DETAIL_GAP", "ADVISORY", ["S03", "S04"], "ASK_VARIANT_DETAIL", "origin or zygosity not used in inheritance filtering"),
    "R14": ("PARENTS_AVAILABILITY_UNKNOWN", "LIMITING", ["S03"], "ASK_PARENTS", "de novo and segregation logic is skipped"),
    "R15": ("FAMILY_HISTORY_UNKNOWN", "LIMITING", ["S03"], "ASK_FAMILY_HISTORY", "inheritance prior stays uninformative"),
    "R16": ("PEDIGREE_NOT_STRUCTURED", "ADVISORY", ["16", "S03"], "ASK_PEDIGREE", "segregation analysis is not available"),
    "R17": ("SAMPLE_AVAILABILITY_UNKNOWN", "ADVISORY", ["S05"], "ASK_SAMPLES", "L4 cannot tell which assays are feasible"),
    "R18": ("ANCESTRY_NOT_DECLARED", "ADVISORY", ["S03"], "ASK_ANCESTRY_STATUS", "S03 uses its undeclared-ancestry path"),
    "R19": ("SPEC_ASSEMBLY_MISSING", "LIMITING", ["S02"], "ASK_ASSEMBLY", "variants cannot be placed on a build"),
    "R20": ("PRIOR_RESULT_SELF_REPORTED", "ADVISORY", ["S05", "S08"], "ASK_REPORT_COPY", "result is attested, not verified"),
}

MESSAGES = {
    "HOLD_F1_GATE": (
        "Analysis is paused because this case's data-use record (step F1) is not marked open. "
        "Nothing was run. Complete or open the record in F1, then submit the intake again."
    ),
    "HOLD_NOTHING_TO_ANALYSE": (
        "There is nothing to analyse yet: the case has no phenotype terms and no variants. "
        "Add at least one coded phenotype term or one variant, then submit again."
    ),
    "HOLD_SCHEMA": (
        "The intake was rejected because some fields are not allowed or not coded. "
        "Only the field paths are listed, not their values. Replace them with coded choices and submit again."
    ),
}
_PRIORITY = {"BLOCKING": "HIGH", "LIMITING": "MEDIUM", "ADVISORY": "LOW"}
_PRIORITY_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


# ---- output -----------------------------------------------------------------------------------------------------------------
class TriageItem(StrictModel):
    rule: str
    code: str
    status: ItemStatus
    severity: Severity
    subject: Optional[str] = None
    consumers: list[str]


class TriageRequest(StrictModel):
    """Shaped like S05's NextEvidence so L4 can take it: `kind` and `source` are proposed new values, existing values are unchanged."""

    kind: Literal["intake_item"] = "intake_item"
    source: Literal["S19"] = "S19"
    item_code: str
    rule: str
    priority: Priority
    effect: str
    gain: Optional[StrictFloat] = None  # no calibrated gain in v0


class RerunReason(StrictModel):
    reason: Literal["ELAPSED_OVER_1Y", "ELAPSED_POSSIBLY_OVER_1Y", "PHENOTYPE_UPDATED_SINCE_TEST", "VARIANTS_REPORTED"]
    restart_stage: Literal["S01", "S03", "S04"]


class LedgerRow(StrictModel):
    test_id: str
    method: str
    analysis_scope: str
    result: str
    report_year: Optional[StrictInt]
    years_elapsed: Optional[StrictInt]
    elapsed_class: Literal["SAME_YEAR", "POSSIBLY_GT_1Y", "GT_1Y", "UNKNOWN"]
    strong_negative: StrictBool
    basis: Literal["REPORT_OR_RAW_DATA_HELD", "SELF_REPORTED"]
    rerun: list[RerunReason]


class PriorVariantRow(StrictModel):
    variant_id: str
    test_id: str
    gene: Optional[str]
    reported_class: str
    flags: list[Literal["REPORTED_AT_OR_BEFORE_ACMG_2015", "SINGLE_HET_IN_RECESSIVE_GENE", "LAB_PHENOTYPE_MISFIT"]]
    priority: Priority


class TriageAbstention(StrictModel):
    code: Literal["HOLD_F1_GATE", "HOLD_NOTHING_TO_ANALYSE", "HOLD_SCHEMA"]
    message: str
    fields: list[str] = Field(default_factory=list)


class Feeds(StrictModel):
    """Summaries for S01 to S05 and S08, as built in the S19 reference contract (their shapes are not separately specified in the S19 note)."""

    s01: dict[str, Any]
    s02: dict[str, Any]
    s03: dict[str, Any]
    s04: dict[str, Any]
    s05: dict[str, Any]
    s08: dict[str, Any]


class TriageResult(StrictModel):
    """S19Output. `calibration` is fixed: nothing here is calibrated."""

    schema_version: Literal["1.0"] = "1.0"
    ruleset_version: str = RULESET_VERSION
    case_id: Optional[str]
    f1_case_ref: Optional[str]
    spec_hash: Optional[str]
    intake_hash: Optional[str]
    intake_supplied: StrictBool
    verdict: Verdict
    abstention: Optional[TriageAbstention] = None
    calibration: Literal["NOT_CALIBRATED_V0"] = "NOT_CALIBRATED_V0"
    checklist: list[TriageItem]
    ledger: list[LedgerRow]
    prior_variants: list[PriorVariantRow]
    requests: list[TriageRequest]
    feeds: Feeds


def _hash(obj: Any) -> str:
    return "sha256:" + sha256_hex(obj)


def _elapsed_class(years: Optional[int]) -> str:
    if years is None:
        return "UNKNOWN"
    return "SAME_YEAR" if years <= 0 else "POSSIBLY_GT_1Y" if years == 1 else "GT_1Y"


def _ledger_row(test: PriorTest, intake_year: int, review_year: Optional[int]) -> LedgerRow:
    held = bool(RAW_DATA_KINDS & set(test.data_available)) or "REPORT_ON_FILE" in test.data_available
    years = None if test.report_year is None else intake_year - test.report_year
    elapsed = _elapsed_class(years)
    rerun: list[RerunReason] = []
    if elapsed == "GT_1Y":
        rerun.append(RerunReason(reason="ELAPSED_OVER_1Y", restart_stage="S03"))
    elif elapsed == "POSSIBLY_GT_1Y":
        rerun.append(RerunReason(reason="ELAPSED_POSSIBLY_OVER_1Y", restart_stage="S03"))
    if review_year is not None and test.report_year is not None and review_year > test.report_year:
        rerun.append(RerunReason(reason="PHENOTYPE_UPDATED_SINCE_TEST", restart_stage="S01"))
    if test.result in ("VUS_ONLY", "PARTIAL_FINDING"):
        rerun.append(RerunReason(reason="VARIANTS_REPORTED", restart_stage="S04"))
    return LedgerRow(
        test_id=test.test_id, method=test.method, analysis_scope=test.analysis_scope, result=test.result, report_year=test.report_year,
        years_elapsed=years, elapsed_class=elapsed,
        strong_negative=(test.method in EXOME_GENOME_METHODS and test.analysis_scope == "EXOME_OR_GENOME_WIDE" and test.result == "NEGATIVE"),
        basis="REPORT_OR_RAW_DATA_HELD" if held else "SELF_REPORTED", rerun=rerun,
    )


def _prior_variant_row(variant: PriorVariant, intake: CaseIntake, tests: dict[str, PriorTest], config: TriageConfig) -> PriorVariantRow:
    test = tests[variant.test_id]
    flags: list[str] = []
    if test.report_year is not None and test.report_year <= config.pre_acmg_year:
        flags.append("REPORTED_AT_OR_BEFORE_ACMG_2015")
    same_gene = [w for w in intake.prior_variants if w.test_id == variant.test_id and w.gene == variant.gene and variant.gene]
    if variant.zygosity == "HET" and variant.reported_gene_moi == "AR" and variant.gene and len(same_gene) == 1:
        flags.append("SINGLE_HET_IN_RECESSIVE_GENE")
    if variant.lab_phenotype_fit == "MISFIT":
        flags.append("LAB_PHENOTYPE_MISFIT")
    if variant.reported_class in ("BENIGN", "LIKELY_BENIGN"):
        priority = "LOW"
    elif variant.reported_class in ("UNCERTAIN_SIGNIFICANCE", "LIKELY_PATHOGENIC", "PATHOGENIC") and flags:
        priority = "HIGH"
    else:
        priority = "MEDIUM"
    return PriorVariantRow(
        variant_id=variant.variant_id, test_id=variant.test_id, gene=variant.gene, reported_class=variant.reported_class,
        flags=flags, priority=priority,
    )


def completeness_triage(case: CaseSpec, intake: Optional[CaseIntake] = None, *, config: TriageConfig = DEFAULT_CONFIG) -> TriageResult:
    """Apply S19 rules R01 to R20. Pure: the same inputs give the same result; no clock, no network.

    Inputs: a CaseSpec (phenotype terms, onset, variants, assembly, prior-testing ledger, `f1_case_ref`), an optional CaseIntake (gate, review
    year, prior variants, family, samples, ancestry) and thresholds. Without an intake every flag is UNKNOWN and the verdict is HOLD.
    Output: verdict (HOLD if a BLOCKING item is missing, READY_WITH_LIMITS if a LIMITING one is, else READY), checklist, ledger,
    prior-variant rows, de-duplicated coded requests, and feeds. A prior variant that names a test absent from the ledger gives HOLD_SCHEMA.
    """
    supplied = intake is not None
    intake = intake if intake is not None else CaseIntake.unknown(case.created_year)
    tests = {t.test_id: t for t in case.prior_tests}
    dangling = [f"prior_variants.{i}.test_id" for i, v in enumerate(intake.prior_variants) if v.test_id not in tests]
    if dangling:
        return _hold_schema(
            dangling, case_id=case.case_id, f1_case_ref=case.f1_case_ref, spec_hash=case.spec_hash(), intake_hash=_hash(intake), supplied=supplied
        )

    items: list[TriageItem] = []

    def add(rule: str, status: ItemStatus, subject: Optional[str] = None, code: Optional[str] = None, severity: Optional[Severity] = None) -> None:
        rule_code, rule_severity, consumers, _, _ = RULES[rule]
        items.append(TriageItem(rule=rule, code=code or rule_code, status=status, severity=severity or rule_severity, subject=subject, consumers=consumers))

    year = intake.intake_year
    n_present, n_absent = len(case.present_phenotypes), len(case.absent_phenotypes)
    add("R01", "PRESENT" if intake.f1_gate == "OPEN" and case.f1_case_ref is not None else "MISSING")
    add("R02", "MISSING" if (n_present == 0 and not case.variants) else "PRESENT")
    add("R03", "MISSING" if (n_present == 0 and case.variants) else "PRESENT")
    add("R04", "MISSING" if 0 < n_present < config.min_present_terms else "PRESENT")
    add("R05", "MISSING" if case.onset_hpo is None else "PRESENT")
    review_year = intake.phenotyping.last_review_year
    review_age = None if review_year is None else year - review_year
    if review_year is None:
        add("R06", "MISSING", code="PHENOTYPE_REVIEW_YEAR_UNKNOWN")
    elif review_age is not None and review_age >= config.review_stale_after_years:
        add("R06", "MISSING", code="PHENOTYPE_REVIEW_OLD")
    else:
        add("R06", "PRESENT")
    add("R07", "MISSING" if case.prior_tests_status == "UNKNOWN" else "PRESENT")
    ledger: list[LedgerRow] = []
    for t in case.prior_tests:
        add("R08", "MISSING" if t.report_year is None else "PRESENT", t.test_id)
        add("R09", ("MISSING" if t.genome_build == "UNKNOWN" else "PRESENT") if t.method in NEEDS_BUILD_METHODS else "NOT_APPLICABLE", t.test_id)
        if t.method in SEQ_METHODS and t.result in ("NEGATIVE", "VUS_ONLY", "PARTIAL_FINDING"):
            add("R10", "MISSING" if t.coverage in ("NONE", "UNKNOWN") else "PRESENT", t.test_id)
        else:
            add("R10", "NOT_APPLICABLE", t.test_id)
        has_raw = bool(RAW_DATA_KINDS & set(t.data_available))
        add("R11", ("PRESENT" if has_raw else "MISSING") if t.method in EXOME_GENOME_METHODS else "NOT_APPLICABLE", t.test_id)
        add("R20", "PRESENT" if (has_raw or "REPORT_ON_FILE" in t.data_available) else "ATTESTED_UNVERIFIED", t.test_id)
        ledger.append(_ledger_row(t, year, review_year))
    if intake.prior_variants_status == "UNKNOWN":
        add("R12", "MISSING")
    else:
        listed = {v.test_id for v in intake.prior_variants}
        gaps = [t.test_id for t in case.prior_tests if t.result in ("VUS_ONLY", "PARTIAL_FINDING") and t.test_id not in listed]
        if gaps:
            for test_id in gaps:
                add("R12", "MISSING", test_id)
        else:
            add("R12", "PRESENT")
    prior_rows: list[PriorVariantRow] = []
    for v in intake.prior_variants:
        if v.hgvs_g and v.assembly == "UNKNOWN":
            add("R13", "MISSING", v.variant_id, code="PRIOR_VARIANT_ASSEMBLY_UNKNOWN", severity="LIMITING")
        elif v.origin == "UNKNOWN" or v.zygosity == "UNKNOWN":
            add("R13", "MISSING", v.variant_id)
        else:
            add("R13", "PRESENT", v.variant_id)
        prior_rows.append(_prior_variant_row(v, intake, tests, config))
    fam, samples = intake.family, intake.samples
    add("R14", "MISSING" if fam.parents_available == "UNKNOWN" else "PRESENT")
    add("R15", "MISSING" if "UNKNOWN" in (fam.affected_relatives, fam.parental_consanguinity) else "PRESENT")
    if fam.affected_relatives in ("ONE", "TWO_OR_MORE") or fam.parents_available in ("BOTH", "MOTHER_ONLY", "FATHER_ONLY"):
        add("R16", "PRESENT" if fam.pedigree == "STRUCTURED_AVAILABLE" else "MISSING")
    else:
        add("R16", "NOT_APPLICABLE")
    add("R17", "MISSING" if "UNKNOWN" in samples.model_dump().values() else "PRESENT")
    add("R18", "MISSING" if intake.ancestry_status == "NOT_DECLARED" else "PRESENT")
    add("R19", ("MISSING" if case.assembly is None else "PRESENT") if case.variants else "NOT_APPLICABLE")

    missing = [i for i in items if i.status == "MISSING"]
    blocking = [i for i in missing if i.severity == "BLOCKING"]
    verdict: Verdict = "HOLD" if blocking else "READY_WITH_LIMITS" if any(i.severity == "LIMITING" for i in missing) else "READY"
    abstention = None
    if blocking:
        code = "HOLD_F1_GATE" if blocking[0].rule == "R01" else "HOLD_NOTHING_TO_ANALYSE"
        abstention = TriageAbstention(code=code, message=MESSAGES[code])
    requests = _requests(items)
    seq_tests = [t for t in case.prior_tests if t.method in SEQ_METHODS]
    feeds = Feeds(
        s01={"may_run": n_present > 0, "n_present": n_present, "n_absent": n_absent, "onset_known": case.onset_hpo is not None,
             "phenotype_source": intake.phenotyping.source, "review_age_years": review_age},
        s02={"coverage_ingest_test_ids": [t.test_id for t in seq_tests if t.coverage not in ("NONE", "UNKNOWN")],
             "coverage_unknown_test_ids": [t.test_id for t in seq_tests if t.coverage in ("NONE", "UNKNOWN")],
             "pedigree_declared": fam.pedigree in ("DRAWN_ONLY", "STRUCTURED_AVAILABLE")},
        s03={"parents_available": fam.parents_available, "affected_relatives": fam.affected_relatives, "parental_consanguinity": fam.parental_consanguinity,
             "pedigree": fam.pedigree, "ancestry_status": intake.ancestry_status, "prior_negative_test_ids": [r.test_id for r in ledger if r.strong_negative]},
        s04={"prior_reports": [{"variant_id": v.variant_id, "gene": v.gene, "hgvs_g": v.hgvs_g, "hgvs_c": v.hgvs_c, "reported_class": v.reported_class,
                                "report_year": tests[v.test_id].report_year} for v in intake.prior_variants]},
        s05={"tests_done": [{"test_id": r.test_id, "method": r.method, "analysis_scope": r.analysis_scope, "result": r.result, "elapsed_class": r.elapsed_class}
                            for r in ledger],
             "samples": samples.model_dump(), "open_request_codes": [r.item_code for r in requests]},
        s08={"baseline": [{"test_id": r.test_id, "report_year": r.report_year, "rerun": [x.model_dump() for x in r.rerun]} for r in ledger],
             "prior_variant_ids_high": [p.variant_id for p in prior_rows if p.priority == "HIGH"], "phenotype_review_year": review_year},
    )
    return TriageResult(
        case_id=case.case_id, f1_case_ref=case.f1_case_ref, spec_hash=case.spec_hash(), intake_hash=_hash(intake), intake_supplied=supplied, verdict=verdict,
        abstention=abstention, checklist=items, ledger=ledger, prior_variants=prior_rows, requests=requests, feeds=feeds,
    )


def _requests(items: list[TriageItem]) -> list[TriageRequest]:
    seen: set[str] = set()
    unique: list[TriageRequest] = []
    for item in items:
        if item.status not in ("MISSING", "ATTESTED_UNVERIFIED"):
            continue
        ask, effect = RULES[item.rule][3], RULES[item.rule][4]
        item_code = ask + (f":{item.subject}" if item.subject else "")
        if item_code in seen:
            continue
        seen.add(item_code)
        unique.append(TriageRequest(item_code=item_code, rule=item.rule, priority=_PRIORITY[item.severity], effect=effect))
    return sorted(unique, key=lambda r: (_PRIORITY_RANK[r.priority], r.item_code))


def _hold_schema(
    paths: list[str], *, case_id: Optional[str], f1_case_ref: Optional[str], spec_hash: Optional[str], intake_hash: Optional[str], supplied: bool
) -> TriageResult:
    empty: dict[str, Any] = {}
    return TriageResult(
        case_id=case_id, f1_case_ref=f1_case_ref, spec_hash=spec_hash, intake_hash=intake_hash, intake_supplied=supplied, verdict="HOLD",
        abstention=TriageAbstention(code="HOLD_SCHEMA", message=MESSAGES["HOLD_SCHEMA"], fields=sorted(paths)[:20]),
        checklist=[], ledger=[], prior_variants=[], requests=[], feeds=Feeds(s01=empty, s02=empty, s03=empty, s04=empty, s05=empty, s08=empty),
    )


def triage_raw(raw_case: Mapping[str, Any], raw_intake: Optional[Mapping[str, Any]] = None, *, config: TriageConfig = DEFAULT_CONFIG) -> TriageResult:
    """Validate raw dictionaries, then triage. A schema failure returns HOLD with HOLD_SCHEMA listing field paths only, never values."""
    paths: list[str] = []
    case = intake = None
    try:
        case = CaseSpec.model_validate(raw_case)
    except ValidationError as exc:
        paths += [f"case_spec.{p}" for p in safe_error_paths(exc)]
    if raw_intake is not None:
        try:
            intake = CaseIntake.model_validate(raw_intake)
        except ValidationError as exc:
            paths += [f"intake.{p}" for p in safe_error_paths(exc)]
    if paths or case is None:
        return _hold_schema(paths, case_id=None, f1_case_ref=None, spec_hash=None, intake_hash=None, supplied=raw_intake is not None)
    return completeness_triage(case, intake, config=config)


__all__ = [
    "CaseIntake", "DEFAULT_CONFIG", "FamilySummary", "Feeds", "INTAKE_RULES", "LedgerRow", "MESSAGES", "PhenotypingInfo", "PriorVariant", "PriorVariantRow",
    "RULES", "RULESET_VERSION", "RerunReason", "SampleAvailability", "TriageAbstention", "TriageConfig", "TriageItem", "TriageRequest", "TriageResult",
    "completeness_triage", "triage_raw",
]
