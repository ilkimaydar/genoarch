"""The S07 engine: outlier calls to likelihood ratios, the calibrated-power rule, the posterior update, abstention with reasons and next evidence.

Inputs are the strict `S07Input`, an injected `CalibrationTable` (empty by default: at release no cell is calibrated, S07 section 5), an optional
`SampleDescriptor` (the sample's own build, annotation, strand, pairing and library, for the reference-match gate), optional 7d lane verdicts
and optional 7e evidence. Nothing is read from a file, a clock, a random source or a network.

The calibrated-power rule (S07 sections 1 and 5). A clean result (no hit) counts against a candidate only when the assay had enough calibrated
power to see the expected effect. The lower bound of calibrated power is read from the injected power map. Below `gate_power` (0.5) the lane is
`not_testable` with LR 1 and the exact `S07-ABSTAIN-POWER` message, and the next evidence names the assay that would test it. From 0.5 up to
`contradict_power` (0.8) the lane can be at most `weakly_against`; from 0.8 up it can be `contradicted`. Even then a no-hit counts only in a
calibrated cell, never in an outlier-flagged sample, and only in a lane whose signature is expected for the mechanism (a GoF_DN or unknown
mechanism always returns LR 1 and `uninformative`, AT6).

LR conversion (S07 section 4): hit LR+ = s_lo / f_hi, capped at `lr_cap` in a calibrated cell and at 4.3 otherwise; no hit LR- = (1 - s_lo) / (1 - f_hi),
floored at 1 / lr_cap, with s_lo = (lower bound of p_sig) x (lower bound of calibrated power) and the interval end that moves the ratio toward 1.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Optional

from .calibration import CalibrationTable, CellAssessment
from .combine import combine_lanes, expected_information_gain, rank_order, update_posterior
from .messages import ASOF_FRAME, REF_FRAME, SWAP_FRAME, fill, render_power
from .models import Candidate, Lane, LaneRow, S07Input, SampleDescriptor
from .outputs import (
    AbstentionRecord,
    CandidateVerdict,
    LaneVerdict,
    NextEvidence,
    RiskLedger,
    S07Output,
)
from .rules import (
    CONCORDANCE_MIN,
    N_REF_MIN,
    RNA_LANES,
    SUPPORTING_AGAINST_ODDS,
    SUPPORTING_FOR_ODDS,
    V1_CAP,
    has_any_signature,
    make_cell_id,
    signature_status,
)
from .stats import binom_power_lower, cp_lower, cp_upper, nb_power_lower

NO_SIGNATURE_REASON = "mechanism {mechanism} has no expected RNA or protein signature; absence cannot contradict"  # S07_output.synthetic.json, candidate c2
POWER_CODE = "S07-ABSTAIN-POWER"
SWAP_CODE = "S07-ABSTAIN-SWAP"
REF_CODE = "S07-ABSTAIN-REF"  # UNVERIFIED code (S07 section 7 names only the reason, input_out_of_domain)
ASOF_CODE = "S07-ABSTAIN-ASOF"  # UNVERIFIED code (S07 section 6 names only the reason, input_out_of_domain)
_NEXT_ACTION = {"expression": "deeper_rna_coverage", "allelic": "deeper_rna_coverage", "splicing": "deeper_rna_coverage", "protein": "proteomics"}


@dataclass(frozen=True)
class EngineConfig:
    """Parameters that S07 does not fix. Each is UNVERIFIED unless a source is named."""

    allelic_alt_fraction: float = 0.2  # S07 worked example: "expected alt fraction 0.2 under NMD (synthetic assumption)"; the test is against 0.5
    uncalibrated_hit_lr: float = (
        V1_CAP  # LR given to a hit when no cell counts exist; S07 section 5 says "capped at 4.3", this reads the cap as the value; 1.0 switches it off
    )
    min_n_ref: int = N_REF_MIN  # S07 section 4 gates (my pick)
    min_concordance: float = CONCORDANCE_MIN  # S07 section 4 gates (DROP cut-off)
    depth_ladder: tuple[int, ...] = (10, 20, 40, 80, 160, 320)  # candidate read depths for the allelic next-evidence entry (40 gives the S07 example's 0.9568)
    mu_multipliers: tuple[int, ...] = (2, 4, 8, 16)  # candidate coverage multipliers for the expression next-evidence entry
    default_effect_percent: int = 50  # the "50% reduction" that S07 section 4 uses for its power table, for lanes with no effect size of their own


@dataclass(frozen=True)
class _Gate:
    code: str
    reason: str  # A10 abstention reason
    message: str
    cause: str
    next_action: str
    statistic: dict[str, float]


@dataclass
class _Coverage:
    """A lane that stopped for lack of calibrated power: what next evidence can be sized from it."""

    candidate: Candidate
    lane: str
    row: LaneRow
    assessment: CellAssessment
    code: str = POWER_CODE


@dataclass
class _RowResult:
    verdict: LaneVerdict
    stopped: bool = False
    abstention: Optional[AbstentionRecord] = None
    coverage: Optional[_Coverage] = None


@dataclass
class _State:
    verdicts: dict[str, list[LaneVerdict]] = field(default_factory=dict)
    abstentions: list[AbstentionRecord] = field(default_factory=list)
    coverage: list[_Coverage] = field(default_factory=list)
    lane_gates: list[tuple[str, _Gate, list[str]]] = field(default_factory=list)
    pins: set[str] = field(default_factory=set)
    stopped_rows: int = 0
    evidence_rows: int = 0


def _sig4(value: float) -> float:
    """Four significant digits, so that a very small adjusted p-value is not printed as 0.0."""
    return float(f"{value:.4g}")


def pin_id(lane: Lane) -> str:
    """The `resource_pin` label of a lane's reference (S07 section 2 `pins`); the example form is `SYNTHETIC-byo-reference`."""
    return f"{lane.reference.sha256}-{lane.reference.kind}-reference"


def _not_testable(
    lane: str,
    reason: str,
    *,
    code: Optional[str] = None,
    power_model: Optional[float] = None,
    power_cal_lo: Optional[float] = None,
    cell_id: Optional[str] = None,
) -> LaneVerdict:
    return LaneVerdict(lane=lane, outcome="not_testable", power_model=power_model, power_cal_lo=power_cal_lo, lr=1.0, cell_id=cell_id, code=code, reason=reason)


def _effect_percent(candidate: Candidate, lane: str, config: EngineConfig) -> int:
    if lane in ("expression", "protein") and candidate.expected_fc is not None:
        return round(100 * (1 - candidate.expected_fc))
    if lane == "allelic":
        return round(100 * (1 - config.allelic_alt_fraction / 0.5))  # relative drop of the alternative-allele fraction from 0.5
    return config.default_effect_percent


def _opposite_direction(lane: str, row: LaneRow) -> bool:
    """A significant outlier on the wrong side of the expected reduction is not corroboration (UNVERIFIED rule; S07 states no direction)."""
    if lane in ("expression", "protein"):
        return row.effect >= 0.0
    if lane == "allelic":
        return row.effect >= 0.5
    return False


def _model_power(lane: str, candidate: Candidate, row: LaneRow, a_test: float, config: EngineConfig) -> Optional[float]:
    """Model power (S07 section 4: negative binomial for expression, binomial for allelic counts). None when there is no model or an input is missing."""
    if lane == "expression":
        if row.mu is None or row.phi is None or candidate.expected_fc is None:
            return None
        return 0.0 if row.mu <= 0.0 else nb_power_lower(row.mu, candidate.expected_fc, row.phi, a_test)[1]
    if lane == "allelic":
        if row.depth is None:
            return None
        return 0.0 if row.depth <= 0 else binom_power_lower(row.depth, config.allelic_alt_fraction, a_test)[1]
    return None


def _evaluate_row(
    bundle: S07Input, candidate: Candidate, lane: Lane, row: LaneRow, k: int, a_test: float, calibration: CalibrationTable, config: EngineConfig
) -> _RowResult:
    name = lane.lane
    status = signature_status(candidate.mechanism, name)
    if status == "none":
        reason = f"mechanism {candidate.mechanism} has no expected or possible {name} signature; the lane is not used"
        return _RowResult(_not_testable(name, reason))
    p_adj = min(1.0, k * row.p)
    is_hit = p_adj <= bundle.alpha
    outlier = lane.qc.get("outlier_sample") is True
    cell_id = make_cell_id(name, candidate.mechanism, bundle.tissue, candidate.s04_bin)
    assessment = calibration.assess(cell_id, bundle.knowledge_asof)
    model_power = _model_power(name, candidate, row, a_test, config)
    if model_power is not None:
        power_cal_lo = calibration.power_cal_lo(model_power)
    elif assessment.cell is not None and assessment.counts_available:
        power_cal_lo = assessment.cell.power_cal_lo_fixed
    else:
        power_cal_lo = None
    shown_model = None if model_power is None else round(model_power, 4)

    if is_hit:
        if _opposite_direction(name, row):
            reason = "outlier opposite to the expected direction; not used as evidence"
            return _RowResult(_not_testable(name, reason, power_model=shown_model), stopped=True)
        if assessment.counts_available and power_cal_lo is not None and assessment.cell is not None:
            cell = assessment.cell
            s_lo = cp_lower(cell.xs, cell.ns) * power_cal_lo
            f_hi, f_lo = cp_upper(cell.xf, cell.nf), cp_lower(cell.xf, cell.nf)
            calibrated = assessment.calibrated and not outlier
            lr = min(s_lo / f_hi, bundle.lr_cap if calibrated else V1_CAP)
            basis = "cell"
            reason = (
                None
                if calibrated
                else (
                    "outlier-flagged sample: a hit is capped at 4.3" if outlier else f"uncalibrated cell ({assessment.why}): corroboration only, capped at 4.3"
                )
            )
            s_shown, f_lo_shown, f_hi_shown, cell_shown = round(s_lo, 4), round(f_lo, 4), round(f_hi, 4), cell_id
        else:
            lr = min(config.uncalibrated_hit_lr, V1_CAP)
            basis, calibrated = "v1_cap_default", False
            reason = f"no usable calibration counts ({assessment.why}): corroboration only, default {lr:g}"
            s_shown = f_lo_shown = f_hi_shown = cell_shown = None
        lr = max(lr, 1.0)
        label = "corroborated" if lr >= SUPPORTING_FOR_ODDS else "uninformative"
        verdict = LaneVerdict(
            lane=name,
            outcome="hit",
            p_adj=_sig4(p_adj),
            power_model=shown_model,
            power_cal_lo=power_cal_lo,
            s_lo=s_shown,
            f_lo=f_lo_shown,
            f_hi=f_hi_shown,
            lr=round(lr, 4),
            cell_id=cell_shown,
            calibrated=calibrated,
            label=label,
            lr_basis=basis,
            reason=reason,
        )
        return _RowResult(verdict)

    # no hit
    if status == "possible":
        reason = f"{name} is a possible, not an expected, signature for {candidate.mechanism}; a clean result cannot count against {candidate.gene_symbol}"
        return _RowResult(LaneVerdict(lane=name, outcome="no_hit", p_adj=_sig4(p_adj), power_model=shown_model, lr=1.0, reason=reason))
    if name in ("expression", "allelic") and model_power is None:
        power_cal_lo = 0.0  # the inputs for model power are missing, so no power can be shown
    elif power_cal_lo is None:
        reason = f"no calibrated power is available for {name} ({assessment.why}): corroboration only; a clean result cannot lower a rank"
        return _RowResult(LaneVerdict(lane=name, outcome="no_hit", p_adj=_sig4(p_adj), power_model=shown_model, lr=1.0, reason=reason))
    if power_cal_lo < bundle.gate_power:
        next_action = _NEXT_ACTION.get(name, "deeper_rna_coverage")
        message = render_power(
            name,
            bundle.tissue,
            candidate.gene_symbol,
            candidate.mechanism,
            _effect_percent(candidate, name, config),
            power_cal_lo,
            bundle.gate_power,
            next_action,
        )
        statistic = {"gate": bundle.gate_power, "power_cal_lo": power_cal_lo}
        if shown_model is not None:
            statistic["power_model"] = shown_model
        abstention = AbstentionRecord(reason="below_threshold", code=POWER_CODE, detail=message, statistic=statistic, next_action=next_action)
        verdict = _not_testable(name, f"calibrated power below gate {bundle.gate_power:g}", code=POWER_CODE, power_model=shown_model, power_cal_lo=power_cal_lo)
        return _RowResult(verdict, stopped=True, abstention=abstention, coverage=_Coverage(candidate, name, row, assessment))
    if outlier:
        reason = "outlier-flagged sample cannot contradict"
        return _RowResult(
            LaneVerdict(lane=name, outcome="no_hit", p_adj=_sig4(p_adj), power_model=shown_model, power_cal_lo=power_cal_lo, lr=1.0, reason=reason)
        )
    if not assessment.calibrated or assessment.cell is None:
        reason = f"uncalibrated cell ({assessment.why}): corroboration only; a clean result cannot lower a rank"
        return _RowResult(
            LaneVerdict(
                lane=name,
                outcome="no_hit",
                p_adj=_sig4(p_adj),
                power_model=shown_model,
                power_cal_lo=power_cal_lo,
                lr=1.0,
                cell_id=cell_id if assessment.cell is not None else None,
                reason=reason,
            )
        )
    cell = assessment.cell
    s_lo = cp_lower(cell.xs, cell.ns) * power_cal_lo
    f_hi, f_lo = cp_upper(cell.xf, cell.nf), cp_lower(cell.xf, cell.nf)
    raw = (1.0 - s_lo) / (1.0 - f_hi) if f_hi < 1.0 else 1.0
    lr = min(max(raw, 1.0 / bundle.lr_cap), 1.0)
    if lr <= SUPPORTING_AGAINST_ODDS:
        label = "contradicted" if power_cal_lo >= bundle.contradict_power else "weakly_against"
    else:
        label = "uninformative"
    verdict = LaneVerdict(
        lane=name,
        outcome="no_hit",
        p_adj=_sig4(p_adj),
        power_model=shown_model,
        power_cal_lo=power_cal_lo,
        s_lo=round(s_lo, 4),
        f_lo=round(f_lo, 4),
        f_hi=round(f_hi, 4),
        lr=round(lr, 4),
        cell_id=cell_id,
        calibrated=True,
        label=label,
        lr_basis="cell",
    )
    return _RowResult(verdict)


def _lane_gate(bundle: S07Input, lane: Lane, sample: Optional[SampleDescriptor], config: EngineConfig) -> Optional[_Gate]:
    """The lane-level refusals of S07 sections 4, 6 and 7, in a fixed order; the first failure stops the lane."""
    reference = lane.reference
    name, tissue = lane.lane, bundle.tissue
    if reference.published_at is not None and reference.published_at > bundle.knowledge_asof:
        cause = f"the reference was published on {reference.published_at.isoformat()}, after the as-of date {bundle.knowledge_asof.isoformat()}"
        return _Gate(
            ASOF_CODE,
            "input_out_of_domain",
            fill(REF_FRAME, assay=name, tissue=tissue, cause=cause, next_action="matched_reference_cohort"),
            cause,
            "matched_reference_cohort",
            {},
        )
    if reference.kind == "public" and reference.published_at is None:
        cause = "the public reference has no publication date, so it cannot be replayed as of a date"
        return _Gate(
            ASOF_CODE,
            "input_out_of_domain",
            fill(REF_FRAME, assay=name, tissue=tissue, cause=cause, next_action="matched_reference_cohort"),
            cause,
            "matched_reference_cohort",
            {},
        )
    if name in RNA_LANES:
        concordance = lane.qc.get("dna_rna_concordance")
        if isinstance(concordance, bool) or not isinstance(concordance, (int, float)) or concordance < config.min_concordance:
            shown = "not reported" if isinstance(concordance, bool) or not isinstance(concordance, (int, float)) else f"{float(concordance):g}"
            message = fill(SWAP_FRAME, assay=name, tissue=tissue, actual=shown, gate=f"{config.min_concordance:g}", next_action="dna_rna_sample_check")
            cause = f"the DNA-RNA concordance is {shown} and the gate is {config.min_concordance:g}"
            return _Gate(
                SWAP_CODE,
                "input_out_of_domain",
                message,
                cause,
                "dna_rna_sample_check",
                {"gate": config.min_concordance} if shown == "not reported" else {"actual": float(concordance), "gate": config.min_concordance},
            )
    problems = []
    if reference.tissue != tissue:
        problems.append(f"reference tissue {reference.tissue} differs from the sample tissue {tissue}")
    if sample is not None:
        for label, ours, theirs in (
            ("build", sample.build, reference.build),
            ("annotation", sample.annotation, reference.annotation),
            ("strandedness", sample.strand, reference.strand),
            ("pairing", sample.paired, reference.paired),
            ("library type", sample.library, reference.library),
        ):
            if ours != theirs:
                problems.append(f"reference {label} differs from the sample")
    if reference.n_ref < config.min_n_ref:
        problems.append(f"the reference has {reference.n_ref} samples and the gate is {config.min_n_ref}")
    if lane.qc.get("raw_integer_counts") is False:
        problems.append("the counts are not raw integers")
    if problems:
        cause = "; ".join(problems)
        return _Gate(
            REF_CODE,
            "input_out_of_domain",
            fill(REF_FRAME, assay=name, tissue=tissue, cause=cause, next_action="matched_reference_cohort"),
            cause,
            "matched_reference_cohort",
            {"n_ref": float(reference.n_ref), "gate": float(config.min_n_ref)},
        )
    return None


def _gate_abstention(gate: _Gate) -> AbstentionRecord:
    return AbstentionRecord(reason=gate.reason, code=gate.code, detail=gate.message, statistic=gate.statistic, next_action=gate.next_action)


def _coverage_entry(
    item: _Coverage,
    bundle: S07Input,
    calibration: CalibrationTable,
    a_test: float,
    config: EngineConfig,
    prior_rank: int,
    posterior: Mapping[str, float],
    nota_posterior: float,
) -> NextEvidence:
    """The `deeper_rna_coverage` or `proteomics` entry for a lane that lacked power, sized on the injected power map when there is one."""
    candidate, lane, row = item.candidate, item.lane, item.row
    kind = _NEXT_ACTION.get(lane, "deeper_rna_coverage")
    if not calibration.power_steps:
        detail = f"{candidate.id} {lane} lane: more coverage is needed; no calibrated power map is available to size it"
    else:
        detail = f"{candidate.id} {lane} lane: more coverage is needed; no tested step reaches calibrated power {bundle.contradict_power:g}"
    power_new: Optional[float] = None
    plans: list[tuple[str, float]] = []
    if lane == "allelic" and row.depth is not None:
        plans = [
            (f"{candidate.id} allelic lane: at least {depth} reads at the variant site", binom_power_lower(depth, config.allelic_alt_fraction, a_test)[1])
            for depth in config.depth_ladder
            if depth > row.depth
        ]
    elif lane == "expression" and row.mu is not None and row.phi is not None and candidate.expected_fc is not None and row.mu > 0.0:
        plans = [
            (
                f"{candidate.id} expression lane: about {multiplier} times the expected count at the gene",
                nb_power_lower(row.mu * multiplier, candidate.expected_fc, row.phi, a_test)[1],
            )
            for multiplier in config.mu_multipliers
        ]
    for text, power in plans:
        lower = calibration.power_cal_lo(power)
        if lower is not None and lower >= bundle.contradict_power:
            detail, power_new = text, power
            break
    eig: Optional[float] = None
    cell = item.assessment.cell
    if power_new is not None and cell is not None and item.assessment.counts_available:
        eig = expected_information_gain(posterior, nota_posterior, candidate.id, (cell.xs / cell.ns) * power_new, cell.xf / cell.nf)
    return NextEvidence(
        kind=kind,
        target_ranks=[prior_rank],
        detail=detail,
        power_model=None if power_new is None else round(power_new, 4),
        eig_bits=None if eig is None else round(eig, 4),
    )


def _skipped_evidence(candidates: Sequence[Candidate], prior_rank: Mapping[str, int]) -> list[NextEvidence]:
    """With no omics data the step ends SKIPPED and emits next evidence only (S07 section 2)."""
    entries = []
    for candidate in candidates:
        lanes = {lane for lane in ("expression", "allelic", "splicing", "protein") if signature_status(candidate.mechanism, lane) == "expected"}
        if lanes & {"expression", "allelic", "splicing"}:
            entries.append(
                NextEvidence(
                    kind="alternative_tissue_rna",
                    target_ranks=[prior_rank[candidate.id]],
                    detail=f"{candidate.id}: no RNA lane was supplied; RNA from a tissue in which {candidate.gene_symbol} is expressed would test it",
                )
            )
        if "protein" in lanes:
            entries.append(
                NextEvidence(
                    kind="proteomics",
                    target_ranks=[prior_rank[candidate.id]],
                    detail=f"{candidate.id}: no protein lane was supplied; a proteomic readout of {candidate.gene_symbol} would test it",
                )
            )
    return entries


def run_s07(
    bundle: S07Input,
    calibration: Optional[CalibrationTable] = None,
    *,
    sample: Optional[SampleDescriptor] = None,
    methylation: Optional[Mapping[str, Mapping[str, Any]]] = None,
    long_read_evidence: Optional[Sequence[Mapping[str, Any]]] = None,
    config: Optional[EngineConfig] = None,
) -> S07Output:
    """Run S07 on one validated bundle and return the output. `methylation` maps a candidate id to a 7d lane verdict (see `methylation.run_7d`)."""
    config = config or EngineConfig()
    calibration = calibration or CalibrationTable.empty()
    from .methylation import lane_verdict_from_7d  # local import: methylation imports the output models only

    candidates = {candidate.id: candidate for candidate in bundle.candidates}
    priors = {candidate.id: candidate.prior for candidate in bundle.candidates}
    prior_rank = rank_order(priors)
    k = bundle.k_tests
    a_test = bundle.alpha / k if k else bundle.alpha
    state = _State(verdicts={cid: [] for cid in candidates})
    methylation = dict(methylation or {})
    refused = bundle.assay_date > bundle.knowledge_asof

    if refused:
        cause = (
            f"the assay date {bundle.assay_date.isoformat()} is after the as-of date {bundle.knowledge_asof.isoformat()}; "
            "later data cannot have informed a case at that date"
        )
        message = fill(ASOF_FRAME, cause=cause, next_action="matched_reference_cohort")
        state.abstentions.append(
            AbstentionRecord(reason="input_out_of_domain", code=ASOF_CODE, detail=message, statistic={}, next_action="matched_reference_cohort")
        )
    else:
        for lane in bundle.lanes:
            if not lane.rows:
                continue
            gate = _lane_gate(bundle, lane, sample, config)
            if gate is not None:
                ids = sorted(row.candidate_id for row in lane.rows)
                state.lane_gates.append((lane.lane, gate, ids))
                state.abstentions.append(_gate_abstention(gate))
                for row in lane.rows:
                    candidate = candidates[row.candidate_id]
                    if has_any_signature(candidate.mechanism):
                        state.verdicts[row.candidate_id].append(_not_testable(lane.lane, "lane stopped before testing: " + gate.code, code=gate.code))
                        state.stopped_rows += 1
                continue
            state.pins.add(pin_id(lane))
            for row in lane.rows:
                candidate = candidates[row.candidate_id]
                if not has_any_signature(candidate.mechanism):
                    continue
                result = _evaluate_row(bundle, candidate, lane, row, k, a_test, calibration, config)
                state.verdicts[row.candidate_id].append(result.verdict)
                if result.stopped:
                    state.stopped_rows += 1
                if result.verdict.outcome != "not_testable":
                    state.evidence_rows += 1
                if result.abstention is not None:
                    state.abstentions.append(result.abstention)
                if result.coverage is not None:
                    state.coverage.append(result.coverage)
        for candidate in bundle.candidates:
            if k and not has_any_signature(candidate.mechanism):
                state.verdicts[candidate.id].append(_not_testable("all", NO_SIGNATURE_REASON.format(mechanism=candidate.mechanism)))
        for cid, record in sorted(methylation.items()):
            if cid not in candidates:
                continue
            verdict, abstention = lane_verdict_from_7d(record)
            state.verdicts[cid].append(verdict)
            if verdict.outcome == "not_testable":
                state.stopped_rows += 1
            else:
                state.evidence_rows += 1
            if abstention is not None:
                state.abstentions.append(abstention)

    combos = {cid: combine_lanes(state.verdicts[cid], bundle.lr_cap) for cid in candidates}
    posterior, nota_posterior = update_posterior(priors, bundle.nota_prior, {cid: combo.lr for cid, combo in combos.items()})
    posterior_rank = rank_order(posterior)

    has_input = (k > 0 or bool(methylation)) and not refused
    if refused:
        verdict_word = "abstained"
    elif not has_input:
        verdict_word = "skipped"
    elif state.evidence_rows == 0:
        verdict_word = "abstained"
    elif state.stopped_rows:
        verdict_word = "partial"
    else:
        verdict_word = "complete"

    evidence: list[NextEvidence] = []
    for item in state.coverage:
        evidence.append(_coverage_entry(item, bundle, calibration, a_test, config, prior_rank[item.candidate.id], posterior, nota_posterior))
    for lane_name, gate, ids in state.lane_gates:
        kind = "dna_rna_sample_check" if gate.code == SWAP_CODE else "matched_reference_cohort"
        evidence.append(NextEvidence(kind=kind, target_ranks=sorted({prior_rank[cid] for cid in ids}), detail=f"{lane_name} lane: {gate.cause}"))
    if verdict_word == "skipped":
        evidence.extend(_skipped_evidence(bundle.candidates, prior_rank))
    evidence.sort(key=lambda entry: (entry.eig_bits is None, -(entry.eig_bits or 0.0), entry.target_ranks, entry.kind, entry.detail))

    strongest = None
    for cid in candidates:
        for verdict in state.verdicts[cid]:
            if verdict.outcome == "no_hit" and verdict.label in ("contradicted", "weakly_against") and verdict.calibrated and verdict.cell_id:
                if strongest is None or verdict.lr < strongest.lr:
                    strongest = verdict
    if strongest is not None:
        cell = calibration.cell(strongest.cell_id or "")
        ledger = RiskLedger(
            guarantee="cell", stratum=strongest.cell_id, n_cal=None if cell is None else cell.ns, down_rank_risk_upper=round(1.0 - (strongest.s_lo or 0.0), 4)
        )
    else:
        ledger = RiskLedger(guarantee="none")

    out_candidates = []
    for candidate in bundle.candidates:
        combo = combos[candidate.id]
        out_candidates.append(
            CandidateVerdict(
                id=candidate.id,
                gene_symbol=candidate.gene_symbol,
                mechanism=candidate.mechanism,
                prior=candidate.prior,
                lr_pos=combo.lr_pos,
                lr_neg=combo.lr_neg,
                lr=combo.lr,
                strength=combo.strength,
                posterior=round(posterior[candidate.id], 4),
                label=combo.label,
                prior_rank=prior_rank[candidate.id],
                posterior_rank=posterior_rank[candidate.id],
                lanes=state.verdicts[candidate.id],
            )
        )
    return S07Output(
        case_id=bundle.case_id,
        knowledge_asof=bundle.knowledge_asof,
        verdict=verdict_word,
        k_tests=k,
        calibration_version=calibration.version,
        candidates=out_candidates,
        nota_prior=bundle.nota_prior,
        nota_posterior=round(nota_posterior, 4),
        abstentions=state.abstentions,
        next_evidence=evidence,
        pins=sorted(state.pins),
        risk_ledger=ledger,
        long_read_evidence=[dict(item) for item in (long_read_evidence or [])],
    )


__all__ = ["EngineConfig", "run_s07", "pin_id", "POWER_CODE", "SWAP_CODE", "REF_CODE", "ASOF_CODE"]
