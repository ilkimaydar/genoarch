"""PrivacyRequest and PrivacyReport: the contract of SF3 section 2 as pydantic models.

The models state the shape; the cross-field rules carry ids (`PR-xx` for the request, `RP-xx` for the report) that appear in validation errors and in the
exported JSON Schema under `x-genoarch-rules`. Validation errors never repeat the input: a request holds free text.
"""
from __future__ import annotations

import datetime as dt
import math
from typing import Any, Literal, Optional

from genoarch_schema.case import identifier_shape
from pydantic import Field, StrictBool, StrictInt, model_validator

from ._types import CaseId, CorpusId, GovernanceId, IsoDate, LangTag, ServiceName, Sha256Hex, StrictModel, TextId
from .constants import MAX_FIELDS_DEPTH, MAX_FIELDS_NODES, MAX_TEXTS, MIN_K_FOR_TAU, MODEL_MAX_TEXT_CHARS, SUFFIX
from .messages import CODES, MAX_MESSAGE_CHARS

Step = Literal["E0", "E1", "E2", "E3"]
Payload = Literal["text", "hpo", "hpo+gene", "variants", "export"]
DataClass = Literal["C0", "C1", "C2", "C3"]
Tau = Literal[0.02, 0.05, 0.1]
Cls = Literal["NAME", "CONTACT", "ID", "DATE", "AGE", "PLACE", "ORG", "FAMILY", "URL_IP", "UNRESOLVED"]
Detector = Literal["rule", "dict", "ner"]
Action = Literal["replace", "offset", "band", "review", "keep"]
FieldActionName = Literal["drop", "replace", "generalise", "keep"]
Verdict = Literal["pass", "generalise", "abstain"]
Label = Literal["identifiable", "reduced"]
STEP_ORDER = {"E0": 0, "E1": 1, "E2": 2, "E3": 3}

REQUEST_RULES: dict[str, str] = {
    "PR-01": "dest.step is not above gov.egress_ceiling (E0 < E1 < E2 < E3)",
    "PR-02": "texts have unique ids",
    "PR-03": "as_of is a real calendar date",
    "PR-04": "fields is plain JSON (string keys; objects, lists, strings, numbers, booleans, null), at most 32 levels deep and 50,000 values",
    "PR-05": "case_id does not look like a personal identifier (email, government id, record number, phone)",
    "PR-06": "gov.processors_allowed has no repeated service",
}
REPORT_RULES: dict[str, str] = {
    "RP-01": "abstain is present exactly when verdict is abstain",
    "RP-02": "verdict abstain carries label identifiable",
    "RP-03": "label reduced requires verdict pass, no contradictions, direct_residual 0, no public match and k_hat at least ceil(1/tau)",
    "RP-04": "a contradiction means effective_class C3",
    "RP-05": "spans are ordered by text then start, each start is below its end, and spans of one text do not overlap",
    "RP-06": "redacted text ids are unique and every span text_id has a redacted entry",
    "RP-07": "abstain.message ends with `Nothing was sent off your device.` and resolves_with is not empty",
    "RP-08": "score equals round(1/k_hat, 4) when k_hat is at least 1, and 1.0 when k_hat is null or 0",
    "RP-09": "direct_residual equals the number of spans with action review",
    "RP-10": "the abstain code agrees with the report (uncovered: k_hat 0; risk above tau: k_hat below ceil(1/tau); public match: public_match true; "
    "identifiers remain: direct_residual above 0; class contradiction: a contradiction is listed)",
}


class TextItem(StrictModel):
    id: TextId
    text: str = Field(max_length=MODEL_MAX_TEXT_CHARS, repr=False)  # repr=False: a request that is printed or logged by mistake must not print the note
    lang: Optional[LangTag] = None


class Dest(StrictModel):
    step: Step
    service: Optional[ServiceName] = None
    payload: Payload


class Contains(StrictModel):
    """The seven F1 content flags."""

    genotype_data: StrictBool
    phenotype_terms: StrictBool
    free_text: StrictBool
    dates: StrictBool
    images: StrictBool
    family_members: StrictBool
    includes_minors: StrictBool


class GovProjection(StrictModel):
    """The F1 governance projection plus `reid_tau` (D-SF3-2 option a; absent means the default 0.05)."""

    governance_id: GovernanceId
    record_version: StrictInt = Field(ge=1, le=100000)
    governance_hash: Sha256Hex
    data_class: DataClass
    deid_method: Literal[
        "not_applicable", "safe_harbor", "expert_determination", "other_documented", "limited_data_set", "coded_key_held_elsewhere", "none",
    ]
    deployment_kind: Literal["hosted_public", "institution_hosted", "local_only"]
    egress_ceiling: Step
    processors_allowed: list[ServiceName] = Field(default_factory=list, max_length=40)
    generative_model_use: Literal["none", "local_only", "platform_hosted", "third_party_hosted"]
    contains: Contains
    reid_tau: Tau = 0.05

    @model_validator(mode="after")
    def _unique_processors(self) -> "GovProjection":
        if len(set(self.processors_allowed)) != len(self.processors_allowed):
            raise ValueError("PR-06: gov.processors_allowed has a repeated service")
        return self


def _plain_json(node: Any, depth: int, budget: list[int]) -> bool:
    """True when `node` is plain JSON within the depth and size limits. `budget` holds the remaining node count."""
    budget[0] -= 1
    if budget[0] < 0 or depth > MAX_FIELDS_DEPTH:
        return False
    if node is None or isinstance(node, (bool, str)):
        return True
    if isinstance(node, int):
        return True
    if isinstance(node, float):
        return math.isfinite(node)
    if isinstance(node, list):
        return all(_plain_json(item, depth + 1, budget) for item in node)
    if isinstance(node, dict):
        return all(isinstance(k, str) and _plain_json(v, depth + 1, budget) for k, v in node.items())
    return False


class PrivacyRequest(StrictModel):
    case_id: CaseId
    texts: list[TextItem] = Field(default_factory=list, max_length=MAX_TEXTS)
    fields: Optional[dict[str, Any]] = Field(default=None, repr=False)
    dest: Dest
    gov: GovProjection
    as_of: Optional[IsoDate] = None

    @model_validator(mode="after")
    def _rules(self) -> "PrivacyRequest":
        if STEP_ORDER[self.dest.step] > STEP_ORDER[self.gov.egress_ceiling]:
            raise ValueError("PR-01: dest.step is above gov.egress_ceiling")
        ids = [t.id for t in self.texts]
        if len(set(ids)) != len(ids):
            raise ValueError("PR-02: two texts share an id")
        if self.as_of is not None:
            try:
                dt.date.fromisoformat(self.as_of)
            except ValueError:
                raise ValueError("PR-03: as_of is not a real calendar date") from None
        if self.fields is not None and not _plain_json(self.fields, 0, [MAX_FIELDS_NODES]):
            raise ValueError("PR-04: fields is not plain JSON within the depth and size limits")
        if identifier_shape(self.case_id) is not None:
            raise ValueError("PR-05: case_id looks like a personal identifier")
        return self


class Span(StrictModel):
    text_id: TextId
    start: StrictInt = Field(ge=0)
    end: StrictInt = Field(ge=1)
    cls: Cls
    detector: Detector
    action: Action


class RedactedText(StrictModel):
    text_id: TextId
    text: str


class FieldAction(StrictModel):
    path: str = Field(min_length=1, max_length=400)
    action: FieldActionName
    rule: str = Field(min_length=1, max_length=200)


class Risk(StrictModel):
    direct_residual: StrictInt = Field(ge=0)
    k_hat: Optional[StrictInt] = Field(default=None, ge=0)
    public_match: StrictBool
    genomic: StrictBool
    score: float = Field(ge=0.0, le=1.0)
    tau: Tau
    corpus_id: CorpusId


class Abstain(StrictModel):
    code: Literal[CODES]  # type: ignore[valid-type]
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    resolves_with: list[str] = Field(min_length=1, max_length=8)


class RulesSnapshot(StrictModel):
    hhs_page_modified: IsoDate
    l02b_read: IsoDate


class LabelTableStamp(StrictModel):
    """Where the eponym, gene and vocabulary lists came from. `source_file_sha256` is the hash of the index file read, when there was one."""

    kind: Literal["genoarch-index", "synthetic", "none"]
    sha256: Sha256Hex
    source_file_sha256: Optional[Sha256Hex] = None
    ontology_version: Optional[str] = Field(default=None, max_length=40)
    annotation_release: Optional[str] = Field(default=None, max_length=40)


class Resources(StrictModel):
    """Versions and hashes (SF3 section 6). Nothing here comes from the request except the governance hash and record version it carried."""

    detector_build: str = Field(max_length=80)
    rules_sha256: Sha256Hex
    dictionaries_sha256: Sha256Hex
    label_table: LabelTableStamp
    ner: Literal["off"] = "off"
    corpus_id: CorpusId
    corpus_sha256: Optional[Sha256Hex] = None
    corpus_date: Optional[IsoDate] = None
    rules_snapshot: RulesSnapshot
    governance_hash: Sha256Hex
    record_version: StrictInt = Field(ge=1, le=100000)
    date_policy: Literal["year_only", "day_offset"]
    max_ladder_level: Literal["g0", "g1", "g3"]
    hash_scope: Literal["account", "deployment"]
    notices: list[str] = Field(default_factory=list, max_length=8)


class PrivacyReport(StrictModel):
    spans: list[Span] = Field(default_factory=list)
    redacted: list[RedactedText] = Field(default_factory=list)
    field_actions: list[FieldAction] = Field(default_factory=list)
    risk: Risk
    effective_class: DataClass
    contradictions: list[str] = Field(default_factory=list, max_length=20)
    verdict: Verdict
    label: Label
    abstain: Optional[Abstain] = None
    resources: Resources

    @model_validator(mode="after")
    def _rules(self) -> "PrivacyReport":
        if (self.abstain is not None) != (self.verdict == "abstain"):
            raise ValueError("RP-01: abstain must be present exactly when verdict is abstain")
        if self.verdict == "abstain" and self.label != "identifiable":
            raise ValueError("RP-02: an abstention carries label identifiable")
        r = self.risk
        if self.label == "reduced":
            need = MIN_K_FOR_TAU[r.tau]
            if self.verdict != "pass" or self.contradictions or r.direct_residual or r.public_match or r.k_hat is None or r.k_hat < need:
                raise ValueError("RP-03: label reduced needs verdict pass, no contradiction, no residual, no public match and k_hat at least ceil(1/tau)")
        if self.contradictions and self.effective_class != "C3":
            raise ValueError("RP-04: a contradiction means effective_class C3")
        order: dict[str, int] = {}
        last: dict[str, int] = {}
        previous_key = (-1, -1)
        for span in self.spans:
            if span.start >= span.end:
                raise ValueError("RP-05: a span has start at or above end")
            index = order.setdefault(span.text_id, len(order))
            key = (index, span.start)
            if key < previous_key or (span.text_id in last and span.start < last[span.text_id]):
                raise ValueError("RP-05: spans are not ordered or they overlap")
            previous_key = key
            last[span.text_id] = span.end
        ids = [t.text_id for t in self.redacted]
        if len(set(ids)) != len(ids) or not set(order) <= set(ids):
            raise ValueError("RP-06: redacted text ids are repeated or a span has no redacted text")
        if self.abstain is not None and not self.abstain.message.endswith(SUFFIX):
            raise ValueError("RP-07: the abstention message does not end with the fixed sentence")
        expected = 1.0 if not r.k_hat else round(1.0 / r.k_hat, 4)
        if r.score != expected:
            raise ValueError("RP-08: score does not equal round(1/k_hat, 4)")
        if r.direct_residual != sum(1 for s in self.spans if s.action == "review"):
            raise ValueError("RP-09: direct_residual does not match the review spans")
        if self.abstain is not None:
            code = self.abstain.code
            need = MIN_K_FOR_TAU[r.tau]
            consistent = {
                "PRIV_PROFILE_UNCOVERED": r.k_hat == 0,
                "PRIV_RISK_ABOVE_TAU": r.k_hat is not None and 0 < r.k_hat < need,
                "PRIV_PUBLIC_MATCH": r.public_match,
                "PRIV_IDENTIFIERS_REMAIN": r.direct_residual > 0,
                "PRIV_CLASS_CONTRADICTION": bool(self.contradictions),
                "PRIV_BLOCKED": True,
            }[code]
            if not consistent:
                raise ValueError("RP-10: the abstain code does not agree with the report")
        return self
