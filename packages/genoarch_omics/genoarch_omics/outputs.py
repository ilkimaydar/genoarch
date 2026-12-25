"""Output models of S07 section 2 (`S07Output`, `CandidateVerdict`, lane verdicts, `NextEvidence`) and the abstention record.

The per-lane and per-candidate fields are those listed in S07 section 2 and printed in S07_output.synthetic.json. Fields marked "extension" are
this package's additions (names UNVERIFIED): `lane`, `code`, `lr_basis` on a lane; `prior_rank`, `posterior_rank` on a candidate; `case_id`,
`knowledge_asof`, `k_tests`, `calibration_version`, `evidence_provenance`, `notice` and `long_read_evidence` on the output. Values are plain JSON.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any, Literal, Optional

from genoarch_schema import sha256_hex
from pydantic import BaseModel, ConfigDict

RESEARCH_USE_ONLY = "Research use only."
EVIDENCE_PROVENANCE = "user-supplied, not recomputed"  # S07 section 12, "User-asserted evidence"


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class LaneVerdict(_Out):
    """One (candidate, lane) test. S07 section 2: outcome, p_adj, power_model, power_cal_lo, s_lo, f_lo, f_hi, lr, cell_id, calibrated, reason."""

    lane: str  # extension; `all` for a mechanism that has no expected signature in any lane (S07_output.synthetic.json, candidate c2)
    outcome: Literal["hit", "no_hit", "not_testable"]
    p_adj: Optional[float] = None
    power_model: Optional[float] = None
    power_cal_lo: Optional[float] = None
    s_lo: Optional[float] = None
    f_lo: Optional[float] = None
    f_hi: Optional[float] = None
    lr: float = 1.0
    cell_id: Optional[str] = None
    calibrated: bool = False
    label: Literal["corroborated", "contradicted", "weakly_against", "uninformative"] = "uninformative"  # extension: the lane's own label
    lr_basis: Literal["cell", "v1_cap_default", "none"] = "none"  # extension: where the number came from
    code: Optional[str] = None  # extension: the abstention code when the lane stopped
    reason: Optional[str] = None


class CandidateVerdict(_Out):
    """S07 section 2, per candidate: lr_pos, lr_neg, lr, strength, prior, posterior, label (corroborated, contradicted, weakly_against, ...)."""

    id: str
    gene_symbol: str
    mechanism: str
    prior: float
    lr_pos: float
    lr_neg: float
    lr: float
    strength: str
    posterior: float
    label: Literal["corroborated", "contradicted", "weakly_against", "uninformative", "discordant"]
    prior_rank: int
    posterior_rank: int
    lanes: list[LaneVerdict]


class AbstentionRecord(_Out):
    """The A10 abstention shape (reason, detail, statistic, next_action) with the S07 `code`. `detail` holds the exact message of the section."""

    reason: Literal["below_threshold", "no_evidence_found", "input_out_of_domain"]
    code: str
    detail: str
    statistic: dict[str, float]
    next_action: str


class NextEvidence(_Out):
    """S05's NextEvidence model plus `power_model` and `eig_bits` (S07 section 2)."""

    kind: Literal["alternative_tissue_rna", "deeper_rna_coverage", "nmd_inhibited_rna", "matched_reference_cohort", "proteomics", "dna_rna_sample_check"]
    target_ranks: list[int]
    detail: str
    power_model: Optional[float] = None
    eig_bits: Optional[float] = None


class RiskLedger(_Out):
    """The L1 ledger entry of S07 section 5: `down_rank_risk_upper = 1 - s_lo` of the strongest contradiction in force."""

    stage: Literal["S07"] = "S07"
    guarantee: Literal["cell", "none"]
    stratum: Optional[str] = None
    n_cal: Optional[int] = None
    down_rank_risk_upper: Optional[float] = None


class S07Output(_Out):
    """S07 section 2 `S07Output`."""

    case_id: str
    knowledge_asof: date
    verdict: Literal["complete", "partial", "abstained", "skipped"]
    k_tests: int
    calibration_version: str
    candidates: list[CandidateVerdict]
    nota_prior: float
    nota_posterior: float
    abstentions: list[AbstentionRecord]
    next_evidence: list[NextEvidence]
    pins: list[str]
    risk_ledger: RiskLedger
    long_read_evidence: list[dict[str, Any]] = []
    evidence_provenance: str = EVIDENCE_PROVENANCE
    notice: str = RESEARCH_USE_ONLY
    research_use_only: Literal[True] = True

    def to_json_dict(self) -> dict[str, Any]:
        """Plain JSON types only (dates as ISO strings)."""
        return json.loads(self.model_dump_json())

    def output_hash(self) -> str:
        """SHA-256 of the canonical JSON of the output (AT9: identical input gives an identical hash; no randomness is used anywhere)."""
        return sha256_hex(self.to_json_dict())
