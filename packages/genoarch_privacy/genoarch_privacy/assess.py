"""`assess`: the single entry point (SF3 section 2).

One call takes a `PrivacyRequest` (a model or a plain mapping), runs the detectors on every text, applies the field policy, checks the recorded class
against what was found, scores the view against an injected corpus and returns a `PrivacyReport`. The call is a pure function of its arguments: no
clock, no randomness, no network, no file read (the label table and word lists are loaded once, as static data), and nothing from the request is stored
anywhere that outlives the call.

The report never says a payload is de-identified. It labels it `identifiable` or `reduced`; `reduced` means identifiers were removed and the score
against the named corpus cleared the case's limit, and it expires with that corpus (SF3 section 6).
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, Optional, Union

from pydantic import ValidationError

from . import messages
from ._types import safe_error_paths
from ._version import __version__
from .canonical_ import sha256_of
from .constants import (
    DATE_POLICY, DATE_POLICY_YEAR_ONLY, GENOME_WARNING, HASH_SCOPE, MAX_LADDER_LEVEL, MAX_TEXT_CHARS, RULES_SNAPSHOT, SCORED_PAYLOADS, TAU_DEFAULT,
)
from .corpus import CorpusIndex
from .data import Dictionaries
from .detect import DetectContext, build_context, detect_text, language_problem
from .fields import FieldPlan, Row, plan_fields, text_has_variant_string
from .labels import LabelTable
from .models import (
    Abstain, FieldAction, LabelTableStamp, PrivacyReport, PrivacyRequest, RedactedText, Resources, Risk, RulesSnapshot, Span,
)
from .redact import RedactionOptions, redact
from .rules import rules_manifest
from .scoring import Scoring, risk_score, score_view
from .temporal import temporal_manifest

NO_CORPUS_ID = "none"
ZERO_HASH = "0" * 64


@dataclass(frozen=True)
class AssessContext:
    """Static inputs of `assess`: detectors and their data, and the options that the specification leaves to the owner (SF3 section 10)."""

    detect: DetectContext
    rules_sha256: str
    date_policy: str = DATE_POLICY
    hash_scope: str = HASH_SCOPE
    max_ladder_level: str = MAX_LADDER_LEVEL
    day0: Optional[dt.date] = None


def make_context(
    table: Optional[LabelTable] = None, dictionaries: Optional[Dictionaries] = None, *, date_policy: str = DATE_POLICY, hash_scope: str = HASH_SCOPE,
    max_ladder_level: str = MAX_LADDER_LEVEL, day0: Optional[dt.date] = None,
) -> AssessContext:
    """A context over the given label table and dictionaries (the repository's own and the shipped ones when omitted)."""
    if date_policy not in ("year_only", "day_offset"):
        raise ValueError("date_policy is `year_only` or `day_offset`")
    if max_ladder_level not in ("g0", "g1", "g3"):
        raise ValueError("max_ladder_level is g0, g1 or g3 (g2 and g4 are not built)")
    detect = build_context(table, dictionaries)
    digest = sha256_of({"rules": rules_manifest(), "temporal": temporal_manifest(), "build": __version__})
    return AssessContext(detect, digest, date_policy, hash_scope, max_ladder_level, day0)


_DEFAULT: list = []


def default_context() -> AssessContext:
    """The context over the repository's label table, built on first use. It holds static word lists only, never request content."""
    if not _DEFAULT:
        _DEFAULT.append(make_context())
    return _DEFAULT[0]


def _stamp(table: LabelTable) -> LabelTableStamp:
    source = table.source
    return LabelTableStamp(
        kind=table.kind, sha256=table.sha256, source_file_sha256=source.get("file_sha256"), ontology_version=source.get("ontology_version"),
        annotation_release=source.get("annotation_release"),
    )


def _resources(ctx: AssessContext, corpus: Optional[CorpusIndex], governance_hash: str, record_version: int, year_only: bool, notices: list[str]) -> Resources:
    return Resources(
        detector_build=f"genoarch_privacy {__version__}",
        rules_sha256=ctx.rules_sha256,
        dictionaries_sha256=ctx.detect.dictionaries.sha256,
        label_table=_stamp(ctx.detect.table),
        ner="off",
        corpus_id=corpus.corpus_id if corpus else NO_CORPUS_ID,
        corpus_sha256=corpus.sha256 if corpus else None,
        corpus_date=corpus.corpus_date if corpus else None,
        rules_snapshot=RulesSnapshot(**RULES_SNAPSHOT),
        governance_hash=governance_hash,
        record_version=record_version,
        date_policy="year_only" if year_only else "day_offset",
        max_ladder_level=ctx.max_ladder_level,  # type: ignore[arg-type]
        hash_scope=ctx.hash_scope,  # type: ignore[arg-type]
        notices=notices,
    )


def _blocked(reason: str, ctx: AssessContext, corpus: Optional[CorpusIndex], *, governance_hash: str = ZERO_HASH, record_version: int = 1, tau: float = TAU_DEFAULT,
             effective: str = "C3", genomic: bool = False, notices: Optional[list[str]] = None) -> PrivacyReport:
    return PrivacyReport(
        risk=Risk(direct_residual=0, k_hat=None, public_match=False, genomic=genomic, score=1.0, tau=tau, corpus_id=corpus.corpus_id if corpus else NO_CORPUS_ID),
        effective_class=effective,  # type: ignore[arg-type]
        verdict="abstain",
        label="identifiable",
        abstain=Abstain(code="PRIV_BLOCKED", message=messages.blocked(reason), resolves_with=messages.RESOLVES_BLOCKED),
        resources=_resources(ctx, corpus, governance_hash, record_version, ctx.date_policy == DATE_POLICY_YEAR_ONLY, notices or []),
    )


def _invalid_report(error: ValidationError, ctx: AssessContext, corpus: Optional[CorpusIndex]) -> PrivacyReport:
    rules = sorted({m.group(0) for e in error.errors(include_input=False, include_url=False) for m in re.finditer(r"PR-[0-9]{2}", str(e.get("msg", "")))})
    where = rules or safe_error_paths(error, limit=5)
    notice = "the request was not valid, so its governance fields were not read; the report carries placeholder governance values"
    return _blocked("the request is not valid (" + ", ".join(where) + ")", ctx, corpus, notices=[notice])


def _contradictions(gov_class: str, free_text: bool, per_text: list[tuple[str, int]], identifier_fields: int) -> tuple[list[str], int]:
    """Contradiction strings and the number of identifiers behind them. A recorded class C0 or C1, or free_text false, cannot hold identifiers."""
    parts = [f"recorded {gov_class}"]
    if not free_text:
        parts.append("with contains.free_text false")
    head = " ".join(parts)
    out: list[str] = []
    total = 0
    if gov_class in ("C0", "C1") or not free_text:
        for text_id, count in per_text:
            if count:
                out.append(f"{head}; text {text_id} holds {count} identifier{'s' if count != 1 else ''}")
                total += count
    if gov_class in ("C0", "C1") and identifier_fields:
        out.append(f"recorded {gov_class}; fields hold {identifier_fields} identifier field{'s' if identifier_fields != 1 else ''}")
        total += identifier_fields
    return out, total


def _ladder_rows(rows: tuple[Row, ...], level: str) -> list[Row]:
    """The plan's rows with the ladder level's changes applied: g1 drops the gene, g3 also replaces terms by organ-system classes."""
    out: list[Row] = []
    for row in rows:
        gene_row = row.path.endswith("/gene") or row.path == "/phenopacket/interpretations"
        if level in ("g1", "g3") and gene_row and row.action in ("keep", "generalise"):
            row = Row(row.path, "drop", f"ladder {level}: drop the gene so that k_hat clears the limit")
        elif level == "g3" and row.path in ("/phenopacket/phenotypicFeatures", "/casespec/phenotype_terms") and row.action == "keep":
            row = Row(row.path, "generalise", "ladder g3: organ-system classes only")
        out.append(row)
    return out


def assess(request: Union[PrivacyRequest, Mapping], *, corpus: Optional[CorpusIndex] = None, context: Optional[AssessContext] = None) -> PrivacyReport:
    """Check one request and return its report. `corpus` is the injected reference set (None when none is loaded); `context` the detectors and options."""
    ctx = context or default_context()
    if isinstance(request, PrivacyRequest):
        req = request
    else:
        try:
            req = PrivacyRequest.model_validate(request)
        except ValidationError as error:
            return _invalid_report(error, ctx, corpus)
    gov, dest = req.gov, req.dest
    tau = gov.reid_tau
    outward = dest.step != "E0"
    year_only = ctx.date_policy == DATE_POLICY_YEAR_ONLY or dest.payload == "export"
    notices: list[str] = []
    originals = [(t.id, t.text) for t in req.texts]

    # 1. texts these detectors cannot read
    unscanned: list[str] = []
    reasons: list[str] = []
    for item in req.texts:
        if len(item.text) > MAX_TEXT_CHARS:
            reasons.append(f"text {item.id} is longer than {MAX_TEXT_CHARS} characters")
            unscanned.append(item.id)
        elif language_problem(item.text, item.lang) is not None:
            reasons.append(f"text {item.id} looks non-English or scanned")
            unscanned.append(item.id)
    scanned = [(tid, text) for tid, text in originals if tid not in unscanned]
    for tid in unscanned:
        notices.append(f"text {tid} was not scanned and is not in the output")

    # 2. detect and redact
    hits_by_text = {tid: detect_text(text, ctx.detect) for tid, text in scanned}
    options = RedactionOptions(day0=ctx.day0, year_only=year_only)
    redacted_pairs, final = redact(scanned, hits_by_text, options)
    spans = [Span(text_id=s.text_id, start=s.start, end=s.end, cls=s.cls, detector=s.detector, action=s.action) for s in final]  # type: ignore[arg-type]
    residual = sum(1 for s in final if s.action == "review")
    per_text = [(tid, sum(1 for s in final if s.text_id == tid and s.action in ("replace", "offset"))) for tid, _ in scanned]

    # 3. fields, class check, genomic flag
    plan: FieldPlan = plan_fields(req.fields, dest.payload)
    contradictions, n_ident = _contradictions(gov.data_class, gov.contains.free_text, per_text, plan.identifier_fields)
    effective = "C3" if contradictions else gov.data_class
    genomic = plan.genomic or gov.contains.genotype_data or dest.payload == "variants" or any(text_has_variant_string(text) for _tid, text in scanned)
    if genomic:
        notices.append(GENOME_WARNING)
    notices.extend(plan.notices)

    # 4. score
    view = plan.view
    has_text = any(text for _tid, text in originals)
    scorable = dest.payload in SCORED_PAYLOADS and bool(view.terms)
    scoring: Optional[Scoring] = None
    corpus_problem: Optional[str] = None
    if scorable and (outward or corpus is not None):
        if corpus is None:
            corpus_problem = "no reference set is loaded, so risk cannot be scored"
        elif req.as_of is not None and corpus.corpus_date > req.as_of:
            corpus_problem = f"reference set {corpus.corpus_id} is dated after the as-of date"
        else:
            scoring = score_view(corpus, view, tau, ctx.max_ladder_level)
    if dest.payload == "export" and has_text:
        notices.append("the free text of an export is not scored; only the structured view is")

    # 5. verdict
    abstain: Optional[Abstain] = None
    k_hat: Optional[int] = None
    public_flag = False
    rows = list(plan.rows)
    verdict = "pass"
    if outward:
        if reasons or corpus_problem:
            abstain = Abstain(code="PRIV_BLOCKED", message=messages.blocked("; ".join(reasons[:2]) or str(corpus_problem)), resolves_with=messages.RESOLVES_BLOCKED)
        elif residual:
            abstain = Abstain(
                code="PRIV_IDENTIFIERS_REMAIN", message=messages.identifiers_remain(residual, ["UNRESOLVED"]), resolves_with=messages.RESOLVES_IDENTIFIERS_REMAIN,
            )
        elif contradictions:
            abstain = Abstain(
                code="PRIV_CLASS_CONTRADICTION", message=messages.class_contradiction(gov.data_class, n_ident), resolves_with=messages.RESOLVES_CLASS_CONTRADICTION,
            )
        elif scoring is not None:
            g0 = scoring.at("g0")
            if scoring.public_match_id is not None:
                k_hat, public_flag = g0.k_hat, True
                abstain = Abstain(
                    code="PRIV_PUBLIC_MATCH", message=messages.public_match(scoring.public_match_id), resolves_with=messages.RESOLVES_PUBLIC_MATCH,
                )
            elif g0.k_hat == 0:
                k_hat = 0
                abstain = Abstain(
                    code="PRIV_PROFILE_UNCOVERED", message=messages.profile_uncovered(corpus.corpus_id),  # type: ignore[union-attr]
                    resolves_with=messages.resolves_uncovered(scoring.passing_level),
                )
            elif g0.k_hat < scoring.need:
                if scoring.passing_level is not None:
                    k_hat, verdict = g0.k_hat, "generalise"
                    rows = _ladder_rows(plan.rows, scoring.passing_level)
                else:
                    top = scoring.highest
                    k_hat = top.k_hat
                    abstain = Abstain(
                        code="PRIV_RISK_ABOVE_TAU", message=messages.risk_above_tau(top.k_hat, risk_score(top.k_hat), tau),
                        resolves_with=messages.resolves_risk_above_tau(None),
                    )
            else:
                k_hat = g0.k_hat
        if abstain is None and dest.payload in ("text", "export") and any(s.action in ("replace", "offset", "band") for s in final):
            verdict = "generalise"
    elif scoring is not None:
        k_hat = scoring.at("g0").k_hat
        public_flag = scoring.public_match_id is not None
    if abstain is not None:
        verdict = "abstain"
    label = "identifiable"
    if (
        outward and verdict == "pass" and scoring is not None and k_hat is not None and k_hat >= scoring.need and not public_flag and not residual
        and not contradictions and not (dest.payload == "export" and has_text)
    ):
        label = "reduced"
    return PrivacyReport(
        spans=spans,
        redacted=[RedactedText(text_id=tid, text=text) for tid, text in redacted_pairs],
        field_actions=[FieldAction(path=r.path, action=r.action, rule=r.rule) for r in rows],  # type: ignore[arg-type]
        risk=Risk(
            direct_residual=residual, k_hat=k_hat, public_match=public_flag, genomic=genomic, score=risk_score(k_hat), tau=tau,
            corpus_id=corpus.corpus_id if corpus else NO_CORPUS_ID,
        ),
        effective_class=effective,  # type: ignore[arg-type]
        contradictions=contradictions,
        verdict=verdict,  # type: ignore[arg-type]
        label=label,  # type: ignore[arg-type]
        abstain=abstain,
        resources=_resources(ctx, corpus, gov.governance_hash, gov.record_version, year_only, notices),
    )


def with_options(context: AssessContext, **changes: Any) -> AssessContext:
    """A copy of a context with some options changed (`date_policy`, `hash_scope`, `max_ladder_level`, `day0`)."""
    return replace(context, **changes)
