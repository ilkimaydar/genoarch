"""Similar published cases (5c): the nearest cases of a pinned corpus for a phenotype, with shared and differing features and a source to read.

Spec sections 1, 4.2 to 4.6, 5 and 7. The list is a similarity ranking of published cases, never a count of similar patients and never a diagnosis
(no `diagnosis` key can exist). Order of decisions: no pinned corpus gives `corpus_pin_missing`; Step 1 declined or fewer than four terms left gives
`phenotype_nonspecific`; no case at or above the floor gives `no_case_above_floor`; otherwise the top 10 above the floor are listed, with the fixed
short-list statement when one or two rows are listed. No call is made: egress is E0 and the link-outs are static landing entries with no parameter.

Own publications of the researcher are masked and counted (leave-own-publication-out). A case whose terms equal the query's is flagged
`identical_profile`. Terms the pinned ontology does not know are dropped and listed under `dropped_terms` (the spec says "dropped and listed" but
names no field: the field name is this package's pick, written only when a term was dropped).
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from pydantic import field_validator, model_validator

from .abstain import SX3Abstention, make_abstention
from .common import Pin, StrictModel, is_token, output_hash_of
from .corpus import CorpusIndex
from .errors import RuleViolation
from .ontology import IcTable
from .similarity import score, shared_and_differing, stratum_of
from .vocab import EGRESS_LEVEL_5C, FEW_ROWS_BELOW, MAX_ROWS, MIN_TERMS

S01_STATUSES = ("ANSWERED", "ABSTAINED")  # the status words of the synthetic examples for Step 1d; the production words are UNVERIFIED


class LinkOut(StrictModel):
    """A static landing entry of another service. It has no parameter, so no phenotype can leave with a click (spec section 4.6)."""

    id: str
    label: str
    kind: str
    params: list[str]
    terms_read: bool

    @model_validator(mode="after")
    def _static(self) -> "LinkOut":
        if self.kind != "static_landing" or self.params:
            raise RuleViolation("LK-01", "a link-out is a static landing entry with no parameter", "link_outs")
        if not is_token(self.id):
            raise RuleViolation("LK-02", "a link-out id holds letters, digits and _ . : + / - only", "id")
        return self


class LookupTexts(StrictModel):
    """The fixed header and short-list statement. The wording is taken from the synthetic example; the registered text belongs to SI1 and V04 SG-7."""

    lookup_header: str
    few_rows: str
    link_outs: list[LinkOut]


DEFAULT_LINK_OUTS = [
    LinkOut(id="pubcasefinder_home", label="PubCaseFinder (case-report search)", kind="static_landing", params=[], terms_read=False),
    LinkOut(id="decipher_home", label="DECIPHER", kind="static_landing", params=[], terms_read=False),
    LinkOut(id="phenomecentral_home", label="PhenomeCentral", kind="static_landing", params=[], terms_read=False),
]
DEFAULT_TEXTS = LookupTexts(
    lookup_header="Published cases only, from corpus {release} ({date}). This is a similarity ranking, not a count of similar patients.",
    few_rows="Only {n} published cases passed the similarity floor. This does not show that no other similar case exists.",
    link_outs=DEFAULT_LINK_OUTS,
)


class S5cQuery(StrictModel):
    """`S5cInput` of spec section 2, plus a `query_id` that the output echoes (the examples carry one)."""

    query_id: str
    case_id: Optional[str] = None
    run_id: Optional[str] = None
    hpo_present: list[str]
    s01_1d_status: str
    own_publications: list[str] = []
    corpus_pin: Optional[Pin] = None

    @field_validator("query_id", "case_id", "run_id")
    @classmethod
    def _ids(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not is_token(value):
            raise RuleViolation("LK-03", "an identifier holds letters, digits and _ . : + / - only", "id")
        return value

    @field_validator("s01_1d_status")
    @classmethod
    def _status(cls, value: str) -> str:
        if value not in S01_STATUSES:
            raise RuleViolation("LK-04", "s01_1d_status is ANSWERED or ABSTAINED", "s01_1d_status")
        return value

    @field_validator("hpo_present", "own_publications")
    @classmethod
    def _tokens(cls, value: list[str]) -> list[str]:
        if not all(is_token(item) for item in value):
            raise RuleViolation("LK-03", "a term or publication id holds letters, digits and _ . : + / - only", "ids")
        return value


class SourceId(StrictModel):
    """`source:{id_type, id}`: the publication to read."""

    id_type: str
    id: str


class SharedFeature(StrictModel):
    """A query term, the case term it was matched to and the similarity of the pair."""

    query_term: str
    case_term: str
    sim: float


class Differing(StrictModel):
    """Features on one side only."""

    query_only: list[str]
    case_only: list[str]


class S5cRow(StrictModel):
    """One listed case. The disease label is the source's own."""

    rank: int
    score: float
    store_case_id: str
    source: SourceId
    corpus_release: str
    reported_gene: list[str]
    reported_disease: dict[str, str]
    shared: list[SharedFeature]
    differing: Differing
    flags: list[str]


class Egress(StrictModel):
    """No call leaves the browser: level E0, zero outbound calls (spec section 2)."""

    level: str
    outbound_calls: int

    @model_validator(mode="after")
    def _none(self) -> "Egress":
        if self.level != EGRESS_LEVEL_5C or self.outbound_calls != 0:
            raise RuleViolation("LK-05", "a case lookup has egress E0 and no outbound call", "egress")
        return self


class S5cOutput(StrictModel):
    """`S5cOutput` of spec section 2: the S08 envelope plus header, rows, floor, stratum, masking, link-outs and egress."""

    query_id: str
    n_terms: int
    stratum: Optional[str]
    masked_publications: list[str]
    n_masked_cases: int
    dropped_terms: Optional[list[str]] = None
    link_outs: list[LinkOut]
    egress: Egress
    knowledge_asof: str
    status: str
    abstention: Optional[SX3Abstention]
    header: Optional[str]
    rows: list[S5cRow]
    few_rows_note: Optional[str]
    floor: Optional[float]
    pins: list[Pin]
    output_hash: str


def lookup(
    query: S5cQuery,
    corpus: Optional[CorpusIndex],
    ontology: IcTable,
    *,
    knowledge_asof: str,
    ic_pin: Pin,
    texts: LookupTexts = DEFAULT_TEXTS,
    masking: bool = True,
) -> dict[str, Any]:
    """Run one lookup and return the S5cOutput as plain JSON values.

    `ic_pin` is the pin of the information-content table (its digest should be `ontology.digest()`). `masking=False` is for the evaluation of
    the unmasked baseline and for the known-bad test of the masking rule; the researcher-facing call keeps it on.
    """
    if ic_pin.sha256 is not None and ic_pin.sha256 != ontology.digest():
        raise RuleViolation("LK-06", "the information-content pin does not match the table", "ic_pin")
    kept = sorted({term for term in query.hpo_present if term in ontology})
    dropped = sorted({term for term in query.hpo_present if term not in ontology})
    n = len(kept)
    own = sorted(set(query.own_publications)) if masking else []
    base: dict[str, Any] = {
        "query_id": query.query_id,
        "n_terms": n,
        "stratum": stratum_of(n) if n >= MIN_TERMS else None,
        "masked_publications": own,
        "n_masked_cases": corpus.masked_count(own) if corpus is not None else 0,
        "link_outs": [item.model_dump(mode="json") for item in texts.link_outs],
        "egress": {"level": EGRESS_LEVEL_5C, "outbound_calls": 0},
        "knowledge_asof": knowledge_asof,
    }
    if dropped:
        base["dropped_terms"] = dropped

    def abstain(reason: str, statistic: Mapping[str, float], floor: Optional[float], pins: list[Pin], **fields: Any) -> dict[str, Any]:
        return _finish(
            dict(
                base,
                status="ABSTAINED",
                abstention=make_abstention(reason, statistic, **fields).model_dump(mode="json"),
                header=None,
                rows=[],
                few_rows_note=None,
                floor=floor,
                pins=[pin.model_dump(mode="json") for pin in pins],
            )
        )

    corpus_pin = corpus.pin() if corpus is not None else None
    if corpus is None or query.corpus_pin is None or query.corpus_pin != corpus_pin:
        return abstain("corpus_pin_missing", {}, None, [ic_pin])
    pins = [corpus_pin, ic_pin]
    if query.s01_1d_status == "ABSTAINED" or n < MIN_TERMS:
        floor = corpus.floor[base["stratum"]] if base["stratum"] else None
        return abstain("phenotype_nonspecific", {"n_terms": n, "min_terms": MIN_TERMS}, floor, pins)
    floor = corpus.floor[base["stratum"]]
    scored = sorted(
        ((score(ontology, kept, sorted(case.terms)), case) for case in corpus.cases if case.pub not in own), key=lambda pair: (-pair[0], pair[1].case_id)
    )
    listed = [(value, case) for value, case in scored if value >= floor][:MAX_ROWS]
    if not listed:
        best = scored[0][0] if scored else 0.0
        return abstain("no_case_above_floor", {"best_score": round(best, 3), "floor": floor}, floor, pins, release=corpus.release_id)
    rows = []
    for rank, (value, case) in enumerate(listed, 1):
        shared, query_only, case_only = shared_and_differing(ontology, kept, sorted(case.terms))
        rows.append(
            {
                "rank": rank,
                "score": round(value, 3),
                "store_case_id": case.case_id,
                "source": {"id_type": corpus.pub_id_type, "id": case.pub},
                "corpus_release": corpus.release_id,
                "reported_gene": list(case.genes),
                "reported_disease": case.disease.model_dump(mode="json"),
                "shared": shared,
                "differing": {"query_only": query_only, "case_only": case_only},
                "flags": ["identical_profile"] if set(case.terms) == set(kept) else [],
            }
        )
    few = texts.few_rows.format(n=len(rows)) if len(rows) < FEW_ROWS_BELOW else None
    header = texts.lookup_header.format(release=corpus.release_id, date=corpus.released_at)
    return _finish(
        dict(
            base,
            status="ANSWERED",
            abstention=None,
            header=header,
            rows=rows,
            few_rows_note=few,
            floor=floor,
            pins=[pin.model_dump(mode="json") for pin in pins],
        )
    )


def _finish(body: dict[str, Any]) -> dict[str, Any]:
    body["output_hash"] = output_hash_of(body)
    return S5cOutput.model_validate(body).model_dump(mode="json", exclude_unset=True)


def make_pin(resource_id: str, release_id: str, released_at: str, ontology: IcTable, date_quality: str = "release") -> Pin:
    """The pin of an information-content table: the release identity and the table's digest."""
    return Pin(resource_id=resource_id, release_id=release_id, released_at=released_at, date_quality=date_quality, sha256=ontology.digest())
