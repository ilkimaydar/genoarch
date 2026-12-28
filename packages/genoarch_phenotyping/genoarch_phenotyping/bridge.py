"""Bridge to the shared schema package (IMP01, `genoarch_schema`): this package's abstentions as `Abstention` objects, and output digests.

The reason mapping follows A10 and the SL11 catalogue as read by this task: 1a and 1b abstentions are `input_out_of_domain`, 1d abstentions
`below_threshold`, an upstream abstention `upstream_abstained`. Two mappings are this package's choice and are listed as owner decisions:
`GATE_NOT_CALIBRATED` and `SET_EMPTY` are `no_evidence_found` (no listed reason says "no calibration"), and `CONTRADICTORY_FINDINGS`
could be `evidence_conflict` (added by S09) instead of `input_out_of_domain`.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Optional

from genoarch_schema import Abstention, AbstentionReason, ResolveWith, sha256_hex

from . import constants as C
from .models import Abstain, ContractModel, S1aResult, S1bResult, S1dResult

REASON_OF_CODE = {
    C.ABSTAIN_1A: AbstentionReason.INPUT_OUT_OF_DOMAIN,
    C.ABSTAIN_1B: AbstentionReason.INPUT_OUT_OF_DOMAIN,
    C.REASON_ABSTAIN_A: AbstentionReason.BELOW_THRESHOLD,
    C.REASON_ABSTAIN_B: AbstentionReason.BELOW_THRESHOLD,
    C.REASON_ABSTAIN_EMPTY: AbstentionReason.NO_EVIDENCE_FOUND,
    C.REASON_UPSTREAM: AbstentionReason.UPSTREAM_ABSTAINED,
    C.REASON_NOT_CALIBRATED: AbstentionReason.NO_EVIDENCE_FOUND,
}
# Actions from `genoarch_schema.stage.KNOWN_RESOLVE_ACTIONS` that would resolve each abstention.
ACTIONS_OF_CODE = {
    C.ABSTAIN_1A: ("extra_hpo_terms",),
    C.ABSTAIN_1B: ("ask_reviewer",),
    C.REASON_ABSTAIN_A: ("extra_hpo_terms", "choose_looser_budget"),
    C.REASON_ABSTAIN_B: ("extra_hpo_terms",),
    C.REASON_ABSTAIN_EMPTY: ("extra_hpo_terms", "choose_looser_budget"),
}


def to_abstention(abstain: Abstain, statistic: Optional[Mapping[str, float]] = None) -> Abstention:
    """An `Abstain` of 1a or 1b as the shared `Abstention`: reason from `REASON_OF_CODE`, the message as `detail`, the code kept."""
    return abstention_of(abstain.code, abstain.message, statistic)


def abstention_of(code: str, message: str, statistic: Optional[Mapping[str, float]] = None) -> Abstention:
    """An `Abstention` for a code of this package."""
    return Abstention(
        reason=REASON_OF_CODE[code], detail=message, code=code, statistic=dict(statistic) if statistic else None,
        resolves_with=[ResolveWith(action=a) for a in ACTIONS_OF_CODE.get(code, ())],
    )


def abstentions(s1a: Optional[S1aResult], s1b: S1bResult, s1d: S1dResult) -> list[Abstention]:
    """The abstentions of a run, in stage order: 1a, 1b, then 1d when its verdict is abstain (statistics: score and set size when present)."""
    out = []
    for block in (s1a, s1b):
        if block is not None and block.abstain is not None:
            out.append(to_abstention(block.abstain))
    if s1d.verdict == "abstain":
        stats: dict[str, float] = {}
        if s1d.score is not None:
            stats["score"] = float(s1d.score)
        if s1d.threshold is not None:
            stats["threshold"] = float(s1d.threshold)
        if s1d.conformal_set is not None:
            stats["set_size"] = float(s1d.conformal_set.size)
            stats["alpha"] = float(s1d.conformal_set.alpha)
        out.append(abstention_of(s1d.reason_code, s1d.message, stats))
    return out


def digest(block: ContractModel) -> str:
    """SHA-256 of the block's canonical JSON (the IMP01 canonical form: sorted keys, ES number rule)."""
    return sha256_hex(block.to_dict())
