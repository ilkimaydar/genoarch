"""F1b: the QuestionSpec contract and its validator (SX1 section 2, section 4 F1b; tasks SX1-01 and SX1-03).

A question is a closed object of public identifiers: up to 50 HGNC gene ids and up to 10 MONDO or ORPHA disease ids, an optional list of mechanisms (LoF,
GoF, DN), optional requested steps and an optional as-of date. It has no variants, no person field and no free text. `check_question` runs the checks in
the order of section 4: closed keys (the variants key first), identifier syntax, size, empty, mechanism list, allow-list. The first failure is the answer,
with one fixed code and one fixed text; an accepted question comes back as a frozen `QuestionSpec`. Nothing is sent by this module.
"""

from __future__ import annotations

from typing import Any, List, Mapping, Optional, Tuple

from pydantic import BaseModel, ConfigDict

from .allowlist import AllowList, gates_pass
from .ids import MAX_DISEASES, MAX_GENES, MECHANISMS, is_disease_id, is_gene_id, is_question_id, is_real_date
from .texts import f1b_text

QUESTION_KEYS = ("question_id", "spec_version", "genes", "diseases", "mechanism_set", "stages", "knowledge_asof")
SPEC_VERSION = "1"
AUDIENCES = ("owner", "outside")
REFUSAL_CODES = ("QS_FIELD_REFUSED", "QS_VARIANT_R1", "QS_NOT_ONE_ID", "QS_TOO_MANY", "QS_EMPTY", "QS_STAGE_OFF")


class QuestionSpec(BaseModel):
    """An accepted question. Lists are tuples in the order given (stages are sorted and unique); there is no field for a person, a sample or a variant."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    question_id: str
    spec_version: str = SPEC_VERSION
    genes: Tuple[str, ...] = ()
    diseases: Tuple[str, ...] = ()
    mechanism_set: Tuple[str, ...] = ()
    stages: Tuple[str, ...] = ()
    knowledge_asof: Optional[str] = None

    @property
    def ids(self) -> Tuple[str, ...]:
        """Every identifier the question names, genes first: the only content that may leave the platform."""
        return self.genes + self.diseases


class QuestionCheck(BaseModel):
    """The verdict on one raw question: `ok` with a `question`, or a refusal with a fixed `code` and `text`. Nothing was run in either case."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    ok: bool
    code: Optional[str] = None
    text: Optional[str] = None
    question: Optional[QuestionSpec] = None


def _no(code: str) -> QuestionCheck:
    return QuestionCheck(ok=False, code=code, text=f1b_text(code))


def _ids(items: Any, key: str, test: Any) -> Optional[List[str]]:
    """The identifiers of a list of one-key objects, or None when any item is not exactly `{key: one identifier}`."""
    found: List[str] = []
    for item in items:
        if not isinstance(item, Mapping) or set(item) != {key} or not test(item[key]):
            return None
        found.append(item[key])
    return found


def check_question(raw: Any, allow: AllowList, gates: Mapping[str, str], audience: str = "outside") -> QuestionCheck:
    """Validate one raw question. `audience` is `owner` or `outside`; an outside user is offered a gated step only while its gate records all read PASS.

    The audience is never read from the question itself: the caller (a signed-in session) says who is asking.
    """
    if audience not in AUDIENCES:
        raise ValueError("audience must be 'owner' or 'outside'")
    if not isinstance(raw, Mapping):
        return _no("QS_FIELD_REFUSED")
    if "variants" in raw:  # variants first: R1 accepts genes and diseases only (OD-140 a)
        return _no("QS_VARIANT_R1")
    if any(not isinstance(k, str) or k not in QUESTION_KEYS for k in raw):
        return _no("QS_FIELD_REFUSED")
    if not is_question_id(raw.get("question_id")) or raw.get("spec_version") != SPEC_VERSION:
        return _no("QS_FIELD_REFUSED")
    if "knowledge_asof" in raw and not is_real_date(raw["knowledge_asof"]):
        return _no("QS_FIELD_REFUSED")
    genes_raw, diseases_raw = raw.get("genes", []), raw.get("diseases", [])
    if not isinstance(genes_raw, list) or not isinstance(diseases_raw, list):
        return _no("QS_FIELD_REFUSED")
    genes = _ids(genes_raw, "hgnc_id", is_gene_id)
    diseases = _ids(diseases_raw, "curie", is_disease_id)
    if genes is None or diseases is None:
        return _no("QS_NOT_ONE_ID")
    if len(genes) > MAX_GENES or len(diseases) > MAX_DISEASES:
        return _no("QS_TOO_MANY")
    if not genes and not diseases:
        return _no("QS_EMPTY")
    mechanisms = raw.get("mechanism_set", [])
    if not isinstance(mechanisms, list) or any(not isinstance(m, str) or m not in MECHANISMS for m in mechanisms) or len(set(mechanisms)) != len(mechanisms):
        return _no("QS_FIELD_REFUSED")
    stages_raw = raw.get("stages", [])
    if not isinstance(stages_raw, list) or any(not isinstance(s, str) for s in stages_raw):
        return _no("QS_FIELD_REFUSED")
    for stage in stages_raw:
        entry = allow.stages.get(stage)
        if entry is None or stage in allow.never_listed:
            return _no("QS_STAGE_OFF")
        if audience == "outside" and not gates_pass(entry, gates):
            return _no("QS_STAGE_OFF")
    spec = QuestionSpec(
        question_id=raw["question_id"],
        genes=tuple(genes),
        diseases=tuple(diseases),
        mechanism_set=tuple(mechanisms),
        stages=tuple(sorted(set(stages_raw))),
        knowledge_asof=raw.get("knowledge_asof"),
    )
    return QuestionCheck(ok=True, question=spec)
