"""The pinned case corpus of 5c: one record per published case, the floor table, and the index builder (SX3-03).

Spec section 4.1: the index keeps per case the store case id, the publication id, the present terms, the gene symbols and the reported disease id
and label. Age, sex, excluded features and free text are dropped. The index hash and the floor table form the corpus pin (spec section 4.1 and the
SF5 fields), so a changed floor changes the pin.

Not built: reading the Phenopacket Store release. That needs a download, the case-data terms (LICENCE, SX3-09) and the file layout, none of which
was read; `build_index` takes plain rows. Folding terms "as S01 does" is also not built: terms are de-duplicated, kept in the ontology and sorted.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from pydantic import field_validator, model_validator

from .common import Pin, StrictModel, check_date, is_token, object_hash
from .errors import RuleViolation
from .ontology import IcTable
from .vocab import STRATA

PUB_ID_TYPES = ("PMID", "SYNTHETIC_PUB")  # spec section 2: `source:{id_type:"PMID", id}`; the synthetic examples use SYNTHETIC_PUB
KEPT_FIELDS = ("case_id", "pub", "terms", "genes", "disease")


class CaseDisease(StrictModel):
    """The disease a publication reports for a case: a registry id and the source's own label."""

    id: str
    label: str

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        if not is_token(value):
            raise RuleViolation("CP-01", "a disease id holds letters, digits and _ . : + / - only", "disease.id")
        return value


class CaseRecord(StrictModel):
    """One published case of the index. Nothing about the person beyond folded terms, genes and the reported disease is kept."""

    case_id: str
    pub: str
    terms: list[str]
    genes: list[str]
    disease: CaseDisease

    @field_validator("case_id", "pub")
    @classmethod
    def _ids(cls, value: str) -> str:
        if not is_token(value):
            raise RuleViolation("CP-01", "a case or publication id holds letters, digits and _ . : + / - only", "id")
        return value

    @field_validator("genes")
    @classmethod
    def _genes(cls, value: list[str]) -> list[str]:
        if not all(is_token(item) for item in value):
            raise RuleViolation("CP-02", "a gene symbol holds letters, digits and _ . : + / - only", "genes")
        return value

    @model_validator(mode="after")
    def _terms(self) -> "CaseRecord":
        if not self.terms or len(set(self.terms)) != len(self.terms):
            raise RuleViolation("CP-03", "a case has at least one term and no term twice", "terms")
        return self


class CorpusIndex(StrictModel):
    """A pinned corpus release: its identity, the floor by size stratum and the cases."""

    resource_id: str
    release_id: str
    released_at: str
    date_quality: str
    pub_id_type: str = "PMID"
    floor: dict[str, float]
    cases: list[CaseRecord]

    @field_validator("released_at")
    @classmethod
    def _date(cls, value: str) -> str:
        return check_date(value, "released_at")

    @model_validator(mode="after")
    def _shape(self) -> "CorpusIndex":
        if self.pub_id_type not in PUB_ID_TYPES:
            raise RuleViolation("CP-04", "pub_id_type is PMID or SYNTHETIC_PUB", "pub_id_type")
        if set(self.floor) != set(STRATA) or any(value < 0 or value != value for value in self.floor.values()):
            raise RuleViolation("CP-05", "the floor table has one non-negative value for each of the four strata", "floor")
        ids = [case.case_id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise RuleViolation("CP-06", "a case id appears once", "cases")
        if self.pub_id_type == "PMID" and not all(case.pub.isdigit() for case in self.cases):
            raise RuleViolation("CP-07", "a PMID is made of digits", "pub")
        return self

    def pin(self) -> Pin:
        """The corpus pin: release identity plus the hash of the release id, publication id type, cases and floor table."""
        digest = object_hash(
            {
                "release_id": self.release_id,
                "pub_id_type": self.pub_id_type,
                "cases": [case.model_dump(mode="json") for case in self.cases],
                "floor": self.floor,
            }
        )
        return Pin(resource_id=self.resource_id, release_id=self.release_id, released_at=self.released_at, date_quality=self.date_quality, sha256=digest)

    def masked_count(self, publications: Iterable[str]) -> int:
        """Number of cases that belong to any of `publications`."""
        masked = set(publications)
        return sum(1 for case in self.cases if case.pub in masked)


@dataclass(frozen=True)
class BuildReport:
    """What the index builder kept and dropped, as counts only."""

    index: CorpusIndex
    n_rows: int
    n_cases: int
    n_without_usable_term: int
    n_terms_dropped: int
    dropped_field_counts: dict[str, int]


def build_index(
    rows: Iterable[Mapping[str, Any]],
    *,
    ontology: IcTable,
    resource_id: str,
    release_id: str,
    released_at: str,
    date_quality: str,
    floor: Mapping[str, float],
    pub_id_type: str = "PMID",
) -> BuildReport:
    """Build a corpus index from plain rows (SX3-03).

    Only `case_id`, `pub`, `terms`, `genes` and `disease` are kept; any other field (age, sex, excluded terms, free text) is dropped and counted by
    name. Terms are de-duplicated, kept only when the ontology knows them, and sorted; a row left with no term is left out. Cases are sorted by id,
    so the same rows give the same index and the same pin whatever their order.
    """
    cases: list[CaseRecord] = []
    dropped_fields: dict[str, int] = {}
    n_rows = n_without = n_terms_dropped = 0
    for row in rows:
        n_rows += 1
        for key in row:
            if key not in KEPT_FIELDS:
                dropped_fields[key] = dropped_fields.get(key, 0) + 1
        raw_terms = list(row.get("terms", []))
        usable = sorted({term for term in raw_terms if term in ontology})
        n_terms_dropped += len(raw_terms) - len([term for term in raw_terms if term in ontology])
        if not usable:
            n_without += 1
            continue
        cases.append(
            CaseRecord(
                case_id=row["case_id"],
                pub=row["pub"],
                terms=usable,
                genes=sorted(set(row.get("genes", []))),
                disease=CaseDisease.model_validate(row["disease"]),
            )
        )
    cases.sort(key=lambda case: case.case_id)
    index = CorpusIndex(
        resource_id=resource_id,
        release_id=release_id,
        released_at=released_at,
        date_quality=date_quality,
        pub_id_type=pub_id_type,
        floor=dict(floor),
        cases=cases,
    )
    return BuildReport(index, n_rows, len(cases), n_without, n_terms_dropped, dict(sorted(dropped_fields.items())))
