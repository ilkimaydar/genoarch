"""CaseSpec v2: the pseudonymous description of one case (phenotype terms, variants, family stubs, prior-testing ledger).

Sources: `SF4_examples/casespec_v2.py` (draft outline, owner decision D-SF4-1), `S19 - Case intake and completeness triage.md` and
`S19_examples/s19_contract.py` (prior-testing ledger vocabulary, `f1_case_ref`), `SF3` (date policy D-SF3-4: years only, no finer date
about a person), `A10` section 2 (`knowledge_asof`). The model holds codes, enumerations, HPO ids and years only; there is no free-text field.

Cross-field rules are checked in Python and have ids (CS-01 to CS-12, see CASE_SPEC_RULES); the exported JSON Schema is shape-level and
lists the rule ids and wording in `x-genoarch-rules`.

`spec_hash()` covers the question view: everything except the four administrative fields (`case_id`, `created_year`, `f1_case_ref`,
`knowledge_asof`), so the same question asked for another knowledge date has the same hash (A10's join key). This is an owner/integration decision.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal, Optional

from pydantic import ConfigDict, Field, StrictInt, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError

from ._types import HpoId, IsoDate, StrictModel, Token, sorted_unique_list, unique_list
from .canonical import hmac_sha256_hex, sha256_hex

CASE_SPEC_SCHEMA_VERSION = "2.0"
ADMINISTRATIVE_FIELDS = ("case_id", "created_year", "f1_case_ref", "knowledge_asof")
MAX_PRESENT_TERMS = 60  # SF4 casespec_v2.py cap, "my pick" there; UNVERIFIED as an owner decision
MAX_EXCLUDED_TERMS = 120  # same source and status

CASE_SPEC_RULES: dict[str, str] = {
    "CS-01": "a term cannot be both present and excluded",
    "CS-02": "a pedigree must contain the proband P",
    "CS-03": "a parent named in the pedigree must be a pedigree member",
    "CS-04": "every variant needs a call for the proband P",
    "CS-05": "a variant call may only name a member of the pedigree (when a pedigree is given)",
    "CS-06": "variant keys must be distinct",
    "CS-07": "prior_tests_status LISTED requires, and only allows, a non-empty prior_tests list",
    "CS-08": "prior test ids must be distinct",
    "CS-09": f"at most {MAX_PRESENT_TERMS} present and {MAX_EXCLUDED_TERMS} excluded phenotype terms",
    "CS-10": "pedigree member ids must be distinct",
    "CS-11": "case_id and f1_case_ref must not look like an email address, phone number, government or record number",
    "CS-12": "no field name may look like an identifier (name, email, phone, address, date of birth, national or record number)",
}
# SF4's draft CaseSpec v2 also rejects variants without an assembly. That is deliberately not a validation rule here: S19 rule R19 reports it
# as a LIMITING request instead (a coded ask, not a schema rejection). Owner decision; see the README.

# ---- identifier screen ------------------------------------------------------------------------------------------------------
# A format filter, not a PII detector: it refuses shapes that are never a pseudonymous id, and field names that ask for a person's data.
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+")
_SSN = re.compile(r"(?<![0-9])[0-9]{3}-[0-9]{2}-[0-9]{4}(?![0-9])")
_LABELLED_GOV = re.compile(r"(?i)(?:^|[^a-z])(?:nhs|ssn|nin|passport)[ _:#-]*[0-9a-z]{5,}")
_LABELLED_MRN = re.compile(r"(?i)(?:^|[^a-z])mrn[ _:#-]*[0-9a-z]{4,}")
_PHONE = re.compile(r"^\+?[0-9][0-9 ().-]{5,20}[0-9]$")
_LONG_DIGITS = re.compile(r"[0-9]{9,}")
IDENTIFIER_KEY_STEMS = (
    "name", "email", "phone", "mobile", "address", "street", "postcode", "zipcode", "dob", "birth", "ssn", "mrn", "nhs", "passport",
    "nationalid", "patientid", "contact",
)


def identifier_shape(text: str, *, digit_runs: bool = True, phone: bool = True) -> Optional[str]:
    """The kind of personal identifier a string looks like (`email`, `government_id`, `record_number`, `phone`), or None. Never returns the text.

    `digit_runs=False` skips the "nine or more digits in a row" test and `phone=False` the whole-string phone test. Free text and version
    labels need both off: a long decimal or a date such as 2024-02-27 is not an identifier.
    """
    if _EMAIL.search(text):
        return "email"
    if _SSN.search(text) or _LABELLED_GOV.search(text):
        return "government_id"
    if _LABELLED_MRN.search(text):
        return "record_number"
    if phone and _PHONE.match(text) and 7 <= sum(c.isdigit() for c in text) <= 15:
        return "phone"
    if digit_runs and _LONG_DIGITS.search(text):
        return "government_id"
    return None


def find_identifier_keys(data: Any) -> list[str]:
    """Stems of identifier-like field names found anywhere in a nested dict/list (`email`, `name`, ...); `email` for an email-shaped key."""
    found: set[str] = set()
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(key, str):
                squeezed = re.sub(r"[^a-z0-9]", "", key.lower())
                found.update(stem for stem in IDENTIFIER_KEY_STEMS if stem in squeezed)
                if (kind := identifier_shape(key)) is not None:
                    found.add(kind)
            found.update(find_identifier_keys(value))
    elif isinstance(data, list):
        for item in data:
            found.update(find_identifier_keys(item))
    return sorted(found)


# ---- coded types ------------------------------------------------------------------------------------------------------------
CaseId = Annotated[str, StringConstraints(pattern=r"^case_[0-9a-z]{8,26}$")]  # the SF1 CGR case id form
CaseRef = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,64}$")]  # S19: opaque F1 reference
Year = Annotated[StrictInt, Field(ge=1990, le=2100)]  # S19 report years
CreatedYear = Annotated[StrictInt, Field(ge=2000, le=2100)]  # S19 intake_year bounds
# SF4 variant key: chrom-pos-ref-alt, no chr prefix, contigs 1-22 X Y MT, ACGT alleles up to 50 bp (SF4 says "my pick").
VariantKey = Annotated[str, StringConstraints(pattern=r"^(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)-[1-9][0-9]{0,9}-[ACGT]{1,50}-[ACGT]{1,50}$")]
# SF4 allows any token of 1 to 6 upper-case characters and says the importer assigns P, F, M, S1, S2 ...; only that scheme is accepted here,
# because a free token could carry a short surname. Widening it is an owner decision.
MemberId = Annotated[str, StringConstraints(pattern=r"^(?:P|F|M|S[1-9][0-9]?)$")]
Call = Literal["ref", "het", "hom", "hemi", "nocall"]
Inheritance = Literal["AD", "AR", "XLD", "XLR", "MT", "unknown"]
Sex = Literal["F", "M", "unknown"]

# S19 prior-testing ledger vocabulary (s19_contract.py), verbatim.
TestId = Annotated[str, StringConstraints(pattern=r"^T[0-9]{2}$")]
Method = Literal[
    "KARYOTYPE", "FISH", "CMA", "MLPA_OR_TARGETED_CNV", "SANGER_SINGLE_GENE", "TARGETED_PANEL", "EXOME", "GENOME_SHORT_READ", "GENOME_LONG_READ",
    "RNA_SEQ", "MITOCHONDRIAL", "REPEAT_EXPANSION", "METHYLATION", "BIOCHEMICAL", "OTHER", "UNKNOWN",
]
SEQ_METHODS = frozenset({"TARGETED_PANEL", "EXOME", "GENOME_SHORT_READ", "GENOME_LONG_READ"})
EXOME_GENOME_METHODS = frozenset({"EXOME", "GENOME_SHORT_READ", "GENOME_LONG_READ"})
NEEDS_BUILD_METHODS = SEQ_METHODS | {"CMA", "RNA_SEQ"}
# analysis_scope is what was interpreted, not what was sequenced: EXOME + GENE_PANEL means an exome read through a virtual panel.
AnalysisScope = Literal["EXOME_OR_GENOME_WIDE", "GENE_PANEL", "SINGLE_GENE", "TARGETED_VARIANT", "NOT_APPLICABLE", "UNKNOWN"]
GeneCount = Literal["LT_10", "10_TO_99", "100_TO_999", "GE_1000", "NOT_APPLICABLE", "UNKNOWN"]
Setting = Literal["CLINICAL", "RESEARCH", "DIRECT_TO_CONSUMER", "UNKNOWN"]
Result = Literal["NEGATIVE", "VUS_ONLY", "PARTIAL_FINDING", "INCONCLUSIVE_QC", "UNKNOWN"]
Build = Literal["GRCh37", "GRCh38", "T2T_CHM13", "NOT_APPLICABLE", "UNKNOWN"]
Design = Literal["PROBAND_ONLY", "TRIO", "OTHER_FAMILY", "UNKNOWN"]
Reanalysis = Literal["NONE_SINCE_REPORT", "LAB_REANALYSIS", "RESEARCH_REANALYSIS", "UNKNOWN"]
DataKind = Literal["REPORT_ON_FILE", "VCF", "GVCF", "CRAM_OR_BAM", "FASTQ", "TARGET_BED", "COVERAGE_TABLE"]
RAW_DATA_KINDS = frozenset({"VCF", "GVCF", "CRAM_OR_BAM", "FASTQ"})
Coverage = Literal["PER_GENE_TABLE", "REGION_FILE", "REPORT_STATEMENT", "NONE", "UNKNOWN"]
PriorTestsStatus = Literal["LISTED", "NONE_DONE", "UNKNOWN"]


class PhenotypeTerm(StrictModel):
    """One HPO term, present or excluded (Phenopacket `excluded: true`; A10 and SF4 call excluded terms absent)."""

    hpo_id: HpoId
    status: Literal["present", "excluded"]


class Member(StrictModel):
    """A pseudonymous pedigree member (SF4 `Member`)."""

    id: MemberId
    father: Optional[MemberId] = None
    mother: Optional[MemberId] = None
    sex: Sex = "unknown"
    affected: Literal["affected", "unaffected", "unknown"] = "unknown"


class VariantEntry(StrictModel):
    """A keyed variant with a genotype call per member (SF4 `VariantEntry`)."""

    key: VariantKey
    calls: dict[MemberId, Call] = Field(default_factory=lambda: {"P": "nocall"})


class PriorTest(StrictModel):
    """One row of the prior-testing ledger (S19 `PriorTest`)."""

    test_id: TestId
    method: Method
    analysis_scope: AnalysisScope
    gene_count: GeneCount
    setting: Setting
    report_year: Optional[Year]
    result: Result
    genome_build: Build
    design: Design
    reanalysis: Reanalysis
    data_available: unique_list(DataKind, 7, sort=True)  # type: ignore[valid-type]
    coverage: Coverage


def _rule(rule_id: str) -> PydanticCustomError:
    return PydanticCustomError(rule_id, CASE_SPEC_RULES[rule_id])


class CaseSpec(StrictModel):
    """Immutable CaseSpec v2. Lists that describe sets are sorted and de-duplicated at construction so the same case always has the same hash."""

    model_config = ConfigDict(json_schema_extra={"x-genoarch-rules": CASE_SPEC_RULES})

    schema_version: Literal["2.0"] = "2.0"
    case_id: CaseId
    created_year: CreatedYear
    knowledge_asof: Optional[IsoDate] = None
    f1_case_ref: Optional[CaseRef] = None
    phenotype_terms: list[PhenotypeTerm] = Field(default_factory=list, max_length=MAX_PRESENT_TERMS + MAX_EXCLUDED_TERMS)
    onset_hpo: Optional[HpoId] = None
    modifier_hpo: sorted_unique_list(HpoId) = Field(default_factory=list)  # type: ignore[valid-type]
    sex: Sex = "unknown"
    assembly: Optional[Literal["GRCh38", "GRCh37"]] = None
    inheritance_models: sorted_unique_list(Inheritance) = Field(default_factory=lambda: ["unknown"])  # type: ignore[valid-type]
    variants: list[VariantEntry] = Field(default_factory=list, max_length=25)
    pedigree: list[Member] = Field(default_factory=list, max_length=12)
    prior_tests_status: PriorTestsStatus = "UNKNOWN"
    prior_tests: list[PriorTest] = Field(default_factory=list, max_length=30)
    requested_stages: sorted_unique_list(Token, min_length=1)  # type: ignore[valid-type]
    engine_mode: Literal["blended", "asymmetric", "symmetric"] = "blended"
    universe: sorted_unique_list(Literal["OMIM", "ORPHA", "DECIPHER"]) = Field(default_factory=lambda: ["DECIPHER", "OMIM", "ORPHA"])  # type: ignore[valid-type]

    @model_validator(mode="before")
    @classmethod
    def _screen_field_names(cls, data: Any) -> Any:
        stems = find_identifier_keys(data)
        if stems:
            raise PydanticCustomError("CS-12", "{rule} (matched: {stems})", {"rule": CASE_SPEC_RULES["CS-12"], "stems": ", ".join(stems)})
        return data

    @field_validator("case_id", "f1_case_ref")
    @classmethod
    def _screen_identifier_shape(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and identifier_shape(value) is not None:
            raise _rule("CS-11")
        return value

    @field_validator("knowledge_asof")
    @classmethod
    def _real_date(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            datetime.strptime(value, "%Y-%m-%d")
        return value

    @field_validator("phenotype_terms")
    @classmethod
    def _sorted_distinct_terms(cls, terms: list[PhenotypeTerm]) -> list[PhenotypeTerm]:
        return sorted({(t.hpo_id, t.status): t for t in terms}.values(), key=lambda t: (t.hpo_id, t.status))

    @field_validator("variants")
    @classmethod
    def _sorted_variants(cls, variants: list[VariantEntry]) -> list[VariantEntry]:
        keys = [v.key for v in variants]
        if len(keys) != len(set(keys)):
            raise _rule("CS-06")
        return sorted(variants, key=lambda v: v.key)

    @field_validator("pedigree")
    @classmethod
    def _sorted_pedigree(cls, members: list[Member]) -> list[Member]:
        ids = [m.id for m in members]
        if len(ids) != len(set(ids)):
            raise _rule("CS-10")
        return sorted(members, key=lambda m: m.id)

    @field_validator("prior_tests")
    @classmethod
    def _sorted_prior_tests(cls, tests: list[PriorTest]) -> list[PriorTest]:
        ids = [t.test_id for t in tests]
        if len(ids) != len(set(ids)):
            raise _rule("CS-08")
        return sorted(tests, key=lambda t: t.test_id)

    @model_validator(mode="after")
    def _cross_checks(self) -> "CaseSpec":
        present = {t.hpo_id for t in self.phenotype_terms if t.status == "present"}
        excluded = {t.hpo_id for t in self.phenotype_terms if t.status == "excluded"}
        if present & excluded:
            raise _rule("CS-01")
        if len(present) > MAX_PRESENT_TERMS or len(excluded) > MAX_EXCLUDED_TERMS:
            raise _rule("CS-09")
        ids = {m.id for m in self.pedigree}
        if self.pedigree and "P" not in ids:
            raise _rule("CS-02")
        if any(parent is not None and parent not in ids for m in self.pedigree for parent in (m.father, m.mother)):
            raise _rule("CS-03")
        if any("P" not in v.calls for v in self.variants):
            raise _rule("CS-04")
        if self.pedigree and any(not set(v.calls) <= ids for v in self.variants):
            raise _rule("CS-05")
        if (self.prior_tests_status == "LISTED") != bool(self.prior_tests):
            raise _rule("CS-07")
        return self

    @property
    def present_phenotypes(self) -> list[str]:
        """Sorted present HPO ids (A10 and SF4 `present_phenotypes`)."""
        return [t.hpo_id for t in self.phenotype_terms if t.status == "present"]

    @property
    def absent_phenotypes(self) -> list[str]:
        """Sorted excluded HPO ids (A10 and SF4 `absent_phenotypes`)."""
        return [t.hpo_id for t in self.phenotype_terms if t.status == "excluded"]

    def question_view(self) -> dict:
        """The JSON-like content that `spec_hash` covers: the full spec without the administrative fields."""
        view = self.model_dump(mode="json", by_alias=True)
        for name in ADMINISTRATIVE_FIELDS:
            view.pop(name)
        return view

    def spec_hash(self) -> str:
        """`sha256:` plus the hex SHA-256 of the question view (the A10, SF4 and S19 form)."""
        return "sha256:" + sha256_hex(self.question_view())

    def spec_hmac(self, key: bytes) -> str:
        """`hmac-sha256:` plus the keyed digest of the question view (SF3 D-SF3-6: keyed per account). The key is not stored."""
        return "hmac-sha256:" + hmac_sha256_hex(self.question_view(), key)
