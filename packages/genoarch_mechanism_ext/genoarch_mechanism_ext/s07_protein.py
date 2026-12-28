"""S07 backlog task 7: the protein lane, results mode (research use only).

S07 section 4: the protein lane is a PROTRIDER-class outlier call (a conditional autoencoder that models missing values) on the researcher's proteomics, read at
candidate level. PROTRIDER's licence and its CPU or GPU need are UNVERIFIED (section 3), so under OD-028 (default A: academic non-commercial mode only and the
user-run container) the lane is accepted as rows the researcher computed (results mode); a managed refit is refused. This module builds the `Lane` that
`genoarch_omics.run_s07` reads from those rows and says which rows it could not use. It runs no model.

No power model for protein exists in S07 (only negative binomial for expression and binomial for allelic counts), so a protein hit corroborates under the
omics defaults (cap 4.3, section 5) and a clean result never lowers a rank: `power_model` stays absent. A row with too many missing values is not testable; the
cut-off below is this package's pick, UNVERIFIED (S07 gives none). Complexome readouts are optional in S07 and not built.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Optional

from genoarch_omics import Lane, LaneRow, Reference, parse_model
from genoarch_omics.rules import N_REF_MIN
from genoarch_schema.runs import Denial
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .defaults import ASSUMED, AssumedDefaults
from .s07_registry import TOOL_LICENCES

MIN_OBSERVED_FRACTION = 0.5
"""UNVERIFIED pick: a candidate protein seen in fewer than this share of samples is `not_testable`. S07 section 4 says PROTRIDER models missing
values but gives no cut-off."""
PROTEIN_TOOL = "PROTRIDER"
Prob = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]
Token = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ProteinCall(_Strict):
    """One candidate's protein result as the researcher's pipeline gives it: raw p, log2 intensity ratio against the reference, and how often it was seen."""

    candidate_id: Token
    p: Prob
    log2_ratio: Annotated[float, Field(allow_inf_nan=False)]
    n_observed: Annotated[int, Field(ge=0)]
    n_samples: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def _within(self) -> ProteinCall:
        if self.n_observed > self.n_samples:
            raise ValueError("n_observed exceeds n_samples")
        return self


class ProteinInput(_Strict):
    """Everything the lane builder reads."""

    mode: Literal["results", "managed"] = "results"
    pipeline: dict[str, str]
    reference: Reference
    qc: dict[str, Any] = {}
    calls: list[ProteinCall]


@dataclass(frozen=True)
class ProteinReport:
    """What happened to the lane and to each call."""

    status: str
    used: tuple[str, ...]
    dropped: tuple[tuple[str, str], ...]
    denial: Optional[Denial]
    reason: Optional[str]
    labels: tuple[dict[str, str], ...]


def tool_status(tool: str) -> str:
    """`MIT` style licence text for a known tool, or `UNVERIFIED` for PROTRIDER and for any tool the registry does not list."""
    return TOOL_LICENCES.get(tool, ("UNVERIFIED", "UNVERIFIED"))[0]


def build_protein_lane(
    inp: ProteinInput, settings: AssumedDefaults = ASSUMED, min_observed: float = MIN_OBSERVED_FRACTION
) -> tuple[Optional[Lane], ProteinReport]:
    """The protein `Lane` and a report. No lane (None) when a decision, a licence or a reference gate stops it; each stop has a reason, never a guess."""
    labels = tuple(settings.labels("OD-028", "OD-031"))
    tool = inp.pipeline.get("tool", "")
    if settings.option("OD-028") == "C":
        return None, ProteinReport("dropped_by_decision", (), (), None, "the protein lane is dropped (OD-028 option C)", labels)
    if settings.option("OD-028") == "B":
        return None, ProteinReport("not_built", (), (), None, "permissive replacement methods are not built (OD-028 option B)", labels)
    if inp.mode == "managed" and tool_status(tool) == "UNVERIFIED":
        denial = Denial(
            code="licence_forbids", detail="the tool's licence is UNVERIFIED (S07 section 3); only results mode, run by the researcher, is accepted (OD-028)"
        )
        return None, ProteinReport("denied", (), (), denial, "managed refit refused", labels)
    if inp.reference.n_ref < N_REF_MIN:
        return None, ProteinReport("abstained", (), (), None, f"input_out_of_domain: n_ref below {N_REF_MIN} (S07 section 7)", labels)
    rows, used, dropped = [], [], []
    for call in sorted(inp.calls, key=lambda c: c.candidate_id):
        if call.n_observed / call.n_samples < min_observed:
            dropped.append((call.candidate_id, "not_testable: too many missing values (cut-off UNVERIFIED)"))
            continue
        rows.append(LaneRow(candidate_id=call.candidate_id, p=call.p, effect=call.log2_ratio))
        used.append(call.candidate_id)
    if not rows:  # an empty input, or every call dropped: nothing to read, so the lane abstains with a reason (review VER21-018)
        reason = "no protein call was supplied" if not inp.calls else "every call was dropped as not testable (cut-off UNVERIFIED)"
        return None, ProteinReport("abstained", (), tuple(dropped), None, f"input_out_of_domain: {reason}", labels)
    qc: dict[str, Any] = {**inp.qc, "observed_fraction_min": round(min((c.n_observed / c.n_samples for c in inp.calls), default=1.0), 4)}
    lane = parse_model(  # a refusal names places only (BundleInvalid), never a value
        Lane,
        {
            "lane": "protein",
            "pipeline": dict(inp.pipeline),
            "reference": inp.reference.model_dump(mode="json"),
            "qc": qc,
            "rows": [r.model_dump(mode="json") for r in rows],
        },
    )
    return lane, ProteinReport("built", tuple(used), tuple(dropped), None, None, labels)


def lane_summary(lane: Optional[Lane], report: ProteinReport) -> Mapping[str, object]:
    """Plain data for the example output."""
    return {
        "status": report.status,
        "rows": 0 if lane is None else len(lane.rows),
        "used": list(report.used),
        "dropped": [list(item) for item in report.dropped],
        "denial": None if report.denial is None else report.denial.code,
        "reason": report.reason,
        "default_assumed": [dict(label) for label in report.labels],
    }
