"""Step 3 end to end (S03): annotate, apply the frequency rule, pin, remove with reasons, run the inheritance filters, abstain and record.

`run_s03(S03Input, Sources, ...)` is a pure function of its input and the injected sources: no network, no clock (an injected `clock` stamps provenance
events), no randomness. Nothing is dropped silently: every removal is in `excluded` with a reason code, every withheld model call is in `withheld`, every
variant has a `fate`, and `counts` conserve (in = removed for each reason + retained). Research use only: the output is a research shortlist, not a result for
care.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_schema import sha256_hex

from . import annotate as ann
from .codes import (
    ANCESTRY_UNDERREPRESENTED,
    ASOF_UNAVAILABLE,
    BUILD_UNSUPPORTED,
    COMMON,
    EXCL_COMMON,
    EXCL_NOT_CARRIED,
    EXCL_OUT_OF_DOMAIN,
    EXCL_QUALITY,
    FATE_EXCLUDED,
    FATE_NO_MODEL,
    FATE_SHORTLISTED,
    FREQ_STATES,
    MODEL_NAMES,
    NO_CALIBRATION_STRATUM,
    NO_MODEL_FIT,
    NO_MODEL_FOR_CHROMOSOME,
    NO_PEDIGREE,
    PEDIGREE_INCONSISTENT,
    RARE_RESOLVED,
    RUO_NOTICE,
    S03_MESSAGES,
    S03_RESOLVES,
    UNRESOLVED_ANCESTRY,
    UNRESOLVED_SPARSE,
    VEP_UNAVAILABLE,
    abstention,
)
from .freq import DEFAULT_T, MIN_CAL_N, REMOVAL_GROUPS, UNKNOWN_REQUIRED, W_MIN, FreqResult, choose_threshold, classify, controls_needed
from .inheritance import ModelVariant, infer_models, mendelian_error_fraction, proband_calls, unconfirmed_views
from .inputs import BUILDS_SUPPORTED, S03Input, in_domain
from .pedigree import check_proband, parse_pedigree, sex_conflicts
from .sources import (
    CLINVAR_CAP,
    GNOMAD_BATCH,
    VEP_BATCH,
    VEP_MIN_INTERVAL_S,
    SourceBuildMismatch,
    SourceStamp,
    SourceUnavailable,
    drop_clinvar_after,
    fetch_in_batches,
)

_BUILD_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,15}\Z")  # a build name as people write it: GRCh37, hg19, T2T-CHM13

STAGE = "s03_annotate"
STAGE_VERSION = "0.1.0"
STAGE_NO_PEDIGREE_REASON = "no_pedigree"
STAGE_INCONSISTENT_REASON = "pedigree_inconsistent"


@dataclass
class Sources:
    """The injected annotation sources. Any may be None (not configured: treated as unreachable, S03 section 7)."""

    vep: Any = None
    gnomad: Any = None
    clinvar: Any = None
    constraint: Any = None


class _Emitter:
    """Sends provenance events to an injected sink shaped like `genoarch_prov.ProvenanceLog.append`. No sink: no events. A clock is then required."""

    def __init__(self, sink: Optional[Callable[..., Any]], clock: Optional[Callable[[], str]], run_id: str) -> None:
        if sink is not None and clock is None:
            raise ValueError("a clock is required when a provenance sink is given (the library never reads the wall clock)")
        self.sink, self.clock, self.run_id = sink, clock, run_id

    def emit(self, kind: str, **fields: Any) -> None:
        if self.sink is not None and self.clock is not None:
            self.sink(kind, run_id=self.run_id, at=self.clock(), stage=STAGE, **fields)


def _sci(value: float) -> str:
    return "%.3e" % value


def _common_evidence(fr: FreqResult) -> str:
    parts = []
    for name in fr.common_groups:
        row = fr.groups[name]
        parts.append("%s AC %d AN %d lb95 %s > T %s" % (name, row["ac"], row["an"], _sci(row["lb95"]), _sci(fr.lambda_scale * fr.threshold)))
    return "; ".join(parts) if parts else "point estimate above T (allele numbers unavailable)"


def _flags_for(fr: FreqResult, pinned: bool, an_unavailable: bool) -> List[str]:
    flags: List[str] = []
    if fr.state == UNRESOLVED_ANCESTRY:
        flags += ["pm2_withheld", "unresolved_ancestry"]
    elif fr.state == UNRESOLVED_SPARSE:
        flags += ["pm2_withheld", "unresolved_sparse"]
    if fr.state == COMMON and pinned:
        flags.append("frequency_conflict")
    if an_unavailable:
        flags.append("an_unavailable")
    return sorted(set(flags))


def _parameters(inp: S03Input) -> Dict[str, Any]:
    p = inp.params
    return {
        "alpha": p.alpha,
        "min_dp": p.min_dp,
        "min_gq": p.min_gq,
        "ab_min": p.ab_min,
        "ab_max": p.ab_max,
        "max_mendelian_error_fraction": p.max_mendelian_error_fraction,
        "thresholds_default": dict(sorted(DEFAULT_T.items())),
        "removal_groups": list(REMOVAL_GROUPS),
        "required_groups_when_ancestry_unknown": list(UNKNOWN_REQUIRED),
        "patient_group_min_weight": W_MIN,
        "lambda_scale": 1.0,
        "min_calibration_cases": MIN_CAL_N,
        "vep_batch": VEP_BATCH,
        "gnomad_batch": GNOMAD_BATCH,
        "clinvar_cap": CLINVAR_CAP,
    }


def run_s03(
    inp: S03Input,
    sources: Sources,
    *,
    sink: Optional[Callable[..., Any]] = None,
    clock: Optional[Callable[[], str]] = None,
    run_id: str = "run_s03",
    sleeper: Optional[Callable[[float], None]] = None,
) -> Dict[str, Any]:
    """Run Step 3 and return the S03Output dictionary (plus `withheld`, `counts`, `parameters`, per-variant `annotation` and `fate`; see the README)."""
    sleep = sleeper or (lambda seconds: None)
    emitter = _Emitter(sink, clock, run_id)
    emitter.emit("stage_started", activity="stage:%s@%s" % (STAGE, STAGE_VERSION))
    abstentions: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    resources: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    withheld: List[Dict[str, Any]] = []
    total = len(inp.variants)
    parameters = _parameters(inp)

    def finish(out: Dict[str, Any], kind: str) -> Dict[str, Any]:
        out["output_digest"] = sha256_hex({k: v for k, v in out.items() if k != "output_digest"})
        emitter.emit(kind, output_hash=out["output_digest"], detail={"verdict": out["verdict"], "counts": out["counts"]})
        return out

    # --- build check (S03 section 5, BUILD_UNSUPPORTED): nothing is annotated, nothing is sent
    if inp.build not in BUILDS_SUPPORTED:
        # VER11-010: the build is named only when it is one short token (GRCh37, hg19, T2T-CHM13); any other typed text gets a fixed sentence
        named = _BUILD_TOKEN.match(inp.build) is not None
        table = S03_MESSAGES if named else {**S03_MESSAGES, BUILD_UNSUPPORTED: "Annotation is not available for an unrecognised build."}
        abstentions.append(abstention(BUILD_UNSUPPORTED, table, S03_RESOLVES[BUILD_UNSUPPORTED], build=inp.build if named else ""))
        counts = {
            "in": total,
            "out_of_domain": 0,
            "quality_removed": 0,
            "not_carried_removed": 0,
            "common_removed": 0,
            "retained": 0,
            "shortlisted": 0,
            "retained_no_model": 0,
            "not_processed": total,
            "states": {s: 0 for s in FREQ_STATES},
        }
        return finish(
            _output(inp, "abstained", abstentions, resources, [], {n: [] for n in MODEL_NAMES}, [], [], [], counts, _ledger({}, inp), edges, parameters),
            "stage_abstained",
        )

    # --- out-of-domain screen (S03 section 7)
    domain = []
    for v in inp.variants:
        if in_domain(v.id):
            domain.append(v)
        else:
            excluded.append({"id": v.id, "reason": EXCL_OUT_OF_DOMAIN, "evidence": "not a normalised biallelic SNV or indel on chromosomes 1-22, X, Y or MT"})

    # --- pedigree (S03 section 4.5, 7)
    parsed = parse_pedigree(inp.pedigree)
    pedigree = parsed.pedigree
    ped_notes = list(parsed.notes)
    if pedigree is not None:
        ped_notes += list(check_proband(pedigree, inp.proband_id))
        if ped_notes or len(pedigree.persons) < 2:
            pedigree = None
    proband_sex = (
        pedigree.person(inp.proband_id).sex
        if pedigree is not None and pedigree.person(inp.proband_id)
        else {"male": 1, "female": 2}.get(inp.sex_check.get(inp.proband_id, ""), 0)
    )

    # --- proband quality gate: a no-call is never a reference call
    calls = proband_calls(domain, inp.proband_id, proband_sex, inp.params)
    passed = []
    for v in domain:
        kind = calls[v.id].kind
        if kind in ("nocall", "missing"):
            excluded.append({"id": v.id, "reason": EXCL_QUALITY, "evidence": calls[v.id].reason or "no usable genotype"})
        elif kind in ("ref", "hemi_ref"):
            excluded.append({"id": v.id, "reason": EXCL_NOT_CARRIED, "evidence": "the proband's call is reference"})
        else:
            passed.append(v)
    keys = sorted(v.id for v in passed)

    # --- sources: VEP then gnomAD (batches, retries, as-of)
    stamps: Dict[str, SourceStamp] = {}
    records: Dict[str, Mapping[str, Any]] = {"vep": {}, "gnomad": {}, "clinvar": {}, "constraint": {}}
    status: Dict[str, str] = {}

    def consult(source_id: str, source: Any, batch: int, pace: float, wanted: Sequence[str]) -> None:
        if source is None:
            status[source_id] = "unavailable"
            return
        try:
            result = fetch_in_batches(source, wanted, inp.build, inp.as_of, batch, sleep, pace)
        except (SourceUnavailable, SourceBuildMismatch):
            status[source_id] = "unavailable"
            return
        if result is None:
            status[source_id] = "no_release_as_of"
            abstentions.append(
                abstention(ASOF_UNAVAILABLE, S03_MESSAGES, S03_RESOLVES[ASOF_UNAVAILABLE], extra={"source": source_id}, source=source_id, date=inp.as_of)
            )
            return
        status[source_id] = "ok"
        stamps[source_id] = result.stamp
        records[source_id] = result.records
        emitter.emit(
            "resource_called",
            used=["%s@%s" % (result.stamp.name, result.stamp.version)],
            detail={"source_id": source_id, "keys": len(wanted), "origin": result.stamp.origin},
        )

    consult("vep", sources.vep, VEP_BATCH, VEP_MIN_INTERVAL_S, keys)
    consult("gnomad", sources.gnomad, GNOMAD_BATCH, 0.0, keys)
    if status["vep"] == "unavailable":
        abstentions.append(abstention(VEP_UNAVAILABLE, S03_MESSAGES, S03_RESOLVES[VEP_UNAVAILABLE]))

    vep_view: Dict[str, Dict[str, Any]] = {}
    fields: Dict[str, List[ann.AnnotationField]] = {key: [] for key in keys}
    vep_flags: Dict[str, List[str]] = {key: [] for key in keys}
    for key in keys:
        if key in records["vep"] and "vep" in stamps:
            flds, view, flags = ann.vep_fields(records["vep"][key], stamps["vep"])
            vep_view[key], vep_flags[key] = view, flags
            fields[key] += flds
    gene_of: Dict[str, Optional[str]] = {key: vep_view.get(key, {}).get("gene") for key in keys}

    # --- thresholds and the frequency rule
    weights = inp.ancestry.weights if inp.ancestry is not None and inp.ancestry.source != "unknown" else None
    het_per_gene: Dict[str, int] = {}
    for v in passed:
        gene = gene_of.get(v.id)
        if gene and calls[v.id].kind in ("het",):
            het_per_gene[gene] = het_per_gene.get(gene, 0) + 1
    an_unavailable = status["gnomad"] != "ok"
    freq: Dict[str, FreqResult] = {}
    basis: Dict[str, str] = {}
    for v in passed:
        gene = gene_of.get(v.id)
        threshold, why = choose_threshold(v.chrom, gene, bool(gene) and het_per_gene.get(gene or "", 0) >= 2, inp.priors)
        counts_by_group = ann.parse_counts(records["gnomad"].get(v.id))
        result = classify(counts_by_group, weights, threshold, alpha=inp.params.alpha)
        point = records["vep"].get(v.id, {}).get("colocated_af") if an_unavailable else None
        if an_unavailable and isinstance(point, (int, float)) and point > threshold:
            result = dataclasses.replace(result, state=COMMON, common_groups=("point_estimate",))
        freq[v.id], basis[v.id] = result, why
        if "gnomad" in stamps:
            fields[v.id].append(ann.counts_field(counts_by_group, stamps["gnomad"]))
            fields[v.id].append(ann.derived_field("freq.state", result.state, stamps["gnomad"]))

    # --- ClinVar: removal candidates first (the pin rule needs them), then the rest, up to the tier-1 cap (S03 section 4.3, 7)
    clinvar_view: Dict[str, Optional[Dict[str, Any]]] = {}
    order = sorted(keys, key=lambda key: (freq[key].state != COMMON, key))
    consulted, not_consulted = order[:CLINVAR_CAP], order[CLINVAR_CAP:]
    consult("clinvar", sources.clinvar, 300, 0.0, consulted)
    dropped_after = 0
    if status["clinvar"] == "ok":
        kept, dropped_after = drop_clinvar_after(records["clinvar"], inp.as_of)
        records["clinvar"] = kept
    for key in keys:
        if status.get("clinvar") != "ok" or key in not_consulted:
            clinvar_view[key] = None
        elif key in records["clinvar"]:
            clinvar_view[key] = ann.clinvar_view(records["clinvar"][key])
            fields[key] += ann.clinvar_fields(clinvar_view[key], stamps["clinvar"])  # type: ignore[arg-type]
        else:
            clinvar_view[key] = None
    consult("constraint", sources.constraint, 1000, 0.0, sorted({g for g in gene_of.values() if g}))
    constraint_of: Dict[str, Optional[Mapping[str, Any]]] = {}
    for key in keys:
        gene = gene_of.get(key)
        constraint_of[key] = records["constraint"].get(gene) if gene and status.get("constraint") == "ok" else None
        fields[key] += ann.constraint_fields(constraint_of[key], stamps.get("constraint"))

    # --- frequency removal with the pin rule (S03 section 4.2)
    removed_common = set()
    flags_of: Dict[str, List[str]] = {}
    for v in passed:
        pinned = ann.is_pinned(clinvar_view.get(v.id))
        flags_of[v.id] = sorted(set(_flags_for(freq[v.id], pinned, an_unavailable) + vep_flags.get(v.id, [])))
        if freq[v.id].state == COMMON and not pinned:
            removed_common.add(v.id)
            excluded.append({"id": v.id, "reason": EXCL_COMMON, "evidence": _common_evidence(freq[v.id])})
    retained = [v for v in passed if v.id not in removed_common]

    # --- ancestry abstention: one per (group, threshold), with the smallest allele number among its variants
    buckets: Dict[Tuple[str, float], List[Tuple[str, int, int]]] = {}
    for v in retained:
        fr = freq[v.id]
        if fr.state == UNRESOLVED_ANCESTRY:
            for group in fr.required:
                if fr.groups[group]["an"] < fr.an_required:
                    buckets.setdefault((group, fr.threshold), []).append((v.id, fr.groups[group]["an"], fr.an_required))
    release = stamps["gnomad"].version if "gnomad" in stamps else "(not consulted)"
    for (group, threshold), rows in sorted(buckets.items()):
        an = min(row[1] for row in rows)
        need = rows[0][2]
        resolves = [dict(item) for item in S03_RESOLVES[ANCESTRY_UNDERREPRESENTED]]
        resolves[0]["quantity"], resolves[1]["quantity"] = controls_needed(an, need), need
        abstentions.append(
            abstention(
                ANCESTRY_UNDERREPRESENTED,
                S03_MESSAGES,
                resolves,
                extra={"variants": sorted(row[0] for row in rows), "group": group},
                release=release,
                group=group,
                an="{:,}".format(an),
                t="%.3g" % threshold,
                an_required="{:,}".format(need),
            )
        )

    # --- pedigree consistency and the inheritance filters
    empty_models: Dict[str, List[Dict[str, Any]]] = {name: [] for name in MODEL_NAMES}
    models = empty_models
    unconfirmed: List[Dict[str, Any]] = []
    no_model_reason = NO_MODEL_FIT
    if pedigree is None:
        extra = {"parse_notes": sorted(set(ped_notes))} if ped_notes else None
        abstentions.append(abstention(NO_PEDIGREE, S03_MESSAGES, S03_RESOLVES[NO_PEDIGREE], extra=extra))
        unconfirmed = unconfirmed_views([v for v in retained], inp.proband_id, proband_sex, inp.params, gene_of)
        no_model_reason = STAGE_NO_PEDIGREE_REASON
    else:
        mismatches = sex_conflicts(pedigree, inp.sex_check)
        fraction = mendelian_error_fraction(retained, pedigree, inp.proband_id, inp.params)
        limit = inp.params.max_mendelian_error_fraction
        details = []
        if mismatches:
            details.append("sex mismatch for %d sample(s)" % mismatches)
        if limit is not None and fraction is not None and fraction > limit:
            details.append("Mendelian error fraction %.3g above the limit %.3g" % (fraction, limit))
        if details:
            abstentions.append(abstention(PEDIGREE_INCONSISTENT, S03_MESSAGES, S03_RESOLVES[PEDIGREE_INCONSISTENT], detail="; ".join(details)))
            withheld.append({"id": "*", "model": "all", "reason": STAGE_INCONSISTENT_REASON})
            no_model_reason = STAGE_INCONSISTENT_REASON
        else:
            mvars = [ModelVariant(v.id, v.chrom, gene_of.get(v.id), tuple(flags_of[v.id]), v.genotypes) for v in retained]
            result = infer_models(mvars, pedigree, inp.proband_id, inp.params)
            models, withheld = result.models, result.withheld

    # --- calibration strata (S03 section 5): guarantee stays none; lambda_hat is informational only
    for name in MODEL_NAMES:
        if models[name]:
            have = _n_cal(inp.calibration.get(name))
            if have < MIN_CAL_N:
                resolves = [dict(item) for item in S03_RESOLVES[NO_CALIBRATION_STRATUM]]
                resolves[0]["quantity"] = MIN_CAL_N - have
                abstentions.append(abstention(NO_CALIBRATION_STRATUM, S03_MESSAGES, resolves, extra={"stratum": name}, model=name.replace("_", " ")))

    # --- fates, counts, edges
    in_model = {vid for entries in models.values() for entry in entries for vid in entry["variants"]}
    variants_out: List[Dict[str, Any]] = []
    for v in passed:
        fr = freq[v.id]
        if v.id in removed_common:
            fate = {"status": FATE_EXCLUDED, "reason_codes": [EXCL_COMMON]}
        elif v.id in in_model:
            fate = {"status": FATE_SHORTLISTED, "reason_codes": []}
        else:
            reason = NO_MODEL_FOR_CHROMOSOME if v.chrom == "Y" and pedigree is not None else no_model_reason
            fate = {"status": FATE_NO_MODEL, "reason_codes": [reason]}
        cv = clinvar_view.get(v.id)
        variants_out.append(
            {
                "id": v.id,
                "vep": {k: vep_view[v.id][k] for k in ("gene", "mane_select", "consequence", "impact", "hgvsc", "hgvsp")} if v.id in vep_view else None,
                "most_severe_consequence": vep_view[v.id]["most_severe_consequence"] if v.id in vep_view else None,
                "freq": fr.to_contract(),
                "threshold_basis": basis[v.id],
                "pm2_eligible": fr.state == RARE_RESOLVED,
                "clinvar": cv if cv is not None else ("not_consulted" if status.get("clinvar") != "ok" or v.id in not_consulted else None),
                "constraint": dict(constraint_of[v.id]) if constraint_of.get(v.id) else None,
                "flags": flags_of[v.id],
                "fate": fate,
                "annotation": ann.fields_to_dicts(fields[v.id]),
            }
        )
        if "gnomad" in stamps:
            edges.append(
                {
                    "from": "variant:" + v.id,
                    "to": "state:" + fr.state,
                    "type": "frequency_state",
                    "source": "%s %s (%s)" % (stamps["gnomad"].name, stamps["gnomad"].version, stamps["gnomad"].origin),
                    "date": stamps["gnomad"].as_of,
                    "stage": "S03",
                }
            )
    for name in MODEL_NAMES:
        for entry in models[name]:
            for vid in entry["variants"]:
                edges.append(
                    {
                        "from": "variant:" + vid,
                        "to": "model:" + name,
                        "type": "inheritance_model",
                        "source": "S03 section 4.5",
                        "date": inp.as_of or (stamps["gnomad"].as_of if "gnomad" in stamps else ""),
                        "stage": "S03",
                    }
                )
    variants_out.sort(key=lambda row: row["id"])
    excluded.sort(key=lambda row: (row["id"], row["reason"]))
    edges.sort(key=lambda row: (row["from"], row["to"], row["type"]))

    reasons = {r: sum(1 for e in excluded if e["reason"] == r) for r in (EXCL_OUT_OF_DOMAIN, EXCL_QUALITY, EXCL_NOT_CARRIED, EXCL_COMMON)}
    counts = {
        "in": total,
        "out_of_domain": reasons[EXCL_OUT_OF_DOMAIN],
        "quality_removed": reasons[EXCL_QUALITY],
        "not_carried_removed": reasons[EXCL_NOT_CARRIED],
        "common_removed": reasons[EXCL_COMMON],
        "retained": len(retained),
        "shortlisted": sum(1 for v in retained if v.id in in_model),
        "retained_no_model": sum(1 for v in retained if v.id not in in_model),
        "not_processed": 0,
        "states": {state: sum(1 for v in passed if freq[v.id].state == state) for state in FREQ_STATES},
    }
    if dropped_after:
        counts["clinvar_records_after_as_of_dropped"] = dropped_after
    resources = [stamps[k].resource() for k in sorted(stamps)]
    verdict = "partial" if abstentions else "complete"
    abstentions.sort(key=lambda row: (row["code"], str(row.get("group", "")), str(row.get("stratum", "")), str(row.get("source", ""))))
    out = _output(inp, verdict, abstentions, resources, variants_out, models, unconfirmed, excluded, withheld, counts, _ledger(models, inp), edges, parameters)
    out["inputs_origin"] = sorted({s.origin for s in stamps.values()})
    return finish(out, "stage_succeeded")


def _n_cal(entry: Any) -> int:
    if isinstance(entry, Mapping):
        return int(entry.get("n", 0))
    return int(entry) if isinstance(entry, int) and not isinstance(entry, bool) else 0


def _ledger(models: Mapping[str, Any], inp: S03Input) -> Dict[str, Any]:
    """The risk ledger (S03 section 2). The guarantee is always `none` here: lambda_hat is not applied, because the stratum (a model class) is
    known only after removal."""
    present = [name for name in MODEL_NAMES if models.get(name)]
    stratum = present[0] if present else None
    entry = inp.calibration.get(stratum) if stratum else None
    lam = entry.get("lambda_hat") if isinstance(entry, Mapping) else None
    return {
        "stage": "S03",
        "guarantee": "none",
        "stratum": stratum,
        "n_cal": _n_cal(entry) if stratum else None,
        "lambda_hat": lam,
        "alpha_spent": None,
        "reason": "lambda_hat is not applied in this release (the stratum is known only after frequency removal), so no recall guarantee is claimed",
    }


def _output(
    inp: S03Input,
    verdict: str,
    abstentions: List[Dict[str, Any]],
    resources: List[Dict[str, Any]],
    variants: List[Dict[str, Any]],
    models: Mapping[str, List[Dict[str, Any]]],
    unconfirmed: List[Dict[str, Any]],
    excluded: List[Dict[str, Any]],
    withheld: List[Dict[str, Any]],
    counts: Dict[str, Any],
    ledger: Dict[str, Any],
    edges: List[Dict[str, Any]],
    parameters: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "notice": RUO_NOTICE,
        "case_id": inp.case_id,
        "verdict": verdict,
        "abstentions": abstentions,
        "resources": resources,
        "variants": variants,
        "models": {name: models[name] for name in MODEL_NAMES},
        "unconfirmed_views": unconfirmed,
        "excluded": excluded,
        "withheld": withheld,
        "counts": counts,
        "risk_ledger": ledger,
        "graph_edges": edges,
        "parameters": parameters,
    }


__all__ = ["Sources", "run_s03", "STAGE", "STAGE_VERSION"]
