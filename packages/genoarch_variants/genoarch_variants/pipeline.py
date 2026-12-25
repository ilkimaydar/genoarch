"""The S02 stage: variant text in, `S02Report` (egress-safe) and `VariantSet` (memory only) out (S02 sections 2, 4 and 5).

Order of work: parse; build from the header contig lengths (genoarch_interop); build from content with the exact test against the probe panel; decide the build
(conflict, undetermined or CHM13 abstain, nothing is passed on); check that the pinned reference was made for that build; split, normalise and give
every record one
disposition with reason codes; QC per sample with conformal p-values and Holm; sex, trio and relatedness; tier and verdict; canonical JSON, the genoarch_schema
`StageResult`, the egress screen and the provenance events. A technical failure abstains; a biological signal is a finding and never gates.

Deterministic: the clock and the run id are arguments (`at`, `run_id`). No network.
"""

from __future__ import annotations

import io
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional, Union

from genoarch_interop.contigs import build_from_lengths, normalise_contig
from genoarch_prov import ProvenanceLog
from genoarch_schema import DeterminismClass, PinRef, StageResult, canonical_json, hmac_sha256_hex, make_stage_result, sha256_hex

from . import provenance
from .abstain import make_abstention, to_stage_abstention
from .build_check import PanelHit, conflict_counts, decide_build, test_builds
from .egress import EgressOutcome, assert_egress_safe
from .family import check_relationships, permits_for, resolve_pedigree, sex_report
from .fingerprint import HeaderClassifier, PipelineDeclared, PipelineFingerprint, build_fingerprint
from .models import (
    AbstentionRecord,
    BuildReport,
    Counts,
    Declared,
    Degraded,
    Egress,
    Finding,
    QcRow,
    QcThresholds,
    RecordQcSummary,
    ResourceRow,
    RiskLedger,
    S02Report,
    SexReport,
    VariantSet,
)
from .normalise import DROPPED, FLAGGED, KEPT, normalise_records
from .qc import TECHNICAL, QcReference, findings_from_rows, qc_rows_for_sample, tier_of_rows, worst_tier
from .reference import ResourceBundle
from .vcf import ParsedVcf, VcfFormatError, parse_vcf

STAGE_VERSION = "0.1.0"
STAGE_TOKEN = "variant_ingest_qc"
TECHNICAL_TEXT = "{k} of the 5 technical checks lie outside their reference range for the stratum, so analysis stopped."


@dataclass(frozen=True)
class S02Run:
    """Everything one run produces. `variant_set` is None when the run abstained: no variants are passed on (S02 section 5)."""

    report: S02Report
    report_json: str
    result: StageResult
    variant_set: Optional[VariantSet]
    egress: EgressOutcome
    fingerprint: Optional[PipelineFingerprint] = None


def thresholds_hash(th: QcThresholds) -> str:
    """Hash of the threshold values, so a run records which numbers it used."""
    return sha256_hex(th.model_dump(mode="json"))


def _empty_report(
    th: QcThresholds,
    declared: Declared,
    bundle: ResourceBundle,
    abstentions: list[AbstentionRecord],
    build: Optional[BuildReport] = None,
    synthetic: Optional[bool] = None,
    counts: Optional[Counts] = None,
) -> S02Report:
    return S02Report(
        synthetic=synthetic,
        verdict="abstained",
        qc_tier=None,
        build=build or BuildReport(declared=declared.build),
        assay=declared.assay,
        counts=counts or Counts(),
        sex=SexReport(declared=declared.sex, state="unassessable"),
        abstentions=abstentions,
        permits={},
        risk_ledger=RiskLedger(),
        degraded=list(bundle.degraded),
    )


def _lines_of(source: Union[str, Iterable[str]]) -> list[str]:
    if isinstance(source, str):
        return source.splitlines()
    if isinstance(source, io.IOBase):
        return [line.rstrip("\r\n") for line in source]
    return [line.rstrip("\r\n") for line in source]


def run_s02(
    source: Union[str, Iterable[str]],
    *,
    at: str,
    run_id: str,
    declared: Optional[Declared] = None,
    pipeline_declared: Optional[PipelineDeclared] = None,
    thresholds: Optional[QcThresholds] = None,
    bundle: Optional[ResourceBundle] = None,
    log: Optional[ProvenanceLog] = None,
    allele_freq: Optional[Callable[[str], Optional[float]]] = None,
    hmac_key: Optional[bytes] = None,
    governance_record: Optional[dict[str, Any]] = None,
    now: Optional[datetime] = None,
    require_synthetic_marker: bool = True,
) -> S02Run:
    """Run Step 2 on variant text. `at` is the UTC time stamp for events and resource rows; `hmac_key` (at least 16 bytes) keys the input digest and
    the contig-set id;
    `governance_record`, when given, sends the report through the governance and privacy gates before it is returned (a refusal raises `EgressViolation`)."""
    th = thresholds or QcThresholds()
    declared = declared or Declared()
    bundle = bundle or ResourceBundle()
    params_hash = thresholds_hash(th)
    lines = _lines_of(source)
    if log is not None:
        provenance.start_event(log, run_id=run_id, at=at, params_hash=params_hash)

    classifier = HeaderClassifier()
    abstentions: list[AbstentionRecord] = []
    parsed: Optional[ParsedVcf] = None
    forbidden: list[str] = []
    try:
        parsed = parse_vcf(lines, require_synthetic_marker=require_synthetic_marker, header_hook=classifier.feed)
    except VcfFormatError as exc:
        abstentions.append(make_abstention("FILE_UNREADABLE", reason=exc.reason))
        return _finish(
            _empty_report(th, declared, bundle, abstentions),
            None,
            None,
            th,
            bundle,
            declared,
            log,
            run_id,
            at,
            params_hash,
            hmac_key,
            lines,
            governance_record,
            now,
            forbidden,
        )
    forbidden = list(parsed.sample_map.values())
    fingerprint = build_fingerprint(
        classifier,
        parsed,
        declared,
        pipeline_declared,
        hmac_key=hmac_key,
        read_support_min=th.read_support_min,
        read_support_min_calls=th.read_support_min_calls,
    )

    # --- build ---------------------------------------------------------------------------------------------------------------------------------
    header_build, evidence_kind = build_from_lengths(parsed.contigs)
    if evidence_kind == "conflict":
        abstentions.append(make_abstention("FILE_UNREADABLE", reason="the contig lengths in the header belong to more than one build"))
        return _finish(
            _empty_report(th, declared, bundle, abstentions, synthetic=parsed.synthetic or None),
            None,
            fingerprint,
            th,
            bundle,
            declared,
            log,
            run_id,
            at,
            params_hash,
            hmac_key,
            lines,
            governance_record,
            now,
            forbidden,
        )
    if evidence_kind == "unsupported":
        header_build = "CHM13"
    hits: list[PanelHit] = []
    for record in parsed.variant_records:
        contig = normalise_contig(record.chrom)
        if contig is not None and not record.malformed and record.ref:
            hits.append(PanelHit(contig=contig, pos=record.pos, ref_first_base=record.ref[0].upper()))
    test = test_builds(hits, bundle.panel.sites, th) if bundle.panel is not None else None
    decision = decide_build(test, header_build=header_build, declared_build=declared.build)
    synthetic = parsed.synthetic or None
    if decision.outcome == "conflict":
        evidence = decision.report.evidence
        declared_label = decision.report.declared or ""
        m, n, m2, n2 = conflict_counts(evidence, decision.detected or "", declared_label)
        abstentions.append(make_abstention("BUILD_CONFLICT", declared=declared_label, detected=decision.detected, m=m, n=n, m2=m2, n2=n2))
    elif decision.outcome in ("undetermined", "unsupported"):
        evidence = decision.report.evidence
        n_best = max((e.hits for e in evidence.values()), default=0)
        n_min = decision.report.design.n_min if decision.report.design else 0
        abstentions.append(make_abstention("BUILD_UNDETERMINED", reason=decision.reason, n_min=n_min, hits=n_best))
    if abstentions:
        return _finish(
            _empty_report(th, declared, bundle, abstentions, build=decision.report, synthetic=synthetic, counts=Counts()),
            None,
            fingerprint,
            th,
            bundle,
            declared,
            log,
            run_id,
            at,
            params_hash,
            hmac_key,
            lines,
            governance_record,
            now,
            forbidden,
        )

    build = decision.report.determined
    capped = decision.outcome == "declared_unverified" or bool(bundle.degraded)
    if fingerprint.state == "absent":  # SB1 section 5: scoped abstention, not a block (owner decision SB1-D2 default)
        abstentions.append(make_abstention("PIPELINE_UNDECLARED"))
        capped = True
    degraded = list(bundle.degraded)
    reference = bundle.reference
    if reference is not None and bundle.reference_build and bundle.reference_build != build:
        degraded.append(
            Degraded(
                code="REFERENCE_BUILD_MISMATCH",
                text="The pinned reference slices were made for another build than the one determined, so they were not used; the tier is capped at B.",
            )
        )
        reference, capped = None, True
    if bundle.reference is None and not any(d.code.startswith("REFERENCE_") for d in degraded):
        degraded.append(
            Degraded(
                code="REFERENCE_NOT_SUPPLIED",
                text="No pinned reference slices were supplied, so records that could slide left were only left-trimmed; the tier is capped at B.",
            )
        )
        capped = True

    # --- normalise and record QC ---------------------------------------------------------------------------------------------------------------
    norm = normalise_records(parsed, build=build, reference=reference, th=th)
    kept_or_flagged = norm.variants

    # --- sample QC --------------------------------------------------------------------------------------------------------------------------------
    qc_reference = QcReference.from_text(bundle.qc_reference_text) if bundle.qc_reference_text else None
    caller = fingerprint.caller_family
    stratum = f"{declared.assay or 'unknown'}|unassigned|{caller}"
    multi = len(parsed.sample_map) > 1
    attested = declared.lab_qc.contamination if declared.lab_qc else None
    rows: list[QcRow] = []
    tiers: list[Optional[str]] = []
    findings: list[Finding] = []
    for sample in parsed.sample_map:
        sample_rows = qc_rows_for_sample(
            kept_or_flagged, sample, stratum=stratum, reference=qc_reference, th=th, multi=multi, attested_contamination=attested if sample == "S1" else None
        )
        rows.extend(sample_rows)
        tiers.append(tier_of_rows(sample_rows, build_verified=decision.report.verified, capped=capped))
        findings.extend(findings_from_rows(sample_rows))
    if not parsed.sample_map:
        tiers.append("B")

    # --- sex, trio ---------------------------------------------------------------------------------------------------------------------------------
    sex, sex_findings = (
        sex_report(kept_or_flagged, "S1", declared=declared.sex, build=build, th=th, allele_freq=allele_freq)
        if parsed.sample_map
        else (SexReport(declared=declared.sex), [])
    )
    findings.extend(sex_findings)
    triples = resolve_pedigree(declared, parsed.sample_map)
    relatedness, identity_detail = check_relationships(kept_or_flagged, triples, th)
    if identity_detail:
        abstentions.append(make_abstention("IDENTITY_FAILURE", detail=identity_detail))

    # --- verdict -------------------------------------------------------------------------------------------------------------------------------------
    verdict = "pass"
    contamination_row = next((r for r in rows if r.metric == "contamination" and r.state == "flagged"), None)
    if contamination_row is not None and contamination_row.value is not None:
        abstentions.append(make_abstention("CONTAMINATION", x=round(contamination_row.value * 100, 2), cut=round(th.contamination_cutoff * 100, 2)))
        verdict = "abstained"
    tier = worst_tier(tiers)
    if tier is None and verdict == "pass":
        k = max(sum(1 for r in rows if r.metric in TECHNICAL and r.state == "flagged"), 2)
        abstentions.append(AbstentionRecord(code="QC_FAILED", message=TECHNICAL_TEXT.format(k=k) + " Nothing was sent off your device.", resolves_with=[]))
        verdict = "abstained"
    if verdict == "abstained":
        tier = None

    referenced = [r for r in rows if r.p is not None]
    ledger = RiskLedger(
        alpha_spent=th.alpha_qc if referenced else 0.0,
        guarantee="stratum" if referenced else "none",
        stratum=f"{tier}|{stratum}" if referenced and tier else None,
        n_cal=min(r.n_ref for r in referenced if r.n_ref is not None) if referenced else None,
    )
    if verdict == "abstained":
        ledger = RiskLedger()
    permits = permits_for(
        verdict_pass=verdict == "pass",
        trio_states=[r.state for r in relatedness],
        denovo_limited=fingerprint.consequences["denovo_permit"] == "limited" and bool(triples),
        has_trio=bool(triples),
    )
    disposition = norm.disposition_counts()
    summary = RecordQcSummary(
        thresholds_name=th.name,
        thresholds_version=th.version,
        thresholds_hash=params_hash,
        kept=disposition[KEPT],
        flagged=disposition[FLAGGED],
        dropped=disposition[DROPPED],
        by_reason=dict(sorted(norm.reasons.items())),
    )
    resources = [ResourceRow(name=p.name, version=p.version, released=p.released, sha256=p.sha256, retrieved_utc=at) for p in bundle.pins]
    report = S02Report(
        synthetic=synthetic,
        verdict=verdict,
        qc_tier=tier,
        build=decision.report,
        assay=declared.assay,
        counts=norm.counts,
        sex=sex,
        qc=rows,
        findings=findings,
        permits=permits.model_dump() if verdict == "pass" else {},
        relatedness=relatedness,
        abstentions=abstentions,
        resources=resources,
        risk_ledger=ledger,
        egress=Egress(),
        record_qc=summary,
        degraded=degraded,
        pipeline=fingerprint.model_dump(mode="json", by_alias=True),
    )
    variant_set: Optional[VariantSet] = None
    if verdict == "pass":
        variant_set = VariantSet(build=build, variants=list(kept_or_flagged), dropped=dict(norm.dropped), sample_map=dict(parsed.sample_map))
    return _finish(report, variant_set, fingerprint, th, bundle, declared, log, run_id, at, params_hash, hmac_key, lines, governance_record, now, forbidden)


def _finish(
    report: S02Report,
    variant_set: Optional[VariantSet],
    fingerprint: Optional[PipelineFingerprint],
    th: QcThresholds,
    bundle: ResourceBundle,
    declared: Declared,
    log: Optional[ProvenanceLog],
    run_id: str,
    at: str,
    params_hash: str,
    hmac_key: Optional[bytes],
    lines: list[str],
    governance_record: Optional[dict[str, Any]],
    now: Optional[datetime],
    forbidden: list[str],
) -> S02Run:
    """Canonical JSON, the StageResult, the egress screen, then the provenance events (in that order, so an unsafe report writes no `report_emitted`)."""
    payload = report.model_dump(mode="json", exclude_none=False)
    report_json = canonical_json(payload)
    outcome = (
        assert_egress_safe(payload, forbidden=forbidden, governance_record=governance_record, now=now)
        if governance_record is not None
        else _lint_only(payload, forbidden)
    )
    input_digest = hmac_sha256_hex({"lines": lines}, hmac_key) if hmac_key is not None else None
    stage_input = {
        "thresholds_hash": params_hash,
        "declared_build": declared.build,
        "declared_assay": declared.assay,
        "pedigree_rows": len(declared.pedigree),
        "input_digest": input_digest,
    }
    pins = [
        PinRef(
            pin_id=i,
            resource_id=p.resource_id.lower(),
            version_label=p.version[:64] or "unknown",
            published_at=p.released,
            date_quality="release" if p.released else None,
            sha256=p.sha256,
        )
        for i, p in enumerate(bundle.pins, start=1)
    ]
    if report.verdict == "pass":
        result = make_stage_result(STAGE_TOKEN, STAGE_VERSION, stage_input, DeterminismClass.EXACT, payload=payload, provenance=pins, key=hmac_key)
    else:
        first = report.abstentions[0]
        result = make_stage_result(
            STAGE_TOKEN,
            STAGE_VERSION,
            stage_input,
            DeterminismClass.EXACT,
            abstention=to_stage_abstention(first) if first.code in _KNOWN else _generic(first),
            provenance=pins,
            key=hmac_key,
        )
    if log is not None:
        provenance.finish_events(
            log,
            run_id=run_id,
            at=at,
            params_hash=params_hash,
            output_hash=sha256_hex(payload),
            verdict=report.verdict,
            qc_tier=report.qc_tier,
            abstention_codes=[a.code for a in report.abstentions],
            record_counts=(
                report.record_qc.model_dump(mode="json", exclude={"thresholds_name", "thresholds_version", "thresholds_hash"}) if report.record_qc else {}
            ),
            used=[{"resource": p.resource_id, "version": p.version, "sha256": p.sha256} for p in bundle.pins],
        )
    return S02Run(report=report, report_json=report_json, result=result, variant_set=variant_set, egress=outcome, fingerprint=fingerprint)


def _lint_only(payload: dict[str, Any], forbidden: list[str]) -> EgressOutcome:
    from .egress import screen_report

    outcome = screen_report(payload, forbidden=forbidden)
    if not outcome.ok:
        from .egress import EgressViolation

        raise EgressViolation("; ".join(outcome.problems))
    return outcome


_KNOWN = frozenset({"FILE_UNREADABLE", "BUILD_UNDETERMINED", "BUILD_CONFLICT", "LIFT_FAILURE", "CONTAMINATION", "IDENTITY_FAILURE"})


def _generic(record: AbstentionRecord):
    """QC_FAILED has no A10 reason in the notes; `below_threshold` is the nearest (this package's pick, UNVERIFIED)."""
    from genoarch_schema import Abstention, AbstentionReason

    return Abstention(reason=AbstentionReason.BELOW_THRESHOLD, detail=record.message.split(". ")[0][:300], code=record.code)


__all__ = ["S02Run", "run_s02", "thresholds_hash"]
