"""F1b: the governance record of kind question, `cgr/1.1` (SX1 section 2; task SX1-02; invariants INV-Q1 to INV-Q5).

`cgr/1.1` is `cgr/1.0` with a `question_id` where the case id was, data class C0, egress ceiling E1, every `contains` flag false, sharing level 0 and one
attestation of scope `no_patient_data` made in an interactive human session. The shipped `genoarch_schema.GovernanceRecord` accepts only `cgr/1.0` and
requires a `case_id` (the conflict is listed in SX1 "Conflicts"), so this record is a local model: an integration shim until the schema package freezes
`cgr/1.1` (owner decision SX1-D3). It reuses the schema package's `Contains`, `PlatformUses` and `Retention` models, so the flag names stay the shipped
ones.

The invariant ids INV-Q1 to INV-Q5 have no wording in the specification text; the checks below follow the reference file `sx1_ref.py` (`check_question_cgr`).
The legal basis `public_data_no_review` and the retention class R1 with 30 days are that file's picks and are UNVERIFIED.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple

from genoarch_schema.governance import Contains, PlatformUses, Retention
from pydantic import BaseModel, ConfigDict, model_validator

from .question import QuestionSpec

SCHEMA_VERSION = "cgr/1.1"
CONTAINS_FLAGS = ("genotype_data", "phenotype_terms", "free_text", "dates", "images", "family_members", "includes_minors")
INVARIANTS = {
    "INV-Q1": "kind question, a question id and no case id",
    "INV-Q2": "data class C0 and egress ceiling at most E1",
    "INV-Q3": "every contains flag is false",
    "INV-Q4": "sharing level 0, no reanalysis watch, no method development, no ancestry stratification",
    "INV-Q5": "the first attestation has scope no_patient_data and was made in an interactive human session",
}


class QuestionAttestation(BaseModel):
    """The per-run human attestation `no_patient_data` (SX1-D3 default a: one click per run, human session). It carries no person id."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    scope: Literal["no_patient_data"] = "no_patient_data"
    wording_version: int = 1
    session_kind: Literal["interactive_human"] = "interactive_human"


class QuestionLegalBasis(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    basis: Literal["public_data_no_review"] = "public_data_no_review"


class QuestionRecord(BaseModel):
    """One record per question (`cgr/1.1`, kind question). Construction fails when an INV-Q rule is broken."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True, hide_input_in_errors=True)

    schema_version: Literal["cgr/1.1"] = SCHEMA_VERSION
    kind: Literal["question"] = "question"
    governance_id: str
    question_id: str
    record_version: int = 1
    status: Literal["active"] = "active"
    data_class: Literal["C0"] = "C0"
    egress_ceiling: Literal["E1"] = "E1"
    contains: Contains
    legal_basis: QuestionLegalBasis
    platform_uses: PlatformUses
    retention: Retention
    attestations: Tuple[QuestionAttestation, ...]

    @model_validator(mode="after")
    def _invariants(self) -> "QuestionRecord":
        broken = check_question_invariants(self.model_dump(mode="json", by_alias=True))
        if broken:
            raise ValueError("question record invariants broken: " + ",".join(broken))
        return self


def check_question_invariants(record: Mapping[str, Any]) -> List[str]:
    """The ids of INV-Q1 to INV-Q5 that a record (as plain data) breaks, in order. Reads data, so a record edited by hand or loaded from storage is
    checked as it is."""
    bad: List[str] = []
    if record.get("kind") != "question" or "case_id" in record or not record.get("question_id"):
        bad.append("INV-Q1")
    if record.get("data_class") != "C0" or record.get("egress_ceiling") not in ("E0", "E1"):
        bad.append("INV-Q2")
    contains = record.get("contains") or {}
    if not all(contains.get(flag) is False for flag in CONTAINS_FLAGS):
        bad.append("INV-Q3")
    uses = record.get("platform_uses") or {}
    if uses.get("sharing_level") != 0 or uses.get("reanalysis_watch") or uses.get("method_development") or uses.get("ancestry_stratification"):
        bad.append("INV-Q4")
    attestations = record.get("attestations") or []
    first = attestations[0] if attestations and isinstance(attestations[0], Mapping) else {}
    if first.get("scope") != "no_patient_data" or first.get("session_kind") != "interactive_human":
        bad.append("INV-Q5")
    return bad


def question_record(question: QuestionSpec, *, drug_development_research: bool = False) -> QuestionRecord:
    """Build the record for an accepted question. The only use flag that can be true besides research is `drug_development_research`, and it defaults to off:
    step 11 needs it (SX1 section 4)."""
    uses = {
        "research": True,
        "ancestry_stratification": False,
        "drug_development_research": bool(drug_development_research),
        "method_development": False,
        "operator_protocol_ref": None,
        "reanalysis_watch": False,
        "sharing_level": 0,
    }
    return QuestionRecord(
        governance_id="gov_" + question.question_id[2:],
        question_id=question.question_id,
        contains=Contains(**{flag: False for flag in CONTAINS_FLAGS}),
        legal_basis=QuestionLegalBasis(),
        platform_uses=PlatformUses(**uses),
        retention=Retention.model_validate({"class": "R1", "purge_after_days": 30, "determination_ref": None}),
        attestations=(QuestionAttestation(),),
    )


def record_summary(record: QuestionRecord) -> Dict[str, Optional[str]]:
    """The three facts a question dossier states about its record: kind, data class and egress ceiling."""
    return {"kind": record.kind, "data_class": record.data_class, "egress_ceiling": record.egress_ceiling}
