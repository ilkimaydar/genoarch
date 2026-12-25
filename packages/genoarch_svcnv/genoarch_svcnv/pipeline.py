"""The step end to end: ingest, annotate, score, rank (S20 §2 stage names `sv_ingest`, `sv_annotate`, `cnv_score`, `sv_rank`; `repeat_assess` is not built).

`analyse` takes a validated `S20Input`, the file texts by name and the injected replay tables, and returns the `S20Output` dictionary of S20 §2: `verdict`,
`abstentions`,
`resources`, `qc`, `events`, `repeats`, `gene_alleles`, `handoffs`, `shortlist`, `risk_ledger`, `graph_edges`, plus `label`, `notice` and `limits`. It reads
no file, no
network and no clock; the date on a graph edge is the input's `as_of`. Nothing in the output is a probability, a diagnosis or a clinical classification.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Optional, Union

from genoarch_interop import parse_key

from .abstain import make_abstention
from .bins import class_bin, direction, size_bin, stratum
from .constants import BUILT_FILE_KINDS, COMPLEX_REARRANGEMENT, LABEL, NO_CALLS, RUO_NOTICE, SEXCHROMS, STAGE, TABLE_VERSION
from .dosage import AsOfRefused, DosageSnapshot, RecurrentTable, SnapshotRef, direction_consistent, dosage_flags, resolve_snapshot
from .evidence import build_evidence
from .freq import FrequencySource, frequency_state
from .genes import GeneTable, gene_part
from .inputs import InputError, S20Input
from .licence import licence_gate
from .merge import merge_calls
from .models import Event, ParseResult, SvCall
from .parse_cnv import parse_cnv_table
from .parse_vcf import parse_sv_vcf
from .qc import burden_check, counts, determine_build, file_checks, mt_handoff, sex_check
from .rubric import corner_whole_genes, score_event

_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
LIMITS = (
    "Calls are imported, never made: no caller and no alignment ran here.",
    "A missing population record is not evidence that an event is rare; a missing dosage row is not evidence that a gene is tolerant.",
    "Mosaic events, non-coding structural effects and a long-read lane are out of scope (S20 header).",
    "Repeat expansions are not assessed in this version.",
)


@dataclass
class Ingest:
    """What `sv_ingest` produced: parse results by file name, the calls in file order, files this package does not parse, and counts of calls by file kind."""

    parsed: dict[str, ParseResult] = field(default_factory=dict)
    calls: list[SvCall] = field(default_factory=list)
    unbuilt: list[tuple[str, str]] = field(default_factory=list)
    sv_calls: int = 0
    cnv_calls: int = 0


def sv_ingest(inp: S20Input, files: Mapping[str, str]) -> Ingest:
    """Parse every listed file of a built kind (sv_vcf, cnv_vcf, cnv_bed); list the others as not built. Raises `InputError` for a missing text or a caller
    label problem."""
    out = Ingest()
    labels: set[str] = set()
    for kind, name in inp.files:
        text = files.get(name)
        if not isinstance(text, str):
            raise InputError("a listed file has no text")
        label = inp.caller_names.get(name, PurePosixPath(name).stem)
        if not _LABEL.match(label) or label in labels:
            raise InputError("each file needs a distinct caller label of letters, digits, dot, dash and underscore")
        labels.add(label)
        if kind not in BUILT_FILE_KINDS:
            out.unbuilt.append((kind, name))
            continue
        result = (
            parse_cnv_table(text, caller=label)
            if kind == "cnv_bed"
            else parse_sv_vcf(text, caller=label, source_kind=kind, roles=inp.pedigree, pass_only=inp.pass_only)
        )
        out.parsed[name] = result
        out.calls.extend(result.calls)
        if kind == "cnv_bed":
            out.cnv_calls += len(result.calls)
        else:
            out.sv_calls += len(result.calls)
    return out


def _zygosity(event: Event) -> str:
    """`het`, `hom`, `hemi` or `unknown` from the proband's genotype text."""
    genotype = dict(event.genotypes).get("proband", ".")
    alleles = [a for a in genotype.replace("|", "/").split("/") if a]
    if len(alleles) == 1 and alleles[0] not in (".", "0"):
        return "hemi"
    if len(alleles) == 2 and "." not in alleles:
        return "het" if len(set(alleles)) == 2 else ("hom" if alleles[0] != "0" else "unknown")
    return "unknown"


def _accepted_user_items(inp: S20Input, event_ids: Sequence[str], checks: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """User evidence grouped by event; an item for an unknown event is reported in `checks` and not applied."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    known = set(event_ids)
    for item in inp.user_evidence:
        if item["event"] in known:
            grouped.setdefault(item["event"], []).append(item)
        else:
            checks.append({"metric": "user_evidence_unknown_event", "value": 1, "state": "not_applied"})
    return grouped


def _empty_output(inp: S20Input, verdict: str, abstentions: list[dict[str, Any]], qc: dict[str, Any], resources: list[dict[str, Any]]) -> dict[str, Any]:
    """Output of a run that stops before any event is passed on (build undetermined, no snapshot for the date, a core resource refused)."""
    return {
        "stage": STAGE,
        "label": LABEL,
        "notice": RUO_NOTICE,
        "case_id": inp.case_id,
        "as_of": inp.as_of,
        "verdict": verdict,
        "abstentions": abstentions,
        "resources": resources,
        "qc": qc,
        "events": [],
        "repeats": [],
        "gene_alleles": [],
        "handoffs": {"to_S03": [], "to_step4": []},
        "shortlist": [],
        "unranked_events": [],
        "risk_ledger": _ledger([]),
        "graph_edges": [],
        "limits": list(LIMITS),
    }


def _ledger(strata: Sequence[str]) -> dict[str, Any]:
    """`risk_ledger` of S20 ex: nothing spent, no guarantee, no calibration set; `strata` lists the distinct strata with event counts."""
    counted: dict[str, int] = {}
    for item in strata:
        counted[item] = counted.get(item, 0) + 1
    return {"stage": STAGE, "alpha_spent": 0, "guarantee": "none", "n_cal": 0, "strata": [{"stratum": k, "events": counted[k]} for k in sorted(counted)]}


def event_score(posteriors: Sequence[float], k: int) -> float:
    """Phenotype score of an event: best gene log-odds minus ln(k protein-coding genes), with k at least 1 (S20 §4.4 and ref `event_score`, the spec's pick)."""
    return max(math.log(p / (1 - p)) for p in posteriors) - math.log(max(1, k))


def analyse(
    inp: S20Input,
    files: Mapping[str, str],
    *,
    genes: GeneTable,
    dosage: Union[DosageSnapshot, Sequence[DosageSnapshot]],
    frequency: Optional[FrequencySource] = None,
    recurrent: Optional[RecurrentTable] = None,
) -> dict[str, Any]:
    """Run the step on one case and return the S20 output dictionary (see the module docstring).

    `dosage` is one snapshot or several; with `inp.as_of` the newest snapshot released on or before that day is used, and none dated that early is an
    abstention.
    A resource whose licence the gate refuses is not used: a refused gene table or dosage snapshot stops the run with an abstention, a refused frequency or
    recurrent-region
    table is skipped and reported.
    """
    ingest = sv_ingest(inp, files)
    qc_checks: list[dict[str, Any]] = []
    build = determine_build(inp.build, [r.contig_lengths for r in ingest.parsed.values() if r.contig_lengths])
    qc: dict[str, Any] = {"build": build, "counts": counts(list(ingest.parsed.values()), ingest.sv_calls, ingest.cnv_calls), "checks": qc_checks}
    qc_checks.extend(file_checks(ingest.parsed, ingest.unbuilt))
    abstentions: list[dict[str, Any]] = []
    snapshots = [dosage] if isinstance(dosage, DosageSnapshot) else list(dosage)
    if build["determined"] is None:
        abstentions.append(make_abstention("BUILD_UNDETERMINED", reason=build["reason"]))
        return _empty_output(inp, "abstained", abstentions, qc, [])
    chosen = snapshots[-1] if snapshots else None
    if inp.as_of is not None and snapshots:
        index = [SnapshotRef(s.version, s.released, s.digest) for s in snapshots]
        try:
            ref = resolve_snapshot(index, inp.as_of)
            chosen = next(s for s in snapshots if (s.version, s.released) == (ref.version, ref.released))
        except AsOfRefused:
            abstentions.append(make_abstention("ASOF_UNSATISFIABLE", as_of=inp.as_of))
            return _empty_output(inp, "abstained", abstentions, qc, [])
    if chosen is None:
        raise InputError("at least one dosage snapshot is needed")
    if not genes.genes:
        raise InputError("a gene table with at least one gene is needed")  # an empty table would score every event as "no protein-coding gene" (S20 §4.2)
    core_denied = False
    for item in (genes, chosen):
        gate = licence_gate(item.resource_id, inp.decisions)
        if not gate.allowed:
            core_denied = True
            abstentions.append(make_abstention("LICENCE_DENIED", resource=item.resource_id, reason=gate.reason))
    optional: dict[str, Any] = {"frequency": frequency, "recurrent": recurrent}
    for slot, item in list(optional.items()):
        if item is not None:
            gate = licence_gate(item.resource_id, inp.decisions)
            if not gate.allowed:
                abstentions.append(make_abstention("LICENCE_DENIED", resource=item.resource_id, reason=gate.reason))
                optional[slot] = None
    if not ingest.calls:  # header only, every record dropped, or only files of a kind not built: nothing to assess (VER11-013)
        abstentions.append(make_abstention(NO_CALLS))
    if core_denied or not ingest.calls:
        return _empty_output(inp, "abstained", abstentions, qc, [])
    frequency, recurrent = optional["frequency"], optional["recurrent"]
    resources = [
        chosen.resource(),
        {"name": "ruleset clingen_cnv2020", "version": TABLE_VERSION},
        {"name": "gene table (synthetic)" if genes.resource_id.startswith("synthetic") else "gene table", "version": genes.source, "sha256": genes.digest},
    ]
    if frequency is not None:
        resources.append({"name": f"frequency table ({frequency.dataset})", "version": frequency.dataset, "sha256": getattr(frequency, "digest", None)})
    if recurrent is not None:
        resources.append({"name": "recurrent-region table", "version": recurrent.version, "sha256": recurrent.digest})

    events, removed = merge_calls(ingest.calls, overlap_min=inp.overlap_min, roles_present=bool(inp.pedigree))
    if removed:
        qc_checks.append({"metric": "duplicate_calls_merged", "value": removed, "state": "ok"})
    by_call = {c.call_id: c for c in ingest.calls}
    resolved_sex = inp.sex.resolved()
    qc_checks.append(sex_check(events, resolved_sex))
    qc_checks.append(burden_check(events))
    user_by_event = _accepted_user_items(inp, [e.id for e in events], qc_checks)

    out_events: list[dict[str, Any]] = []
    run_abstentions: list[dict[str, Any]] = list(abstentions)
    alleles: list[dict[str, Any]] = []
    handoff_s03: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    scored_rank: list[dict[str, Any]] = []
    unranked: list[str] = []
    for event in events:
        record = _event_record(
            event, [by_call[m] for m in event.members], genes, chosen, frequency, recurrent, inp, resolved_sex, user_by_event.get(event.id, [])
        )
        out_events.append(record["event"])
        run_abstentions.extend(record["abstentions"])
        alleles.extend(record["gene_alleles"])
        for variant in _s03_handoffs(event, inp, record["whole_genes"]):
            handoff_s03.append(variant)
        shortlist_item = _shortlist_item(event, record, inp.gene_posteriors)
        if shortlist_item is None:
            if event.chrom != "MT":
                unranked.append(event.id)
        else:
            scored_rank.append(shortlist_item)
        for part in record["event"]["genes"]:
            if part["symbol"] in inp.gene_posteriors:
                edges.append(_edge(event.id, part["symbol"], f"overlaps_{part['part']}", inp.as_of))
    for hand in handoff_s03:
        edges.append(_edge(hand["event"], hand["variant"], "second_allele_in_trans", inp.as_of))
        _attach_pm3(out_events, hand)
    scored_rank.sort(key=lambda item: (-item["score"], item["event"]))
    shortlist = [
        {"event": item["event"], "rank": i + 1, "score": round(item["score"], 2), "direction_consistent": item["direction_consistent"], "why": item["why"]}
        for i, item in enumerate(scored_rank)
    ]
    verdict = "partial" if (run_abstentions or ingest.unbuilt or any(r.drops for r in ingest.parsed.values()) or not out_events) else "complete"
    return {
        "stage": STAGE,
        "label": LABEL,
        "notice": RUO_NOTICE,
        "case_id": inp.case_id,
        "as_of": inp.as_of,
        "verdict": verdict,
        "abstentions": run_abstentions,
        "resources": resources,
        "qc": qc,
        "events": out_events,
        "repeats": [],
        "gene_alleles": alleles,
        "handoffs": {"to_S03": handoff_s03, "to_step4": mt_handoff(events)},
        "shortlist": shortlist,
        "unranked_events": unranked,
        "risk_ledger": _ledger([e["stratum"] for e in out_events]),
        "graph_edges": edges,
        "limits": list(LIMITS),
    }


def _edge(source: str, target: str, kind: str, date: Optional[str]) -> dict[str, Any]:
    return {"from": source, "to": target, "type": kind, "source": STAGE, "date": date, "stage": STAGE}


def _event_record(
    event: Event,
    calls: Sequence[SvCall],
    genes: GeneTable,
    snapshot: DosageSnapshot,
    frequency: Optional[FrequencySource],
    recurrent: Optional[RecurrentTable],
    inp: S20Input,
    sex: Optional[str],
    user_items: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Annotate and score one event (stages `sv_annotate` and `cnv_score`)."""
    overlapped = genes.overlapping(event.chrom, event.start, event.end)
    parts = [gene_part(g, event.start, event.end, event.svtype) for g in overlapped]
    part_dicts = []
    for part in parts:
        entry: dict[str, Any] = {"symbol": part.symbol, "part": part.part, "exons_hit": part.exons_hit, "n_exons": part.n_exons}
        if part.part == "3p" and part.exons_hit == 1:
            entry["last_exon_only_at_nominal"] = True
        part_dicts.append(entry)
    kind = direction(event.svtype)
    rows = {p.symbol: snapshot.row(p.symbol) for p in parts}
    dosage_block: dict[str, Any] = {
        sym: {"hi": row.hi, "ts": row.ts} for sym, row in rows.items() if row is not None and (row.hi is not None or row.ts is not None)
    }
    dosage_block["snapshot"] = snapshot.version
    flags = dosage_flags([p.symbol for p in parts], snapshot, kind)
    unscored = sorted(sym for sym, row in rows.items() if row is None or (row.hi is None and row.ts is None))
    freq = frequency_state(event, frequency, overlap_min=inp.overlap_min) if event.chrom != "MT" else {"dataset": None, "state": "NOT_QUERIED", "matches": None}
    recurrent_hits = [
        {"region_id": r.region_id, "label": r.label} for r in (recurrent.matches(event.chrom, event.start, event.end, inp.overlap_min) if recurrent else [])
    ]
    event_flags = []
    if recurrent_hits:
        event_flags.append("recurrent_region")
    if event.svtype == "DUP":
        event_flags.append("tandem_vs_insertional_unresolved")
    if event.svtype in ("INV", "BND"):
        event_flags.append("balanced_or_complex")
    if event.svtype == "BND" and event.mate_chrom != event.chrom:
        event_flags.append("mate_contig_not_annotated")
    out: dict[str, Any] = {
        "id": event.id,
        "type": event.svtype,
        "size": event.size,
        "ci": {"pos": list(event.ci_start), "end": list(event.ci_end)},
        "genes": part_dicts,
        "origin": event.origin,
        "callers": list(event.callers),
        "class_bin": class_bin(event.svtype),
        "size_bin": size_bin(event.size),
        "stratum": "SV|mt|handoff" if event.chrom == "MT" else stratum(event.svtype),
        "freq": freq,
        "dosage": dosage_block,
        "dosage_flags": flags,
        "direction_consistent": direction_consistent(kind, flags),
        "flags": event_flags,
        "recurrent_regions": recurrent_hits,
    }
    abstentions: list[dict[str, Any]] = []
    cnv: Optional[dict[str, Any]] = None
    whole: list[str] = []
    if event.chrom == "MT":
        out["route"] = "step4_mtdna"
    elif kind is None:
        abstentions.append(make_abstention(COMPLEX_REARRANGEMENT, event=event.id))
    elif event.chrom in SEXCHROMS and sex is None:
        abstentions.append(make_abstention("SEX_UNRESOLVED", event=event.id))
    else:
        cnv = score_event(event, genes, snapshot, common=freq["state"] == "COMMON", user=[(i["code"], i["points"]) for i in user_items])
        assert cnv is not None
        whole = corner_whole_genes(event, genes)
        if not cnv["tier_stable"]:
            half = max(abs(x) for x in (*event.ci_start, *event.ci_end))
            lo, hi = cnv["points"]["range"]
            abstentions.append(
                make_abstention(
                    "TIER_UNSTABLE",
                    event=event.id,
                    tiers=cnv["tier_range"],
                    lo=lo,
                    hi=hi,
                    extra_resolves=[
                        {
                            "action": "narrow_breakpoint_interval",
                            "text": f"narrow the breakpoint interval (now at most +-{half} bp) until one class holds at every corner",
                        }
                    ],
                )
            )
        else:
            cnv["suggested_evidence"] = _suggestions(event)
    out["cnv"] = cnv
    out["evidence"] = build_evidence(event, calls, part_dicts, flags, unscored, snapshot.version, freq, recurrent_hits, cnv, user_items)
    gene_alleles = []
    if cnv is not None and kind is not None:
        for symbol in whole:
            row = snapshot.row(symbol)
            if row is not None and (row.hi is not None or row.ts is not None):
                gene_alleles.append({"gene": symbol, "event": event.id, "effect": kind, "zygosity": _zygosity(event)})
    return {"event": out, "abstentions": abstentions, "gene_alleles": gene_alleles, "whole_genes": whole, "parts": parts, "kind": kind}


def _suggestions(event: Event) -> list[dict[str, Any]]:
    """Evidence that could move the class, never applied by this package: 5A when the event is a de novo candidate (S20 §5, up to 0.45 under 5A)."""
    if event.origin != "de_novo_candidate":
        return []
    return [{"code": "5A", "range": [0, 45], "needs": "phenotype specificity (4A-4D) and parentage confirmation; the user decides"}]


def _s03_handoffs(event: Event, inp: S20Input, whole_genes: Sequence[str]) -> list[dict[str, Any]]:
    """`ar_hom` small-variant models whose variant lies inside a loss at every corner become a hand-off to S03 (S20 §2: ar_comp_het with flag
    hemizygous_in_deletion)."""
    if event.svtype != "DEL":
        return []
    out = []
    for entry in inp.small_variant_models.get("ar_hom", []):
        for key in entry.get("variants", []):
            parsed = parse_key(key)
            if not parsed.ok or parsed.contig != event.chrom:
                continue
            if all(s <= parsed.pos <= e for _label, s, e in event.corners()):
                out.append(
                    {
                        "variant": key,
                        "gene": entry.get("gene"),
                        "event": event.id,
                        "from_model": "ar_hom",
                        "relabel": "ar_comp_het",
                        "flag": "hemizygous_in_deletion",
                        "gene_lost_whole": entry.get("gene") in whole_genes,
                    }
                )
    return out


def _attach_pm3(out_events: list[dict[str, Any]], hand: dict[str, Any]) -> None:
    """Add the PM3 suggestion (a loss in trans) to the hand-off's event when its class is issued; it enters S04 only after a person accepts it."""
    for record in out_events:
        cnv = record["cnv"]
        if record["id"] == hand["event"] and cnv is not None and cnv["tier_stable"]:
            cnv.setdefault("suggested_evidence", []).append(
                {
                    "code": "PM3",
                    "target": f"S04 variant {hand['variant']}",
                    "reason": "loss in trans with a homozygous-looking small variant; accepted only by the user",
                }
            )


def _shortlist_item(event: Event, record: dict[str, Any], posteriors: Mapping[str, float]) -> Optional[dict[str, Any]]:
    """Rank input for an event: best gene posterior among the genes it overlaps, with k protein-coding genes (None when no overlapped gene has a posterior)."""
    ranked = [(posteriors[p.symbol], p) for p in record["parts"] if p.symbol in posteriors]
    if not ranked:
        return None
    k = sum(1 for p in record["parts"] if p.protein_coding)
    best_p, best = max(ranked, key=lambda pair: (pair[0], pair[1].symbol))
    # wording follows the spec's worked example ("k=3 genes"; "k=1, breakpoint inside gene" for a breakpoint hit)
    tail = f"k={k}, breakpoint inside gene" if best.part == "breakpoint_intragenic" else f"k={k} genes"
    return {
        "event": event.id,
        "score": event_score([p for p, _ in ranked], k),
        "direction_consistent": record["event"]["direction_consistent"],
        "why": f"{best.symbol} posterior {best_p:.2f}, {tail}",
    }
