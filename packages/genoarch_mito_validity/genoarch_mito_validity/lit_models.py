"""Contract models of sub-step 4d (SB3 section 2: S4dInput and S4dOutput) and the source interface (backlog SB3-11).

A literature source is injected: this package makes no search call. Fixtures are SYNTHETIC records shaped like Europe PMC and Crossref metadata (first index
date, first publication date, publication types, open-access flag, `updated-by` notices). Record ids are `PMID:<n>` for real ones;
synthetic fixtures use `SYN:<n>`.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Literal, Optional, Protocol, Tuple

from pydantic import field_validator, model_validator

from .common import Abstention, Strict, check_date_field, parse_date
from .lit_match import MAX_TEXT

_ID = re.compile(r"^(PMID|PPR|SYN):[A-Za-z0-9]{1,20}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_HPO = re.compile(r"^HP:[0-9]{7}$")
DESIGNS = ("case_report", "cohort", "functional", "review", "other")
BASES = ("fulltext_results", "abstract", "gene_only")
LEVELS = ("E0", "E1", "E2", "E3")
E3_KEYS = ("hpo", "free_text", "sex", "age")


class VariantRef(Strict):
    """A variant named by HGVS text or by an id (rsID, ClinVar id); exactly one of the two."""

    hgvs: Optional[str] = None
    id: Optional[str] = None

    @model_validator(mode="after")
    def _one_of(self) -> "VariantRef":
        if (self.hgvs is None) == (self.id is None):
            raise ValueError("give exactly one of hgvs and id")
        text = self.hgvs if self.hgvs is not None else self.id
        if text is None or not 0 < len(text) <= 200 or any(ch.isspace() for ch in text):
            raise ValueError("a variant name is 1 to 200 characters without spaces")
        return self

    @property
    def text(self) -> str:
        """The name as written."""
        return self.hgvs if self.hgvs is not None else (self.id or "")


class Target(Strict):
    """One thing to search: a gene, optionally a variant and a disease name. No other field exists, so no phenotype, free text, sex or age can ride along."""

    gene: str
    variant: Optional[VariantRef] = None
    disease: Optional[str] = None

    @field_validator("gene")
    @classmethod
    def _gene(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("gene is a short symbol")
        return value

    @field_validator("disease")
    @classmethod
    def _disease(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _NAME.match(value):
            raise ValueError("disease is a short identifier, not free text")
        return value


class LitParams(Strict):
    """SB3 section 2 `params`: the highest egress level this run may use and the record cap."""

    egress: Literal["E1", "E2"] = "E1"
    max_records: int = 200

    @field_validator("max_records")
    @classmethod
    def _cap(cls, value: int) -> int:
        if not 1 <= value <= 1000:
            raise ValueError("max_records is from 1 to 1000")
        return value


class EgressConsent(Strict):
    """Per-run consent for variant-level queries, with the ledger row id SF3's `egress.send` wrote (integration shim: SF3 was not read as code)."""

    ledger_id: str
    level: Literal["E2"] = "E2"

    @field_validator("ledger_id")
    @classmethod
    def _ledger(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("ledger_id is a short id")
        return value


class S4dInput(Strict):
    """SB3 section 2 `S4dInput`, plus `egress_consent` and `cgr_ceiling` (the case governance ceiling, checked before any query)."""

    case_id: str
    as_of: Optional[str] = None
    targets: Tuple[Target, ...]
    local_hpo: Tuple[str, ...] = ()
    params: LitParams = LitParams()
    egress_consent: Optional[EgressConsent] = None
    cgr_ceiling: Optional[Literal["E0", "E1", "E2", "E3"]] = None

    @field_validator("as_of")
    @classmethod
    def _as_of(cls, value: Optional[str]) -> Optional[str]:
        return check_date_field(value, "as_of")

    @field_validator("case_id")
    @classmethod
    def _case(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("case_id is a short pseudonymous id")
        return value

    @field_validator("local_hpo")
    @classmethod
    def _hpo(cls, value: Tuple[str, ...]) -> Tuple[str, ...]:
        if any(not _HPO.match(v) for v in value) or len(value) > 200:
            raise ValueError("local_hpo holds HP: ids only, at most 200")
        return value

    @field_validator("targets")
    @classmethod
    def _targets(cls, value: Tuple[Target, ...]) -> Tuple[Target, ...]:
        if not 1 <= len(value) <= 50:
            raise ValueError("give 1 to 50 targets")
        return value


class UpdateNotice(Strict):
    """One Crossref `updated-by` entry: its type and the date of the notice."""

    type: str
    date: str

    @field_validator("type")
    @classmethod
    def _type(cls, value: str) -> str:
        if not re.match(r"^[a-z][a-z_-]{1,31}$", value):
            raise ValueError("notice type is a lower-case word")
        return value

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        parse_date(value, "notice date")
        return value


class LiteratureRecord(Strict):
    """One record as a source returns it: dates, flags, status data and the text for matching and counting. `text` is data: never executed, never echoed."""

    id: str
    doi: Optional[str] = None
    first_index: str
    first_pub: str
    oa: bool = False
    pubtypes: Tuple[str, ...] = ()
    updated_by: Tuple[UpdateNotice, ...] = ()
    lookup_ok: bool = True
    design: Optional[Literal["case_report", "cohort", "functional", "review", "other"]] = None
    match_basis: Optional[Literal["fulltext_results", "abstract", "gene_only"]] = None
    text: str = ""
    hpo_ids: Tuple[str, ...] = ()
    group: Optional[str] = None
    version_of: Optional[str] = None

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        if not _ID.match(value):
            raise ValueError("id is PMID:n, PPR:id or SYN:n")
        return value

    @field_validator("doi")
    @classmethod
    def _doi(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not re.match(r"^10\.[0-9]{4,9}/\S{1,100}$", value):
            raise ValueError("doi is written 10.xxxx/yyyy")
        return value

    @field_validator("first_index", "first_pub")
    @classmethod
    def _dates(cls, value: str) -> str:
        parse_date(value, "record date")
        return value

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        if len(value) > MAX_TEXT:
            raise ValueError("text is at most 20000 characters")
        return value

    @field_validator("pubtypes")
    @classmethod
    def _pubtypes(cls, value: Tuple[str, ...]) -> Tuple[str, ...]:
        if any(not 0 < len(v) <= 64 for v in value):
            raise ValueError("a publication type is a short label")
        return value

    @field_validator("hpo_ids")
    @classmethod
    def _hpo(cls, value: Tuple[str, ...]) -> Tuple[str, ...]:
        if any(not _HPO.match(v) for v in value):
            raise ValueError("hpo_ids holds HP: ids only")
        return value

    @field_validator("group", "version_of")
    @classmethod
    def _links(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _NAME.match(value) and not _ID.match(value):
            raise ValueError("a link is a short label or a record id")
        return value


class SourceQuery(Strict):
    """What is sent to a source: gene, optional variant name, the query text that is hashed for the ledger, and the egress level."""

    gene: str
    variant: Optional[str]
    text: str
    egress: Literal["E1", "E2"]


class SourceResult(Strict):
    """A source's answer. `ok` False means the source did not answer; `cached` marks a stale copy served while the source was down."""

    ok: bool
    records: Tuple[LiteratureRecord, ...] = ()
    total: Optional[int] = None
    cached: bool = False


class LiteratureSource(Protocol):
    """Anything with a `name` and a `search` method. Real clients (Europe PMC, PubMed, Crossref) are not part of this package."""

    name: str

    def search(self, query: SourceQuery) -> SourceResult:
        """Return the records for one query."""
        ...


class CountOut(Strict):
    """A count phrase found in a record: number, unit and character offset. Always unconfirmed; never summed."""

    n: int
    unit: str
    offset: int
    status: Literal["unconfirmed"] = "unconfirmed"


class CandidateOut(Strict):
    """A candidate label for a person to read the paper for. It is not evidence and carries no points."""

    code: Literal["PS4", "PM3", "PS3", "PP1"]
    status: Literal["candidate"] = "candidate"


class MatchOut(Strict):
    """How the record matched: the route and the variant forms found in its text."""

    basis: Literal["fulltext_results", "abstract", "gene_only"]
    forms: Tuple[str, ...]


class RecordOut(Strict):
    """One output record. An excluded record shows only its id and the exclusion reason: nothing derived from it, and no dates that postdate the as-of date."""

    id: str
    doi: Optional[str] = None
    first_index: Optional[str] = None
    first_pub: Optional[str] = None
    asof: str
    oa: Optional[bool] = None
    status: Optional[Literal["clear", "corrected", "retracted", "unchecked"]] = None
    match: Optional[MatchOut] = None
    design: Optional[str] = None
    candidates: Tuple[CandidateOut, ...] = ()
    counts: Tuple[CountOut, ...] = ()
    group: Optional[str] = None
    overlap: Optional[float] = None


class ReadingItem(Strict):
    """One line of the reading list: the record, its position and the plain reasons for the position."""

    id: str
    rank: int
    reasons: Tuple[str, ...]


class QueryOut(Strict):
    """The ledger view of one query: level, source, SHA-256 of the query text and the consent ledger id for variant-level queries."""

    egress: Literal["E1", "E2"]
    source: str
    text_sha256: str
    ledger_id: Optional[str] = None


class S4dOutput(Strict):
    """SB3 section 2 `S4dOutput`, plus group counts, a truncation note, the notice and the digest of the body. There are no points anywhere in it."""

    verdict: Literal["complete", "partial", "abstained"]
    abstentions: Tuple[Abstention, ...]
    resources: Dict[str, Any]
    queries: Tuple[QueryOut, ...]
    records: Tuple[RecordOut, ...]
    reading_list: Tuple[ReadingItem, ...]
    groups: Tuple[Dict[str, Any], ...]
    handoffs: Dict[str, Any]
    truncation: Optional[Dict[str, int]]
    notice: str
    output_digest: str


def egress_class(query: Dict[str, Any]) -> str:
    """E3 when the query holds HPO terms, free text, sex or age; else E2 when it names a variant; else E1 (SB3 section 4d, SF3 section 4.6)."""
    if any(query.get(key) for key in E3_KEYS):
        return "E3"
    return "E2" if query.get("variant") else "E1"
