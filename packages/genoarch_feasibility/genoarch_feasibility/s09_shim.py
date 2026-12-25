"""INTEGRATION SHIM: the Step 9 (S09) output as Step 18 reads it.

The package `genoarch_target` (Step 9) is built in parallel (IMP39) and is not imported here. These models follow S09 section 2 (`S09Output`),
SB9 section 2 (the 9a `mechanism_map`, 9b `reach_map` and 9c `oligo_criteria` blocks) and the S18 worked example, and nothing else. When the real
package exists, replace this module by an adapter that builds `S09Block` from the real output; the rest of this package reads only these names.

Every model keeps unknown keys (`extra="allow"`): the S09 object is hash-bound to the run (S18 admission rule, SG-2 / RT-06), so the hash must be
computed over the object exactly as S09 wrote it, including keys this step never reads. `S09Block.digest()` dumps only the keys that were set.
Research use only; synthetic data only.
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from genoarch_schema import sha256_hex
from pydantic import BaseModel, ConfigDict, model_validator

from .vocab import (
    CRITERIA_CATEGORIES,
    MECHANISM_CLASSES,
    MODALITY_ROWS,
    REACH_STATES,
    S09_DECISIONS,
)


class S09ShapeError(ValueError):
    """The S09 `modalities` object does not name each of the six table rows exactly once."""


class _Upstream(BaseModel):
    """Base for upstream objects: immutable, unknown keys kept so that the digest covers them."""

    model_config = ConfigDict(hide_input_in_errors=True, frozen=True, extra="allow")


class S09Conditional(_Upstream):
    """A conditional row: its id and the conditions S09 listed as unmet."""

    id: Literal[MODALITY_ROWS]
    unmet: list[str]


class S09Modalities(_Upstream):
    """S09 section 2 `modalities`: the five state lists. `facts` holds S09's own fact values and is carried, not read."""

    supported: list[Literal[MODALITY_ROWS]] = []
    conditional: list[S09Conditional] = []
    not_applicable: list[Literal[MODALITY_ROWS]] = []
    blocked: list[Literal[MODALITY_ROWS]] = []
    not_offered: list[Literal[MODALITY_ROWS]] = []
    facts: Optional[dict[str, Optional[bool]]] = None


class S09Mechanism(_Upstream):
    """S09 section 2 `mechanism`. `moi` arrives through S09 from 4e (S18 section 3, inputs by origin)."""

    set: list[Literal[MECHANISM_CLASSES]]
    tier: Optional[int] = None
    moi: Optional[str] = None


class S09Abstention(_Upstream):
    """S09 section 2 `abstentions` item. Only `code` is read; it is carried unchanged."""

    code: str


class MechanismWarning(_Upstream):
    """9a warning: code and the rows it applies to (SB9 section 2 `mechanism_map.warnings`)."""

    code: str
    applies_to: list[Literal[MODALITY_ROWS]]


class MechanismMap(_Upstream):
    """9a block; this step reads the warnings only."""

    warnings: list[MechanismWarning] = []


class ReachCondition(_Upstream):
    """One 9b condition: id, state met, unmet or unknown, and its strength (curated, assumed or none)."""

    id: str
    state: Literal["met", "unmet", "unknown"]
    strength: Optional[Literal["curated", "assumed"]] = None


class ReachCell(_Upstream):
    """9b cell: a modality in a tissue with S09's reach verdict (reachable, conditional or not_assessable)."""

    modality: Literal[MODALITY_ROWS]
    tissue: str
    family: str
    verdict: Literal[REACH_STATES]
    conditions: list[ReachCondition] = []
    flags: list[str] = []


class RuleTable(_Upstream):
    """9b rule table version stamp."""

    version: str
    state: Literal["draft", "signed"]
    signed_on: Optional[str] = None


class ReachMap(_Upstream):
    """9b block: rule table stamp and the cells. `inputs` (CDS length, vector capacity) stay in 9b; this step never says a gene fits."""

    rule_table: RuleTable
    cells: list[ReachCell]
    flags: list[str] = []


class CriteriaSource(_Upstream):
    """9c `criteria_source`: name, version and (when the source gives one) the date it is dated."""

    name: str
    version: str
    dated: Optional[str] = None


class OligoApproach(_Upstream):
    """9c approach with its category under 9c's own names (met, partly_met, not_met, cannot_assess)."""

    approach: Literal["splice_correction", "exon_skipping", "rna_knockdown"]
    category: Literal[CRITERIA_CATEGORIES]


class OligoCriteria(_Upstream):
    """9c block."""

    mode: Optional[str] = None
    state: Optional[str] = None
    criteria_source: CriteriaSource
    approaches: list[OligoApproach]
    flags: list[str] = []


class S09Block(_Upstream):
    """The S09 object for one target. `sha256` is the digest the run recorded for it (`run_record.s09_sha256`)."""

    run_id: str
    decision: Literal[S09_DECISIONS]
    direction: Optional[Literal["increase", "decrease", "undetermined"]] = None
    mechanism: Optional[S09Mechanism] = None
    modalities: Optional[S09Modalities] = None
    abstentions: list[S09Abstention] = []
    mechanism_map: Optional[MechanismMap] = None
    reach_map: Optional[ReachMap] = None
    oligo_criteria: Optional[OligoCriteria] = None
    sha256: str

    @model_validator(mode="after")
    def _abstain_has_a_code(self) -> "S09Block":
        if self.decision == "abstain" and not self.abstentions:
            raise ValueError("an S09 abstention carries at least one code")
        return self

    def body(self) -> dict[str, Any]:
        """The object as S09 wrote it, without its own digest: only the keys that were set, unknown keys included."""
        return self.model_dump(mode="json", exclude_unset=True, exclude={"sha256"})

    def digest(self) -> str:
        """SHA-256 (canonical JSON, `genoarch_schema.sha256_hex`) of `body()`; compare it with the digest the run recorded."""
        return sha256_hex(self.body())


def digest_of_raw(raw: dict[str, Any]) -> str:
    """Digest of a raw S09 dictionary (the producer's side of the binding). Used by fixture builders; equals `S09Block.digest()` for the same object."""
    return sha256_hex({key: value for key, value in raw.items() if key != "sha256"})


def row_states(modalities: S09Modalities) -> dict[str, tuple[str, list[str]]]:
    """Map each of the six rows to (S09 state, unmet list). Raises S09ShapeError unless every row appears exactly once (rule R1)."""
    states: dict[str, tuple[str, list[str]]] = {}
    seen: dict[str, int] = {}
    for state in ("supported", "blocked", "not_applicable", "not_offered"):
        for row in getattr(modalities, state):
            seen[row] = seen.get(row, 0) + 1
            states[row] = (state, [])
    for item in modalities.conditional:
        seen[item.id] = seen.get(item.id, 0) + 1
        states[item.id] = ("conditional", list(item.unmet))
    if set(states) != set(MODALITY_ROWS) or any(count != 1 for count in seen.values()):
        raise S09ShapeError("the S09 modalities do not name each of the six rows exactly once")
    return states
