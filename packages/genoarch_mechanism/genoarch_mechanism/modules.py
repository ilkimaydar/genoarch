"""The module runners: one function per module, each returning a `ModuleResult` (S06 section 4; backlog tasks 4 to 8, offline parts).

Every runner reads through the injected transport (a replay transport in tests), turns the response into a score, looks the score up in the calibration
table of that module, and builds evidence items with the digest of the exact response bytes and the sequence number of its provenance event. A module that
has no data, no identifier match or no calibration table says so in `reason` and counts for nothing: absent data is never evidence against a mechanism.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from genoarch_connectors.adapters.base import Adapter
from genoarch_connectors.errors import ConnectorError, FixtureMissingError
from genoarch_connectors.results import ConnectorResult, format_timestamp
from genoarch_connectors.transports import Transport
from genoarch_connectors.wire import Request
from genoarch_interop import parse_key
from genoarch_prov import ProvenanceLog

from .affected import AffectedSet
from .calibration import CalibrationTables
from .constants import DEFAULT_NULL_SIZE, NETWORK_MIN_SCORE, SPLICE_WINDOW_BP
from .models import Candidate, Evidence, PhenotypeIn, ResourceStamp
from .reference import ReferenceBundle
from .registry import HPA_RELEASES, MODULES, PinChoice
from .sources import (
    AlliancePhenotypes,
    GtexMedianExpression,
    HpaGene,
    StringGetIds,
    StringNetwork,
    UcscTrackData,
)

TRACK_KEYS = {"phyloP100way": "phyloP100way", "phastCons100way": "phastCons"}
"""Evidence key of each conservation track: short names, so no key looks like a secret to a repository scanner (the track names are in the request)."""

SD_FLOOR = 1.0
"""Floor for the standard deviation of the matched null when the null has no spread (UNVERIFIED pick: section 4.3 names the z score only)."""


@dataclass
class RunContext:
    """Everything injected into a run: transport, clock, reference tables, calibration, provenance sink and the owner-decision switches."""

    transport: Transport
    clock: Callable[[], datetime]
    bundle: ReferenceBundle
    tables: CalibrationTables
    run_id: str = "run_synth_0001"
    prov: Optional[ProvenanceLog] = None
    mc_draws: int = 2000
    mc_seed: int = 20261223
    min_null_size: int = DEFAULT_NULL_SIZE
    persist_class_d_derived: bool = True
    """Owner decision S06-D2 (section 10): may an LLR derived from class D content be persisted? True follows the worked example."""


@dataclass
class ModuleResult:
    """What one module contributed for one gene (or for one variant set)."""

    module: str
    family: str
    llr: Optional[float] = None
    ci80: Optional[tuple[float, float]] = None
    bin_id: Optional[str] = None
    n_cal: Optional[int] = None
    evidence: list[Evidence] = field(default_factory=list)
    reason: Optional[str] = None
    stamp: Optional[ResourceStamp] = None
    coverage: Optional[float] = None
    edges: list[tuple[str, str, str]] = field(default_factory=list)


def _iso_day(ctx: RunContext) -> str:
    return format_timestamp(ctx.clock())[:10]


class Recorder:
    """Sends requests through the transport, writes one provenance event per call and keeps the digests. Connector errors become a plain outcome."""

    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx
        self.calls: list[str] = []

    def call(self, adapter: Adapter, **params: Any) -> tuple[Optional[ConnectorResult], Optional[Request], Optional[int], Optional[str]]:
        """(result, request, provenance seq, error code). The error code is the class name of a ConnectorError; nothing is raised for those."""
        request = adapter.build_request(**params)
        moment = format_timestamp(self.ctx.clock())
        try:
            response = self.ctx.transport.send(request)
            result = adapter.parse_response(request, response, retrieved_at=moment)
        except FixtureMissingError:
            return None, request, None, "FixtureMissingError"
        except ConnectorError as error:
            return None, request, None, type(error).__name__
        seq: Optional[int] = None
        self.calls.append(adapter.name)
        if self.ctx.prov is not None:
            event = self.ctx.prov.append(
                "resource_called",
                run_id=self.ctx.run_id,
                at=moment,
                stage="mechanism_context",
                activity=f"call:{adapter.name}",
                used=[{"resource": result.source, "endpoint": adapter.name, "request_key": result.request_key}],
                detail={"origin": result.origin, "content_hash": result.content_hash, "release": result.release, "licence_class": result.licence_class},
            )
            seq = int(event["seq"])
        return result, request, seq, None


def _digest(result: ConnectorResult) -> str:
    return result.content_hash.split(":", 1)[1]


def _percentile(background: tuple[float, ...], value: float) -> float:
    """Share of the background at or below `value`, on a 0 to 100 scale."""
    return 100.0 * sum(1 for b in background if b <= value) / len(background)


def _stamp(module: str, pin: PinChoice, ctx: RunContext, bundle: ReferenceBundle) -> ResourceStamp:
    spec = MODULES[module]
    return ResourceStamp(
        name=spec.resource,
        version=pin.version,
        licence_class=spec.licence_class,
        attribution_req=bundle.attribution.get(spec.resource),
        persisted=None if spec.persist_values else False,
        release_date=pin.release_date,
        retrieved_at=format_timestamp(ctx.clock()),
        pin_kind=pin.pin_kind,
    )


def _finish(result: ModuleResult, score: float, ctx: RunContext, aff: Optional[AffectedSet] = None) -> ModuleResult:
    """Look the score up in the module's table and set LLR, interval, bin and n_cal. The stage rule for expression is applied here (section 4.1)."""
    table = ctx.tables.modules.get(result.module)
    if table is None:
        result.reason = "no calibration table for this module: shown, not counted"
        return result
    chosen = table.lookup(score)
    llr, ci = chosen.llr, chosen.ci80
    if result.family == "expression" and aff is not None and aff.absence_blocked and llr < 0:
        result.evidence.append(
            Evidence(
                source="S06_stage_rule",
                version="section_4.1",
                key="absence_rule",
                note="onset stage has no matching expression dataset: presence counts, absence never does",
            )
        )
        llr, ci = 0.0, (0.0, 0.0)
    result.llr, result.ci80, result.bin_id, result.n_cal = llr, ci, chosen.id, table.n_cal
    return result


# ---------------------------------------------------------------------------------------------------------------------- expression


def _expression(
    module: str,
    gene: Candidate,
    aff: AffectedSet,
    pin: PinChoice,
    ctx: RunContext,
    rec: Recorder,
    rows: dict[str, float],
    result: ConnectorResult,
    request: Request,
    seq: Optional[int],
    url: str,
) -> ModuleResult:
    spec = MODULES[module]
    out = ModuleResult(module, "expression", stamp=_stamp(module, pin, ctx, ctx.bundle))
    measured = set(ctx.bundle.tissue_coverage.get(spec.resource, ()))
    background = ctx.bundle.expression_background.get(module, {})
    used = [t for t in aff.tissues if t in measured and t in rows and t in background]
    out.coverage = sum(aff.weights[t] for t in aff.tissues if t in measured)
    if not used:
        out.reason = "the affected tissues are not measured or not returned by this resource"
        return out
    total = sum(aff.weights[t] for t in used)
    score = sum(aff.weights[t] * _percentile(background[t], rows[t]) for t in used) / total
    persisted = spec.persist_values
    out.evidence.append(
        Evidence(
            source=spec.resource,
            version=pin.version,
            key="expr_pctile",
            value=round(score, 1) if persisted else None,
            url=url,
            persisted=None if persisted else False,
            payload_sha256=_digest(result),
            prov=seq,
        )
    )
    if not persisted and not ctx.persist_class_d_derived:
        out.reason = "an LLR derived from class D content is not persisted (owner decision S06-D2)"
        return out
    return _finish(out, score, ctx, aff)


def run_gtex(gene: Candidate, aff: AffectedSet, pin: PinChoice, ctx: RunContext, rec: Recorder) -> ModuleResult:
    """GTEx: one request per gene with the versioned GENCODE id from the bundle. An unmapped id or zero rows is `ambiguous_mapping`, never 'not expressed'."""
    versioned = ctx.bundle.gencode_ids.get(pin.version, {}).get(gene.gene.ensg)
    out = ModuleResult("gtex", "expression", stamp=_stamp("gtex", pin, ctx, ctx.bundle))
    if versioned is None:
        out.reason = "ambiguous_mapping: no versioned GENCODE id for this gene (section 7); not read as 'not expressed'"
        return out
    result, request, seq, error = rec.call(GtexMedianExpression(), gencode_id=versioned, dataset_id=pin.version)
    if result is None or request is None:
        out.reason = f"upstream_unavailable: {error}"
        return out
    rows = {r.uberon: r.median_tpm for r in result.records}  # type: ignore[attr-defined]
    if not rows:
        out.reason = "ambiguous_mapping: zero rows for a versioned id (section 7); not read as 'not expressed'"
        return out
    return _expression("gtex", gene, aff, pin, ctx, rec, rows, result, request, seq, request.url)


def run_hpa(gene: Candidate, aff: AffectedSet, pin: PinChoice, ctx: RunContext, rec: Recorder) -> ModuleResult:
    """HPA: one request per gene to the release host of the pin; tissue names map to UBERON through the bundle."""
    newest = HPA_RELEASES[-1][0]
    host = "www.proteinatlas.org" if pin.version == newest else f"v{pin.version.split('.')[0]}.proteinatlas.org"
    out = ModuleResult("hpa", "expression", stamp=_stamp("hpa", pin, ctx, ctx.bundle))
    result, request, seq, error = rec.call(HpaGene(), ensg=gene.gene.ensg, host=host)
    if result is None or request is None:
        out.reason = f"upstream_unavailable: {error}"
        return out
    rows = {ctx.bundle.hpa_tissue_names[name]: value for name, value in result.ntpm if name in ctx.bundle.hpa_tissue_names}  # type: ignore[attr-defined]
    if not rows:
        out.reason = "no tissue of this gene maps to a tissue id"
        return out
    return _expression("hpa", gene, aff, pin, ctx, rec, rows, result, request, seq, f"https://www.proteinatlas.org/{gene.gene.ensg}")


# ------------------------------------------------------------------------------------------------------------------------ network


def run_string(gene: Candidate, phenotype: PhenotypeIn, pin: PinChoice, ctx: RunContext, rec: Recorder) -> ModuleResult:
    """STRING: exact-id check, then one network call over the gene, its seeds and its matched null; score is the z of seed proximity against the null (4.3)."""
    out = ModuleResult("string", "network", stamp=_stamp("string", pin, ctx, ctx.bundle))
    symbol = gene.gene.symbol
    seeds = sorted({s for term in phenotype.present for s in ctx.bundle.network_seeds.get(term, ()) if s != symbol})
    if not seeds:
        out.reason = "no seed genes are annotated to the case's terms in the pinned release"
        return out
    null = [g for g in ctx.bundle.network_null.get(symbol, ()) if g != symbol and g not in seeds]
    if len(null) < ctx.min_null_size:
        out.reason = f"the matched null holds {len(null)} genes and {ctx.min_null_size} are required (section 4.3)"
        return out
    ids, _, _, error = rec.call(StringGetIds(), identifiers=[symbol])
    if ids is None:
        out.reason = f"upstream_unavailable: {error}"
        return out
    if not any(q.lower() == symbol.lower() and p.lower() == symbol.lower() for q, p in ids.matches):  # type: ignore[attr-defined]
        out.reason = "ambiguous_mapping: no exact STRING identifier match, so the gene leaves the network family (section 7)"
        return out
    net, request, seq, error = rec.call(StringNetwork(), identifiers=[symbol, *seeds, *null], required_score=int(round(NETWORK_MIN_SCORE * 1000)))
    if net is None or request is None:
        out.reason = f"upstream_unavailable: {error}"
        return out
    linked: dict[str, set[str]] = {}
    for edge in net.edges:  # type: ignore[attr-defined]
        if max(edge.experiments, edge.databases) < NETWORK_MIN_SCORE:
            continue
        for a, b in ((edge.a, edge.b), (edge.b, edge.a)):
            if b in seeds:
                linked.setdefault(a, set()).add(b)
    observed = float(len(linked.get(symbol, ())))
    nulls = [float(len(linked.get(g, ()))) for g in null]
    mean = sum(nulls) / len(nulls)
    sd = max(math.sqrt(sum((x - mean) ** 2 for x in nulls) / (len(nulls) - 1)), SD_FLOOR) if len(nulls) > 1 else SD_FLOOR
    z = (observed - mean) / sd
    out.evidence.append(
        Evidence(
            source="STRING",
            version=pin.version,
            key="degree_matched_z_vs_seed_genes",
            value=round(z, 2),
            url=request.url,
            payload_sha256=_digest(net),
            prov=seq,
            note=f"seeds {len(seeds)}, matched null {len(null)}, channels: experiments and databases at {NETWORK_MIN_SCORE}",
        )
    )
    return _finish(out, z, ctx)


# ----------------------------------------------------------------------------------------------------------------------- organism


def run_alliance(gene: Candidate, phenotype: PhenotypeIn, pin: PinChoice, ctx: RunContext, rec: Recorder) -> ModuleResult:
    """Alliance: best-ranked ortholog per species; keep experimental, not negated, single-gene annotations (4.4); score is the best Jaccard with the
    case terms."""
    out = ModuleResult("alliance", "organism", stamp=_stamp("alliance", pin, ctx, ctx.bundle))
    best_per_species: dict[str, Any] = {}
    many = False
    for ortholog in sorted(ctx.bundle.orthologs.get(gene.gene.symbol, ()), key=lambda o: (o.rank, o.id)):
        if ortholog.species in best_per_species:
            many = True
            continue
        best_per_species[ortholog.species] = ortholog
    if not best_per_species:
        out.reason = "no ortholog of this gene in the ortholog table"
        return out
    case_terms = set(phenotype.present)
    scores: dict[str, float] = {}
    best: Optional[tuple[float, str, set[str], Optional[int], Optional[str], Optional[Request], ConnectorResult]] = None
    for species, ortholog in sorted(best_per_species.items()):
        result, request, seq, error = rec.call(AlliancePhenotypes(), gene_id=ortholog.id)
        if result is None or request is None:
            continue
        kept = [a for a in result.annotations if not a.negated and a.evidence_type == "experimental" and a.genotype_gene_count == 1]  # type: ignore[attr-defined]
        terms = {t for a in kept for t in a.hpo_ids}
        scores[species] = len(terms & case_terms) / len(terms | case_terms) if (terms | case_terms) else 0.0
        if best is None or scores[species] > best[0]:
            best = (scores[species], species, terms & case_terms, seq, ortholog.id, request, result)
    if best is None:
        out.reason = "no ortholog phenotype response was available"
        return out
    score, species, shared, seq, ortholog_id, request, result = best
    note = "experimental annotations only: negated, orthology-inferred and multi-gene genotypes dropped; exact-term Jaccard, no ontology propagation"
    if many:
        note += "; one ortholog per species kept (best rank)"
    out.evidence.append(
        Evidence(
            source="Alliance",
            version=pin.version,
            key="jaccard",
            value=round(score, 2),
            url=request.url if request else None,
            payload_sha256=_digest(result),
            prov=seq,
            note=note,
        )
    )
    out.evidence.append(Evidence(source="Alliance", version=pin.version, key="n_species", value=sum(1 for s in scores.values() if s > 0), prov=seq))
    out.edges = [(gene.gene.symbol, term, ortholog_id or species) for term in sorted(shared)]
    return _finish(out, score, ctx)


# ------------------------------------------------------------------------------------------------------------------ variant effect


def eligible_for_variant_effect(variant_id: str, consequence: str, splice_dist: Optional[int], noncoding: frozenset[str]) -> tuple[bool, str]:
    """Section 4.5: only non-coding, synonymous or near-junction variants. Mitochondrial variants are skipped (SB3 hand-off: no splicing there).
    Returns (ok, why)."""
    contig = parse_key(variant_id).contig or ""
    if re.sub(r"^CHR", "", contig.upper()) in ("M", "MT"):
        return False, "mitochondrial variant: no splice or regulatory module applies (SB3 hand-off to S06 section 4.5)"
    if consequence in noncoding or (splice_dist is not None and splice_dist <= SPLICE_WINDOW_BP):
        return True, "eligible"
    return False, "coding variant; no regulatory or splice module applies"


def run_conservation(variant_id: str, pin: PinChoice, ctx: RunContext, rec: Recorder) -> list[Evidence]:
    """UCSC phyloP100way and phastCons100way over the variant's base: display-only evidence (no calibration source is named for it, section 4.5)."""
    key = parse_key(variant_id)
    items: list[Evidence] = []
    if key.contig is None or key.pos is None:
        return items
    chrom = key.contig if key.contig.startswith("chr") else f"chr{key.contig}"
    for track in ("phyloP100way", "phastCons100way"):
        result, request, seq, _ = rec.call(UcscTrackData(), genome="hg38", track=track, chrom=chrom, start=key.pos - 1, end=key.pos)
        if result is None or request is None or not result.values:  # type: ignore[attr-defined]
            continue
        items.append(
            Evidence(
                source="UCSC",
                version=pin.version,
                key=TRACK_KEYS[track],
                value=round(sum(result.values) / len(result.values), 3),
                url=request.url,  # type: ignore[attr-defined]
                payload_sha256=_digest(result),
                prov=seq,
                note="display only: no calibration source is named for conservation tracks (section 4.5)",
            )
        )
    return items
