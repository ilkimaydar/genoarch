"""Sub-step 7d: methylation episignature matching against an injected signature registry (SB6 sections 2, 4 and 5; research use only).

The registry is injected (versioned JSON in the product, SYNTHETIC tables in the tests and the example). The researcher's classifier runs at the
researcher's site and only rows reach this module: no beta values, no reads, no array files (a row with any other field refuses the whole
bundle, SB6 section 7). The module never reads a registry from the network.

Method (SB6 section 4). (1) Signatures for the candidate gene with `published_at` on or before the as-of date; none gives `NOSIG`. (2) Gates in a
fixed order, the first failure stops: scope, row present, tissue, platform, classifier version, reference controls, QC attestation, then an
inconclusive call. (3) s_lo is the one-sided 90% Clopper-Pearson lower bound on the validated sensitivity and f_hi the upper bound on the false-match
rate in the validation controls. A match gives LR+ = s_lo / f_hi, capped at 18.7 in a calibrated cell and at 4.3 otherwise. A non-match counts only
in a calibrated cell: LR- = (1 - s_lo) / (1 - f_hi) floored at 1 / 18.7; `contradicted` when s_lo >= 0.8 and LR- <= 0.48, `weakly_against` when
s_lo is 0.5 to 0.8 and LR- <= 0.48, `POWER` abstention when s_lo < 0.5. (4) A shared signature gives every listed gene the same LR with
`discriminates_gene` false.

A cell (signature x platform x tissue) is calibrated when the release flag is on and both the sensitivity and the control counts reach 30 (SB6
section 5). At release the flag is off (no machine-readable per-signature counts exist, SB6 section 5), so 7d corroborates and never down-ranks.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .messages import RESOLVES_7D, render_7d
from .models import Label, Mechanism, Symbol, Token, parse_model
from .outputs import AbstentionRecord, LaneVerdict
from .rules import (
    CONTRADICT_POWER,
    GATE_POWER,
    LR_CAP,
    N_MIN,
    SUPPORTING_AGAINST_ODDS,
    SUPPORTING_FOR_ODDS,
    V1_CAP,
    strength_sb6_negative,
    strength_sb6_positive,
)
from .stats import cp_lower, cp_upper

_ABSTENTION_REASON = {  # UNVERIFIED mapping of the SB6 codes onto the A10 abstention reasons
    "NOSIG": "no_evidence_found",
    "ROW": "no_evidence_found",
    "POWER": "below_threshold",
    "UNCAL": "below_threshold",
    "INCONC": "below_threshold",
    "SCOPE": "input_out_of_domain",
    "TISSUE": "input_out_of_domain",
    "PLATFORM": "input_out_of_domain",
    "VERSION": "input_out_of_domain",
    "REF": "input_out_of_domain",
    "QC": "input_out_of_domain",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Signature(_Strict):
    """SB6 section 2 `Signature`. The SYNTHETIC example registry names the source `source`; the contract names it `source_doi` (a listed conflict)."""

    signature_id: Token
    disorder_id: Token
    genes: Annotated[list[Symbol], Field(min_length=1)]
    shared: bool
    mechanisms: Annotated[list[Mechanism], Field(min_length=1)]
    tissues: Annotated[list[Label], Field(min_length=1)]
    platforms: Annotated[list[Label], Field(min_length=1)]
    classifier_versions: Annotated[list[Label], Field(min_length=1)]
    min_controls: Annotated[int, Field(ge=0)]
    sens_k: Annotated[int, Field(ge=0)]
    sens_n: Annotated[int, Field(ge=1)]
    fp_k: Annotated[int, Field(ge=0)]
    controls_n: Annotated[int, Field(ge=1)]
    source_doi: Optional[Annotated[str, Field(pattern=r"^10\.[0-9]{4,9}/[^\s]{1,100}$")]] = None
    source: Optional[Label] = None
    published_at: date
    series: Optional[Literal["defining", "independent"]] = None  # SB6-02 adds it to the contract

    @model_validator(mode="after")
    def _consistent(self) -> "Signature":
        if self.sens_k > self.sens_n or self.fp_k > self.controls_n:
            raise ValueError("a count exceeds its total")
        if self.source_doi is None and self.source is None:
            raise ValueError("a signature needs a source")
        return self


class SignatureRegistry(_Strict):
    registry_version: Label
    signatures: list[Signature]

    @model_validator(mode="after")
    def _unique_ids(self) -> "SignatureRegistry":
        ids = [signature.signature_id for signature in self.signatures]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate signature ids")
        return self


class RegistryError(ValueError):
    """The registry loader refuses an entry (SB6 section 7: two signatures that can pass every gate for one gene are refused until SB6-06 defines merging)."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code


class MethylCandidate(_Strict):
    id: Token
    gene_symbol: Symbol
    mechanism: Mechanism


class MethylRow(_Strict):
    """SB6 section 2 `MethylRow`: one per signature the researcher's classifier ran; no beta values, no reads. `score` is shown, never used."""

    signature_id: Token
    classifier: Label
    reference_id: Optional[Token] = None
    platform: Label
    tissue: Label
    call: Literal["match", "no_match", "inconclusive"]
    score: Optional[Annotated[float, Field(allow_inf_nan=False)]] = None
    n_reference_controls: Annotated[int, Field(ge=0)]
    qc_pass: bool
    sex_concordant: bool


class Methylation7dCase(_Strict):
    case_id: Token
    knowledge_asof: date
    assay_date: date
    candidates: list[MethylCandidate]
    rows: list[MethylRow]

    @model_validator(mode="after")
    def _unique(self) -> "Methylation7dCase":
        ids = [candidate.id for candidate in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate candidate ids")
        names = [row.signature_id for row in self.rows]
        if len(names) != len(set(names)):
            raise ValueError("two rows for one signature")
        return self


class AsOfRefused(ValueError):
    """The assay date is after the as-of date: refused as `input_out_of_domain` (SB6 section 6)."""

    reason = "input_out_of_domain"


def load_registry(raw: Mapping[str, Any], *, allow_synthetic_header: bool = False) -> SignatureRegistry:
    """Validate a registry (strict fields, real dates, consistent counts) and refuse an ambiguous one (SB6-02: DOI shape, dates, ambiguity)."""
    registry = parse_model(SignatureRegistry, raw, allow_synthetic_header=allow_synthetic_header)
    signatures = registry.signatures
    for position, first in enumerate(signatures):
        for second in signatures[position + 1 :]:
            if set(first.genes) & set(second.genes) and all(
                set(getattr(first, field)) & set(getattr(second, field)) for field in ("mechanisms", "tissues", "platforms", "classifier_versions")
            ):
                raise RegistryError("AMBIGUOUS", f"{first.signature_id} and {second.signature_id} can pass every gate for one gene")
    return registry


def load_case(raw: Mapping[str, Any], *, allow_synthetic_header: bool = False) -> Methylation7dCase:
    """Validate a 7d case; any extra field (beta values, array file names) refuses the whole bundle (`S07-BUNDLE-INVALID`)."""
    return parse_model(Methylation7dCase, raw, allow_synthetic_header=allow_synthetic_header)


def run_7d(
    registry: SignatureRegistry, case: Methylation7dCase, *, calibration_release: bool, asof: Optional[date] = None, n_min: int = N_MIN
) -> list[dict[str, Any]]:
    """Match the uploaded rows against the registry for every candidate. `calibration_release` is the release flag of SB6 section 5.

    Returns one record per candidate in input order. Records hold `candidate_id`, `gene`, `lane`, `signature_id`, `outcome`, `lr`, `strength`, `label`,
    `calibrated`, `s_lo`, `f_hi`, `discriminates_gene`, `shared_with`, `code`, `resolves_with`, `message` and `cell_id`. Hit LRs are rounded to two
    decimals and no-hit LRs to three, as the SB6 example files print them. Raises `AsOfRefused` when the assay date is after the as-of date.
    """
    as_of = asof or case.knowledge_asof
    if case.assay_date > as_of:
        raise AsOfRefused("assay_date after the as-of date: input_out_of_domain")
    rows = {row.signature_id: row for row in case.rows}
    records: list[dict[str, Any]] = []
    for candidate in case.candidates:
        gene, mechanism = candidate.gene_symbol, candidate.mechanism
        record: dict[str, Any] = {
            "candidate_id": candidate.id,
            "gene": gene,
            "lane": "methylation",
            "signature_id": None,
            "outcome": "not_testable",
            "lr": 1.0,
            "strength": "none",
            "label": "uninformative",
            "calibrated": False,
            "s_lo": None,
            "f_hi": None,
            "discriminates_gene": None,
            "shared_with": [],
            "code": None,
            "resolves_with": None,
            "message": None,
            "cell_id": None,
        }

        def stop(code: str, **fields: Any) -> dict[str, Any]:
            record.update(code=code, resolves_with=RESOLVES_7D[code], message=render_7d(code, gene, **fields))
            return record

        known = [s for s in registry.signatures if gene in s.genes and s.published_at <= as_of]
        if not known:
            records.append(stop("NOSIG", registry=registry.registry_version, asof=as_of.isoformat()))
            continue
        in_scope = [s for s in known if mechanism in s.mechanisms]
        if not in_scope:
            record["signature_id"] = known[0].signature_id
            records.append(stop("SCOPE", signature=known[0].signature_id, scope=", ".join(known[0].mechanisms), mechanism=mechanism))
            continue
        with_row = [s for s in in_scope if s.signature_id in rows]
        if not with_row:
            record["signature_id"] = in_scope[0].signature_id
            records.append(stop("ROW", signature=in_scope[0].signature_id))
            continue
        signature, row = with_row[0], rows[with_row[0].signature_id]
        sid = signature.signature_id
        record["signature_id"] = sid
        record["cell_id"] = f"methyl|{sid}|{row.platform}|{row.tissue}"
        if row.tissue not in signature.tissues:
            records.append(stop("TISSUE", signature=sid, valid=", ".join(signature.tissues), actual=row.tissue))
            continue
        if row.platform not in signature.platforms:
            records.append(stop("PLATFORM", signature=sid, valid=", ".join(signature.platforms), actual=row.platform))
            continue
        if row.classifier not in signature.classifier_versions:
            records.append(stop("VERSION", signature=sid, actual=row.classifier))
            continue
        if row.n_reference_controls < signature.min_controls:
            records.append(stop("REF", actual=row.n_reference_controls, valid=signature.min_controls))
            continue
        if not (row.qc_pass and row.sex_concordant):
            records.append(stop("QC", signature=sid))
            continue
        if row.call == "inconclusive":
            records.append(stop("INCONC", signature=sid))
            continue
        s_lo = cp_lower(signature.sens_k, signature.sens_n)
        f_hi = cp_upper(signature.fp_k, signature.controls_n)
        calibrated = calibration_release and signature.sens_n >= n_min and signature.controls_n >= n_min
        record.update(
            calibrated=calibrated,
            s_lo=round(s_lo, 4),
            f_hi=round(f_hi, 4),
            discriminates_gene=not signature.shared,
            shared_with=[g for g in signature.genes if g != gene] if signature.shared else [],
        )
        if row.call == "match":
            lr = min(s_lo / f_hi, LR_CAP if calibrated else V1_CAP)
            record.update(
                outcome="hit", lr=round(lr, 2), strength=strength_sb6_positive(lr), label="corroborated" if lr >= SUPPORTING_FOR_ODDS else "uninformative"
            )
        elif not calibrated:
            record.update(outcome="no_hit")
            records.append(stop("UNCAL", signature=sid))
            continue
        elif s_lo < GATE_POWER:
            records.append(stop("POWER", signature=sid, actual=round(s_lo, 3), valid=GATE_POWER))
            continue
        else:
            lr = max((1.0 - s_lo) / (1.0 - f_hi), 1.0 / LR_CAP)
            if s_lo >= CONTRADICT_POWER and lr <= SUPPORTING_AGAINST_ODDS:
                label = "contradicted"
            elif lr <= SUPPORTING_AGAINST_ODDS:
                label = "weakly_against"
            else:
                label = "uninformative"
            record.update(outcome="no_hit", lr=round(lr, 3), strength=strength_sb6_negative(lr), label=label)
        records.append(record)
    return records


def lane_verdict_from_7d(record: Mapping[str, Any]) -> tuple[LaneVerdict, Optional[AbstentionRecord]]:
    """Convert one 7d record into the S07 per-lane verdict (the combiner hook of SB6 section 4, point 5) and, when it carries a code, an abstention."""
    code = record.get("code")
    verdict = LaneVerdict(
        lane="methylation",
        outcome=record["outcome"],
        p_adj=None,
        s_lo=record.get("s_lo"),
        f_hi=record.get("f_hi"),
        lr=float(record["lr"]),
        cell_id=record.get("cell_id"),
        calibrated=bool(record["calibrated"]),
        label=record["label"],
        lr_basis="cell" if record["outcome"] != "not_testable" else "none",
        code=None if code is None else f"S07D-ABSTAIN-{code}",
        reason=record.get("message"),
    )
    abstention = None
    if code is not None:
        statistic = {}
        if code == "POWER" and record.get("s_lo") is not None:
            statistic = {"s_lo": float(record["s_lo"]), "gate": GATE_POWER}
        abstention = AbstentionRecord(
            reason=_ABSTENTION_REASON[code],
            code=f"S07D-ABSTAIN-{code}",
            detail=str(record["message"]),
            statistic=statistic,
            next_action=str(record["resolves_with"]),
        )
    return verdict, abstention


def by_candidate(records: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """Index 7d records by candidate id, for the `methylation` argument of `run_s07`."""
    return {str(record["candidate_id"]): record for record in records}
